"""Gerçek Main.qml üzerinde PermissionsDialog ve klasör bazlı görünüm QML probları.

    QT_QPA_PLATFORM=offscreen python3 -m unittest tests.test_critical_qml_probe -v
"""
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_QML_ERR = re.compile(r"TypeError|ReferenceError|is not a type|Cannot assign|Unable to assign")


def _run_probe(scenario):
    with tempfile.TemporaryDirectory(prefix="arbor-crit-qml-") as home:
        folder = os.path.join(home, "work")
        os.makedirs(folder)
        os.makedirs(os.path.join(home, "data"), exist_ok=True)
        env = dict(
            os.environ,
            QT_QPA_PLATFORM="offscreen",
            HOME=home,
            XDG_CONFIG_HOME=os.path.join(home, "cfg"),
            XDG_CACHE_HOME=os.path.join(home, "cache"),
            XDG_DATA_HOME=os.path.join(home, "data"),
        )
        r = subprocess.run(
            [sys.executable, "-I", os.path.abspath(__file__), "--probe", scenario, folder],
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
            cwd=ROOT,
        )
    assert r.returncode == 0, f"probe failed ({r.returncode}):\nSTDOUT:\n{r.stdout}\nSTDERR:\n{r.stderr}"
    out = json.loads(r.stdout.strip().splitlines()[-1])
    out["qmlErrors"] = [ln for ln in r.stderr.splitlines() if _QML_ERR.search(ln)]
    out["stderr"] = r.stderr
    return out


class CriticalQmlProbeTests(unittest.TestCase):
    def test_permissions_dialog_and_actions_in_real_window(self):
        o = _run_probe("permissions")
        self.assertEqual(o["errors"], [], o)
        self.assertEqual(o["warnings"], [], o)
        self.assertEqual(o["qmlErrors"], [], o)

        p = o["perms"]
        self.assertTrue(p["openedInitially"])
        self.assertTrue(p["focusInsideInitially"])
        self.assertTrue(p["tabTrapInside"])
        self.assertGreaterEqual(p["tabTrapDistinct"], 2)
        self.assertTrue(p["canEditFile"])
        self.assertFalse(p["hasDirFile"])
        self.assertEqual(p["origOctal"], "644")
        self.assertEqual(p["origSym"], "rw-r--r--")
        self.assertFalse(p["applyDisabledInitially"])

        self.assertEqual(p["afterCheckOctal"], "755")
        self.assertEqual(p["afterCheckSym"], "rwxr-xr-x")
        self.assertTrue(p["execCheckedAt755"])
        self.assertTrue(p["applyEnabledAfterChange"])
        self.assertEqual(p["afterExecOffOctal"], "644")
        self.assertEqual(p["afterExecOnOctal"], "744")

        self.assertFalse(p["openedAfterApply"])
        self.assertEqual(p["diskModeAfterApply"], 0o755)

        self.assertFalse(p["openedAfterEsc"])
        self.assertEqual(p["diskModeAfterEsc"], 0o755)

        self.assertTrue(p["symlinkOpened"])
        self.assertFalse(p["symlinkCanEdit"])
        self.assertFalse(p["symlinkApplyEnabled"])
        self.assertTrue(p["symlinkStillOpenAfterDirectApply"])
        self.assertFalse(p["symlinkClosedAfterEsc"])
        self.assertEqual(p["diskModeAfterSymlink"], 0o755)

        self.assertTrue(p["dirHasDir"])
        self.assertTrue(p["recursiveVisible"])
        self.assertFalse(p["execSwitchVisibleForDir"])
        self.assertEqual(p["diskSubMode"], 0o750)
        self.assertEqual(p["diskInnerMode"], 0o750)

        self.assertTrue(p["openedViaAltReturn"])
        self.assertTrue(p["openedViaPreviewRow"])
        self.assertTrue(p["menuAllRegular"])
        self.assertTrue(p["menuAllExec"])
        self.assertEqual(p["diskModeAfterToggleExec"], 0o644)

        self.assertTrue(p["groupExecSwitchChecked"])
        self.assertEqual(p["groupExecOctalAfterOff"], "040")
        self.assertEqual(p["diskModeGroupExecOff"], 0o040)

        self.assertTrue(p["multiApplyEnabledInitially"])
        self.assertEqual(p["diskMulti1"], 0o644)
        self.assertEqual(p["diskMulti2"], 0o644)

    def test_per_folder_view_and_sort_flags_switch_cleanly(self):
        o = _run_probe("folder_props")
        self.assertEqual(o["errors"], [], o)
        self.assertEqual(o["warnings"], [], o)
        self.assertEqual(o["qmlErrors"], [], o)

        f = o["folderProps"]
        self.assertEqual(f["a_mode"], "list")
        self.assertEqual(f["a_winCurMode"], "list")
        self.assertFalse(f["a_foldersFirst"])
        self.assertTrue(f["a_hiddenLast"])
        self.assertTrue(f["a_showHidden"])
        self.assertFalse(f["a_modelFoldersFirst"])
        self.assertTrue(f["a_modelHiddenLast"])
        self.assertEqual(f["a_names"], ["dosya.txt", "klasor", ".gizli.txt"])

        self.assertEqual(f["b_mode"], "grid")
        self.assertEqual(f["b_winCurMode"], "grid")
        self.assertTrue(f["b_foldersFirst"])
        self.assertFalse(f["b_hiddenLast"])
        self.assertFalse(f["b_showHidden"])
        # ikon boyutu global: klasöre yazılmış iconSize: 96 yok sayılır
        self.assertNotEqual(f["b_iconSize"], 96)
        self.assertEqual(f["b_winCurIconSize"], f["b_iconSize"])
        self.assertEqual(f["b_names"], ["klasor", "dosya.txt"])

        self.assertEqual(f["a_back_mode"], "list")
        self.assertFalse(f["a_back_foldersFirst"])

        self.assertEqual(f["a_afterClear_mode"], "grid")
        self.assertTrue(f["a_afterClear_foldersFirst"])
        self.assertFalse(f["a_afterClear_hiddenLast"])
        self.assertFalse(f["a_afterClear_showHidden"])

        self.assertEqual(f["a_afterSetMedia_mode"], "media")
        self.assertEqual(f["b_stillGrid_mode"], "grid")
        self.assertEqual(f["b_afterPerFolderOff_mode"], "media")
        self.assertEqual(f["b_afterPerFolderOn_mode"], "grid")
        self.assertEqual(f["b_afterClearAll_mode"], "media")

        self.assertEqual(f["c_dolphin_mode"], "list")
        self.assertEqual(f["c_dolphin_winCurMode"], "list")
        self.assertFalse(f["c_dolphin_foldersFirst"])
        self.assertTrue(f["c_dolphin_hiddenLast"])
        self.assertFalse(f["c_dolphin_modelFoldersFirst"])
        self.assertTrue(f["c_dolphin_modelHiddenLast"])


# ---------------------------------------------------------------------------------------------------------------------
# Alt süreç probu: gerçek main.build + Main.qml üzerinde çalıştırılır (--probe SENARYO KLASÖR)
# ---------------------------------------------------------------------------------------------------------------------

def _run_probe_main(scenario, target):
    sys.path.insert(0, ROOT)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.argv = ["main.py", "--standalone", target]

    import main  # noqa: E402
    from PySide6.QtCore import Qt, QTimer  # noqa: E402
    from PySide6.QtQml import QQmlExpression  # noqa: E402
    from PySide6.QtTest import QTest  # noqa: E402

    app, engine = main.build(sys.argv)
    warnings = []
    engine.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))

    root = engine.rootObjects()[0]
    ctx = engine.contextForObject(root)
    out = {"errors": [], "warnings": warnings, "scenario": scenario}

    find_item = (
        "(function f(it, n) { if (!it) return null; if (it.objectName === n) return it;"
        " var c = it.children || []; for (var i = 0; i < c.length; i++) { var r = f(c[i], n); if (r) return r }"
        " return null })"
    )
    find_data = (
        "(function f(o, n) { if (!o) return null; if (o.objectName === n) return o;"
        " var d = o.data || []; for (var i = 0; i < d.length; i++) { var r = f(d[i], n); if (r) return r }"
        " return null })"
    )

    def ev(js):
        e = QQmlExpression(ctx, root, js)
        r = e.evaluate()
        if e.hasError():
            out["errors"].append(e.error().toString())
        r = r[0] if isinstance(r, tuple) else r
        return r.toVariant() if hasattr(r, "toVariant") else r

    def evj(js):
        r = ev("JSON.stringify(%s)" % js)
        return json.loads(r) if isinstance(r, str) else None

    def later(ms, fn):
        QTimer.singleShot(ms, fn)

    def sen_permissions(done):
        script = os.path.join(target, "betik.sh")
        with open(script, "w", encoding="utf-8") as fh:
            fh.write("#!/bin/sh\necho ok\n")
        os.chmod(script, 0o644)

        link = os.path.join(target, "bag.sh")
        os.symlink(script, link)

        sub = os.path.join(target, "alt")
        os.makedirs(sub)
        os.chmod(sub, 0o755)
        inner = os.path.join(sub, "ic.txt")
        with open(inner, "w", encoding="utf-8") as fh:
            fh.write("merhaba")
        os.chmod(inner, 0o644)

        dlg = "%s(contentItem.Window.window, 'permsDialog')" % find_data
        dci = "(%s).contentItem" % dlg
        box = lambda name: "%s(%s, %r)" % (find_item, dci, name)
        res = out["perms"] = {}

        def step1():
            ev("prefs.previewVisible = true")
            ev("(%s).start([%s])" % (dlg, json.dumps(script)))
            later(250, step2)

        def step2():
            res["openedInitially"] = ev("(%s).opened" % dlg)
            inside = (
                "(function (d) { var it = activeFocusItem; while (it) { if (it === d.contentItem) return true;"
                " it = it.parent } return false })(%s)" % dlg
            )
            res["focusInsideInitially"] = bool(ev(inside))
            ins, seen = [], set()
            for key, mod in [(Qt.Key_Tab, Qt.NoModifier)] * 12 + [(Qt.Key_Backtab, Qt.ShiftModifier)] * 12:
                QTest.keyClick(root, key, mod)
                ins.append(bool(ev(inside)))
                seen.add(ev("activeFocusItem ? String(activeFocusItem) : ''"))
            res["tabTrapInside"] = all(ins)
            res["tabTrapDistinct"] = len(seen - {""})
            res["canEditFile"] = ev("(%s).canEdit" % dlg)
            res["hasDirFile"] = ev("(%s).hasDir" % dlg)
            res["origOctal"] = ev("(%s).octalStr()" % dlg)
            res["origSym"] = ev("(%s).symbolic()" % dlg)
            res["applyDisabledInitially"] = ev("%s.enabled" % box("permApplyBtn"))

            # 0o644 -> 0o755 checkbox'ları işaretle
            ev("%s.click(); %s.click(); %s.click()" % (box("perm_owner_x"), box("perm_group_x"), box("perm_other_x")))
            res["afterCheckOctal"] = ev("(%s).octalStr()" % dlg)
            res["afterCheckSym"] = ev("(%s).symbolic()" % dlg)
            res["execCheckedAt755"] = ev("%s.checked" % box("execSwitch"))
            res["applyEnabledAfterChange"] = ev("%s.enabled" % box("permApplyBtn"))

            # PSwitch aç/kapa ve yeniden 755
            ev("%s.click()" % box("execSwitch"))
            res["afterExecOffOctal"] = ev("(%s).octalStr()" % dlg)
            ev("%s.click()" % box("execSwitch"))
            res["afterExecOnOctal"] = ev("(%s).octalStr()" % dlg)
            ev("%s.click(); %s.click()" % (box("perm_group_x"), box("perm_other_x")))

            ev("(%s).apply()" % dlg)
            later(220, step3)

        def step3():
            res["openedAfterApply"] = ev("(%s).opened" % dlg)
            res["diskModeAfterApply"] = stat.S_IMODE(os.lstat(script).st_mode)

            # Açıp değiştir ama Esc ile kapat: disk değişmemeli
            ev("(%s).start([%s])" % (dlg, json.dumps(script)))
            later(250, step4)

        def step4():
            ev("%s.click()" % box("perm_owner_w"))
            QTest.keyClick(root, Qt.Key_Escape)
            later(220, step5)

        def step5():
            res["openedAfterEsc"] = ev("(%s).opened" % dlg)
            res["diskModeAfterEsc"] = stat.S_IMODE(os.lstat(script).st_mode)

            # Sembolik bağ: canEdit === false
            ev("(%s).start([%s])" % (dlg, json.dumps(link)))
            later(250, step6)

        def step6():
            res["symlinkOpened"] = ev("(%s).opened" % dlg)
            res["symlinkCanEdit"] = ev("(%s).canEdit" % dlg)
            res["symlinkApplyEnabled"] = ev("%s.enabled" % box("permApplyBtn"))
            ev("(%s).apply()" % dlg)
            res["symlinkStillOpenAfterDirectApply"] = ev("(%s).opened" % dlg)
            QTest.keyClick(root, Qt.Key_Escape)
            later(220, step7)

        def step7():
            res["symlinkClosedAfterEsc"] = ev("(%s).opened" % dlg)
            res["diskModeAfterSymlink"] = stat.S_IMODE(os.lstat(script).st_mode)

            # Klasör ve alt içeriklere özyinelemeli uygulama
            ev("(%s).start([%s])" % (dlg, json.dumps(sub)))
            later(250, step8)

        def step8():
            res["dirHasDir"] = ev("(%s).hasDir" % dlg)
            res["recursiveVisible"] = ev("%s.visible" % box("recursiveBox"))
            res["execSwitchVisibleForDir"] = ev("%s.parent.visible" % box("execSwitch"))
            ev("%s.click(); %s.click(); %s.click()" % (box("perm_other_r"), box("perm_other_x"), box("recursiveBox")))
            ev("%s.click()" % box("permApplyBtn"))
            later(220, step9)

        def step9():
            res["diskSubMode"] = stat.S_IMODE(os.lstat(sub).st_mode)
            res["diskInnerMode"] = stat.S_IMODE(os.lstat(inner).st_mode)

            # FolderView'da betik.sh seç -> Alt+Return ve PreviewPane satırı ile aç + itemMenu toggleExecutable
            fv = "%s(contentItem, 'folderView')" % find_item
            ev("%s.model.refresh()" % fv)
            later(250, step10)

        def step10():
            fv = "%s(contentItem, 'folderView')" % find_item
            ev("(function (f) { f.forceActiveFocus(); var r = f.model.indexOfName('betik.sh'); if (r >= 0) f.model.select(r, 0) })(%s)" % fv)
            later(200, step11)

        def step11():
            QTest.keyClick(root, Qt.Key_Return, Qt.AltModifier)
            later(250, step12)

        def step12():
            res["openedViaAltReturn"] = ev("(%s).opened" % dlg)
            QTest.keyClick(root, Qt.Key_Escape)
            later(220, step13)

        def step13():
            pp = "%s(contentItem, 'previewPanel')" % find_item
            ma = "%s(%s, 'permRowMouseArea')" % (find_item, pp)
            ev("(%s).clicked(null)" % ma)
            later(250, step14)

        def step14():
            res["openedViaPreviewRow"] = ev("(%s).opened" % dlg)
            QTest.keyClick(root, Qt.Key_Escape)
            later(220, step15)

        def step15():
            im = "%s(contentItem.Window.window, 'itemMenu')" % find_data
            ev("(%s).aboutToShow()" % im)
            res["menuAllRegular"] = ev("(%s).allRegularFiles" % im)
            res["menuAllExec"] = ev("(%s).allExec" % im)
            ev("aToggleExec.trigger()")
            later(100, step16)

        def step16():
            res["diskModeAfterToggleExec"] = stat.S_IMODE(os.lstat(script).st_mode)

            # 0o050 (yalnızca grup r+x): execSwitch açık görünmeli, kapatınca 0o040 yazılmalı
            grp_exec = os.path.join(target, "grup_exec.sh")
            with open(grp_exec, "w", encoding="utf-8") as fh:
                fh.write("#!/bin/sh\n")
            os.chmod(grp_exec, 0o050)
            res["_grp_exec"] = grp_exec
            ev("(%s).start([%s])" % (dlg, json.dumps(grp_exec)))
            later(250, step17)

        def step17():
            res["groupExecSwitchChecked"] = ev("%s.checked" % box("execSwitch"))
            ev("%s.click()" % box("execSwitch"))
            res["groupExecOctalAfterOff"] = ev("(%s).octalStr()" % dlg)
            ev("(%s).apply()" % dlg)
            later(220, step18)

        def step18():
            grp_exec = res.pop("_grp_exec")
            res["diskModeGroupExecOff"] = stat.S_IMODE(os.lstat(grp_exec).st_mode)

            # Farklı izinli 2 dosya çoklu seçimi: apply hemen etkin olmalı ve ikisini de 0o644 yapmalı
            m1 = os.path.join(target, "coklu1.txt")
            m2 = os.path.join(target, "coklu2.txt")
            for p, mode in ((m1, 0o644), (m2, 0o755)):
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write("m")
                os.chmod(p, mode)
            res["_m1"], res["_m2"] = m1, m2
            ev("(%s).start([%s, %s])" % (dlg, json.dumps(m1), json.dumps(m2)))
            later(250, step19)

        def step19():
            res["multiApplyEnabledInitially"] = ev("%s.enabled" % box("permApplyBtn"))
            ev("%s.click()" % box("permApplyBtn"))
            later(220, step20)

        def step20():
            m1, m2 = res.pop("_m1"), res.pop("_m2")
            res["diskMulti1"] = stat.S_IMODE(os.lstat(m1).st_mode)
            res["diskMulti2"] = stat.S_IMODE(os.lstat(m2).st_mode)
            done()

        later(300, step1)

    def sen_folder_props(done):
        dir_a = os.path.join(target, "dir_a")
        dir_b = os.path.join(target, "dir_b")
        for d in (dir_a, dir_b):
            os.makedirs(os.path.join(d, "klasor"))
            with open(os.path.join(d, "dosya.txt"), "w", encoding="utf-8") as fh:
                fh.write("x")
            with open(os.path.join(d, ".gizli.txt"), "w", encoding="utf-8") as fh:
                fh.write("h")

        fv = "%s(contentItem, 'folderView')" % find_item
        res = out["folderProps"] = {}

        def row_names():
            return evj(
                "(function (m) { var o = []; for (var i = 0; i < m.count; i++) o.push(m.get(i).name); return o })(%s.model)"
                % fv
            )

        def wait_loaded(cb):
            def poll():
                if not ev("%s.model.loading" % fv):
                    later(60, cb)
                else:
                    later(50, poll)
            later(60, poll)

        def step1():
            ev("Config.setPerFolderView(true)")
            ev("Places.setFolderProps(%s, {viewMode: 'list', foldersFirst: false, hiddenLast: true, showHidden: true})"
               % json.dumps(dir_a))
            ev("Places.setFolderProps(%s, {viewMode: 'grid', foldersFirst: true, hiddenLast: false, showHidden: false, iconSize: 96})"
               % json.dumps(dir_b))
            ev("%s.go(%s)" % (fv, json.dumps(dir_a)))
            wait_loaded(step2)

        def step2():
            res["a_mode"] = ev("%s.effectiveViewMode" % fv)
            res["a_winCurMode"] = ev("win.curMode")
            res["a_foldersFirst"] = ev("%s.effectiveFoldersFirst" % fv)
            res["a_hiddenLast"] = ev("%s.effectiveHiddenLast" % fv)
            res["a_showHidden"] = ev("%s.effectiveShowHidden" % fv)
            res["a_modelFoldersFirst"] = ev("%s.model.foldersFirst" % fv)
            res["a_modelHiddenLast"] = ev("%s.model.hiddenLast" % fv)
            res["a_names"] = row_names()

            ev("%s.go(%s)" % (fv, json.dumps(dir_b)))
            wait_loaded(step3)

        def step3():
            res["b_mode"] = ev("%s.effectiveViewMode" % fv)
            res["b_winCurMode"] = ev("win.curMode")
            res["b_foldersFirst"] = ev("%s.effectiveFoldersFirst" % fv)
            res["b_hiddenLast"] = ev("%s.effectiveHiddenLast" % fv)
            res["b_showHidden"] = ev("%s.effectiveShowHidden" % fv)
            res["b_iconSize"] = ev("%s.effectiveIconSize" % fv)
            res["b_winCurIconSize"] = ev("win.curIconSize")
            res["b_names"] = row_names()

            ev("%s.go(%s)" % (fv, json.dumps(dir_a)))
            wait_loaded(step4)

        def step4():
            res["a_back_mode"] = ev("%s.effectiveViewMode" % fv)
            res["a_back_foldersFirst"] = ev("%s.effectiveFoldersFirst" % fv)
            ev("Places.clearFolderProps(%s)" % json.dumps(dir_a))
            later(60, step5)

        def step5():
            res["a_afterClear_mode"] = ev("%s.effectiveViewMode" % fv)
            res["a_afterClear_foldersFirst"] = ev("%s.effectiveFoldersFirst" % fv)
            res["a_afterClear_hiddenLast"] = ev("%s.effectiveHiddenLast" % fv)
            res["a_afterClear_showHidden"] = ev("%s.effectiveShowHidden" % fv)

            ev("win.setViewMode('media')")
            later(60, step6)

        def step6():
            res["a_afterSetMedia_mode"] = ev("%s.effectiveViewMode" % fv)
            ev("%s.go(%s)" % (fv, json.dumps(dir_b)))
            wait_loaded(step7)

        def step7():
            res["b_stillGrid_mode"] = ev("%s.effectiveViewMode" % fv)
            ev("Config.setPerFolderView(false)")
            later(60, step8)

        def step8():
            res["b_afterPerFolderOff_mode"] = ev("%s.effectiveViewMode" % fv)
            ev("Config.setPerFolderView(true)")
            later(60, step9)

        def step9():
            res["b_afterPerFolderOn_mode"] = ev("%s.effectiveViewMode" % fv)
            ev("Places.clearFolderProps('')")
            later(60, step10)

        def step10():
            res["b_afterClearAll_mode"] = ev("%s.effectiveViewMode" % fv)

            # Gerçek .directory ([Dolphin]) dosyalı klasöre geçiş
            dir_c = os.path.join(target, "dir_c")
            os.makedirs(os.path.join(dir_c, "klasor"))
            with open(os.path.join(dir_c, "dosya.txt"), "w", encoding="utf-8") as fh:
                fh.write("x")
            with open(os.path.join(dir_c, ".directory"), "w", encoding="utf-8") as fh:
                fh.write("[Dolphin]\nViewMode=1\nSortFoldersFirst=false\nSortHiddenLast=true\n")
            ev("%s.go(%s)" % (fv, json.dumps(dir_c)))
            wait_loaded(step11)

        def step11():
            res["c_dolphin_mode"] = ev("%s.effectiveViewMode" % fv)
            res["c_dolphin_winCurMode"] = ev("win.curMode")
            res["c_dolphin_foldersFirst"] = ev("%s.effectiveFoldersFirst" % fv)
            res["c_dolphin_hiddenLast"] = ev("%s.effectiveHiddenLast" % fv)
            res["c_dolphin_modelFoldersFirst"] = ev("%s.model.foldersFirst" % fv)
            res["c_dolphin_modelHiddenLast"] = ev("%s.model.hiddenLast" % fv)
            done()

        later(300, step1)

    scenarios = {
        "permissions": sen_permissions,
        "folder_props": sen_folder_props,
    }
    if scenario not in scenarios:
        sys.exit("bilinmeyen senaryo: %s" % scenario)

    def run():
        try:
            scenarios[scenario](app.quit)
        except Exception as ex:
            out["errors"].append("%s: %s" % (type(ex).__name__, ex))
            app.quit()

    QTimer.singleShot(250, run)
    QTimer.singleShot(20000, app.quit)
    app.exec()
    main.shutdown(engine)
    print(json.dumps(out))


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "--probe":
        _run_probe_main(sys.argv[2], sys.argv[3])
    else:
        unittest.main()
