#!/usr/bin/env python3
"""Çeviri dosyalarını kaynak koddan günceller ve .qm'e derler.

    tools/i18n_update.py            translations/arbor_*.ts dosyalarını yeniler, derler
    tools/i18n_update.py de fr      önce boş arbor_de.ts / arbor_fr.ts oluşturur

QML metinlerini lupdate6 bulur (qsTr); Python metinlerini bu betik bulur (tr, trn, tr_noop).
Var olan çeviriler korunur; kaynakta artık olmayan metinler silinir. Çevirmek için .ts dosyası
Qt Linguist ile ya da elle düzenlenir.
"""
import ast
import glob
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TR_DIR = os.path.join(ROOT, "translations")
CONTEXT = "Arbor"
# çoğul biçimi sayısı: belirtilmeyen dil için 2
FORMS = {"tr": 1, "ja": 1, "zh": 1, "ko": 1, "ru": 3, "uk": 3, "pl": 3, "cs": 3, "ar": 6}


def qml_messages():
    out = {}
    with tempfile.TemporaryDirectory() as d:
        ts = os.path.join(d, "q.ts")
        files = sorted(glob.glob(os.path.join(ROOT, "qml", "*.qml")))
        subprocess.run(["lupdate6", "-no-obsolete", "-silent", *files, "-ts", ts], check=True, cwd=ROOT)
        for ctx in ET.parse(ts).getroot().iter("context"):
            name = ctx.findtext("name")
            for m in ctx.iter("message"):
                loc = m.find("location")
                key = (name, m.findtext("source"), m.findtext("comment") or "")
                out.setdefault(key, {"plural": m.get("numerus") == "yes",
                                     "loc": f"qml/{name}.qml:{loc.get('line') if loc is not None else 0}"})
    return out


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def py_messages():
    out = {}
    files = sorted(glob.glob(os.path.join(ROOT, "backend", "*.py"))) + [os.path.join(ROOT, "main.py")]
    for path in files:
        rel = os.path.relpath(path, ROOT)
        for node in ast.walk(ast.parse(_read(path))):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in ("tr", "trn", "tr_noop") and node.args):
                continue
            a = node.args[0]
            if not (isinstance(a, ast.Constant) and isinstance(a.value, str)):
                print(f"UYARI: {rel}:{node.lineno}: tr() için sabit metin gerekir", file=sys.stderr)
                continue
            out.setdefault((CONTEXT, a.value, ""), {"plural": node.func.id == "trn", "loc": f"{rel}:{node.lineno}"})
    return out


def load_existing(path):
    old = {}
    if not os.path.exists(path):
        return old
    for ctx in ET.parse(path).getroot().iter("context"):
        for m in ctx.iter("message"):
            t = m.find("translation")
            if t is None or t.get("type") == "unfinished":
                continue
            forms = [f.text or "" for f in t.iter("numerusform")] or [t.text or ""]
            old[(ctx.findtext("name"), m.findtext("source"), m.findtext("comment") or "")] = forms
    return old


def write_ts(path, lang, msgs, old):
    n = FORMS.get(lang.split("_")[0], 2)
    lines = ['<?xml version="1.0" encoding="utf-8"?>', "<!DOCTYPE TS>", f'<TS version="2.1" language="{lang}" sourcelanguage="tr">']
    done = 0
    for ctx in sorted({k[0] for k in msgs}):
        lines += ["<context>", f"    <name>{escape(ctx)}</name>"]
        for key in sorted((k for k in msgs if k[0] == ctx), key=lambda k: (msgs[k]["loc"].split(":")[0], int(msgs[k]["loc"].split(":")[1]))):
            info, forms = msgs[key], old.get(key)
            lines.append('    <message numerus="yes">' if info["plural"] else "    <message>")
            lines.append(f'        <location filename="{info["loc"].split(":")[0]}" line="{info["loc"].split(":")[1]}"/>')
            lines.append(f"        <source>{escape(key[1])}</source>")
            if key[2]:
                lines.append(f"        <comment>{escape(key[2])}</comment>")
            ok = forms is not None and all(forms) and (not info["plural"] or len(forms) == n)
            done += ok
            attr = "" if ok else ' type="unfinished"'
            if info["plural"]:
                fs = forms if forms else [""] * n
                fs = (fs + [""] * n)[:n]
                lines.append(f"        <translation{attr}>")
                lines += [f"            <numerusform>{escape(f)}</numerusform>" for f in fs]
                lines.append("        </translation>")
            else:
                lines.append(f"        <translation{attr}>{escape(forms[0]) if forms else ''}</translation>")
            lines.append("    </message>")
        lines.append("</context>")
    lines.append("</TS>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"{os.path.basename(path)}: {done}/{len(msgs)} çevrildi")


def main():
    os.makedirs(TR_DIR, exist_ok=True)
    for lang in sys.argv[1:]:
        p = os.path.join(TR_DIR, f"arbor_{lang}.ts")
        if not os.path.exists(p):
            with open(p, "w"):
                pass
    msgs = {**qml_messages(), **py_messages()}
    for p in sorted(glob.glob(os.path.join(TR_DIR, "arbor_*.ts"))):
        lang = os.path.basename(p)[len("arbor_"):-len(".ts")]
        write_ts(p, lang, msgs, load_existing(p) if os.path.getsize(p) else {})
        subprocess.run(["lrelease6", "-silent", p, "-qm", p[:-3] + ".qm"], check=True)


if __name__ == "__main__":
    main()
