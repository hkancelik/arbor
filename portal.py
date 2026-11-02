#!/usr/bin/env python3
"""xdg-desktop-portal FileChooser arka ucu: tarayıcı gibi uygulamaların "dosya seç / farklı kaydet"
pencerelerini Tether ile açar. Her istek için Tether seçici modunda ayrı bir süreç olarak başlar,
seçimi standart çıktıdan JSON olarak bildirir."""
import json
import os
import signal
import subprocess
import sys

import dbus
import dbus.service
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib

BUS_NAME = "org.freedesktop.impl.portal.desktop.tether"
OBJ_PATH = "/org/freedesktop/portal/desktop"
IFACE = "org.freedesktop.impl.portal.FileChooser"
HERE = os.path.dirname(os.path.abspath(__file__))
IDLE_EXIT_MS = 5 * 60 * 1000


def _bytes_path(v):
    if v is None:
        return ""
    try:
        return bytes(bytearray(v)).rstrip(b"\0").decode("utf-8", errors="surrogateescape")
    except (TypeError, ValueError):
        return str(v)


def _plain(v):
    """dbus türlerini JSON'a uygun Python türlerine çevirir."""
    if isinstance(v, (dbus.Array, list, tuple, dbus.Struct)):
        return [_plain(x) for x in v]
    if isinstance(v, (dbus.Dictionary, dict)):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, dbus.Boolean):
        return bool(v)
    if isinstance(v, (dbus.Int32, dbus.UInt32, dbus.Int64, dbus.UInt64, dbus.Byte, dbus.Int16, dbus.UInt16)):
        return int(v)
    if isinstance(v, dbus.String):
        return str(v)
    return v


class Request(dbus.service.Object):
    def __init__(self, bus, handle, proc):
        super().__init__(bus, handle)
        self.proc = proc

    @dbus.service.method("org.freedesktop.impl.portal.Request", in_signature="", out_signature="")
    def Close(self):
        if self.proc.returncode is None:
            self.proc.terminate()


class FileChooser(dbus.service.Object):
    def __init__(self, bus):
        super().__init__(bus, OBJ_PATH)
        self.bus = bus
        self.active = 0
        self.idle = GLib.timeout_add(IDLE_EXIT_MS, self._idle_exit)

    def _idle_exit(self):
        if self.active == 0:
            loop.quit()
            return False
        return True

    def _run(self, mode, handle, app_id, parent_window, title, options, ok, err):
        opts = _plain(options)
        req = {
            "mode": mode,
            "title": str(title),
            "app": str(app_id),
            "acceptLabel": opts.get("accept_label", ""),
            "multiple": bool(opts.get("multiple", False)),
            "directory": bool(opts.get("directory", False)),
            "filters": opts.get("filters", []),
            "currentFilter": opts.get("current_filter"),
            "currentName": opts.get("current_name", ""),
            "currentFolder": _bytes_path(options.get("current_folder")),
            "currentFile": _bytes_path(options.get("current_file")),
            "files": [_bytes_path(f) for f in options.get("files", [])],
        }
        env = dict(os.environ, TETHER_STANDALONE="1")
        log_dir = os.path.join(os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")), "tether")
        os.makedirs(log_dir, exist_ok=True)
        try:
            with open(os.path.join(log_dir, "secici.log"), "ab") as log:
                proc = subprocess.Popen([sys.executable, os.path.join(HERE, "main.py"), "--pick", json.dumps(req)],
                                        stdout=subprocess.PIPE, stderr=log, env=env)
        except OSError:
            ok(dbus.UInt32(2), dbus.Dictionary({}, signature="sv"))
            return
        self.active += 1
        try:
            request = Request(self.bus, handle, proc)
        except Exception:
            request = None
        chunks = []

        def on_out(fd, cond):
            data = os.read(fd, 65536)
            if data:
                chunks.append(data)
                return True
            return False

        def on_exit(pid, status):
            self.active -= 1
            if request is not None:
                try:
                    request.remove_from_connection()
                except Exception:
                    pass
            result = None
            for line in b"".join(chunks).decode("utf-8", errors="replace").splitlines():
                if line.startswith("TETHER_PICK "):
                    try:
                        result = json.loads(line[len("TETHER_PICK "):])
                    except ValueError:
                        result = None
            if not result or not result.get("uris"):
                ok(dbus.UInt32(1), dbus.Dictionary({}, signature="sv"))
                return
            res = {"uris": dbus.Array(result["uris"], signature="s")}
            cf = result.get("filter")
            filters = req["filters"]
            if isinstance(cf, int) and 0 <= cf < len(filters):
                name, pats = filters[cf]
                res["current_filter"] = dbus.Struct(
                    (name, dbus.Array([dbus.Struct((dbus.UInt32(t), p), signature=None) for t, p in pats],
                                      signature="(us)")), signature=None)
            ok(dbus.UInt32(0), dbus.Dictionary(res, signature="sv"))

        GLib.io_add_watch(proc.stdout.fileno(), GLib.IO_IN | GLib.IO_HUP, on_out)
        GLib.child_watch_add(GLib.PRIORITY_DEFAULT, proc.pid, on_exit)

    @dbus.service.method(IFACE, in_signature="osssa{sv}", out_signature="ua{sv}",
                         async_callbacks=("ok", "err"))
    def OpenFile(self, handle, app_id, parent_window, title, options, ok, err):
        self._run("open", handle, app_id, parent_window, title, options, ok, err)

    @dbus.service.method(IFACE, in_signature="osssa{sv}", out_signature="ua{sv}",
                         async_callbacks=("ok", "err"))
    def SaveFile(self, handle, app_id, parent_window, title, options, ok, err):
        self._run("save", handle, app_id, parent_window, title, options, ok, err)

    @dbus.service.method(IFACE, in_signature="osssa{sv}", out_signature="ua{sv}",
                         async_callbacks=("ok", "err"))
    def SaveFiles(self, handle, app_id, parent_window, title, options, ok, err):
        self._run("savefiles", handle, app_id, parent_window, title, options, ok, err)


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SessionBus()
    name = dbus.service.BusName(BUS_NAME, bus, do_not_queue=True)
    chooser = FileChooser(bus)
    loop = GLib.MainLoop()
    loop.run()
