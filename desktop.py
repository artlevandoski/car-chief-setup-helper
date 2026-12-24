"""Car Chief Setup Helper for Windows: starts the local server and puts an icon in the system tray.

Options: --background (don't open the browser), --no-tray (server only), --check (test the install and exit)
"""
import json
import logging
import os
import socket
import sqlite3
import sys
import threading
import time
import urllib.request
import webbrowser


def stop_with(message):
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, "Car Chief Setup Helper", 0x30)
    elif sys.stderr:
        print(message, file=sys.stderr)
    sys.exit(1)


try:
    from app.main import DATA, STATIC, app
    with open(DATA / "setup-helper.log", "a"):
        pass
except (PermissionError, sqlite3.OperationalError):
    stop_with("Car Chief can't save in this folder. Move the whole CarChief folder somewhere like "
              "Documents or the Desktop, then start it again.")

FIRST_PORT = 8095
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
log = logging.getLogger("setup-helper")


def already_running(port):
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{port}/healthz", timeout=1) as r:
            return json.load(r).get("app") == "setup-helper"
    except Exception:
        return False


def bind():
    """Take the usual port, or the next free one. Returns (socket, port); socket is None if we're already running."""
    for port in range(FIRST_PORT, FIRST_PORT + 10):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if sys.platform == "win32":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", port))
            return s, port
        except OSError:
            s.close()
            if already_running(port):
                return None, port
    raise SystemExit("No free port between 8095 and 8104.")


def autostart(change=None):
    if sys.platform != "win32":
        return False
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ | winreg.KEY_WRITE) as k:
        if change is True:
            winreg.SetValueEx(k, "CarChief", 0, winreg.REG_SZ, f'"{sys.executable}" --background')
        elif change is False:
            try:
                winreg.DeleteValue(k, "CarChief")
            except FileNotFoundError:
                pass
        try:
            winreg.QueryValueEx(k, "CarChief")
            return True
        except FileNotFoundError:
            return False


def run_tray(url, stop):
    import pystray
    from PIL import Image
    item = pystray.MenuItem
    menu = pystray.Menu(
        item("Open Car Chief", lambda: webbrowser.open(url), default=True),
        item("Connect an iPad", lambda: webbrowser.open(url + "/#settings")),
        pystray.Menu.SEPARATOR,
        item("Start with Windows", lambda: autostart(not autostart()), checked=lambda _: autostart(),
             visible=bool(getattr(sys, "frozen", False))),
        item("Open data folder", lambda: os.startfile(DATA)),
        pystray.Menu.SEPARATOR,
        item("Quit", lambda icon, _: icon.stop()))
    pystray.Icon("setup-helper", Image.open(STATIC / "icon.png"), "Car Chief Setup Helper", menu).run()
    stop()


def main():
    args = set(sys.argv[1:])
    logging.basicConfig(filename=DATA / "setup-helper.log", filemode="w", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    if "--check" in args:
        import pystray  # noqa: F401
        import uvicorn  # noqa: F401
        if sys.platform == "win32":
            import irsdk  # noqa: F401
        from PIL import Image
        Image.open(STATIC / "icon.png").load()
        return
    sock, port = bind()
    url = f"http://localhost:{port}"
    if sock is None:
        webbrowser.open(url)
        return

    import uvicorn
    # log_config=None: a windowed program has no console for uvicorn's default logging
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False, proxy_headers=False))
    t = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    t.start()
    while not server.started and t.is_alive():
        time.sleep(0.05)
    log.info("Running at %s", url)
    if getattr(sys, "frozen", False) and autostart():
        autostart(True)  # keeps "Start with Windows" pointing here after the folder is moved
    if "--background" not in args and "--no-tray" not in args:
        webbrowser.open(url)

    def stop():
        server.should_exit = True
        t.join(5)

    if "--no-tray" not in args:
        try:
            return run_tray(url, stop)
        except Exception:
            log.exception("Tray icon failed; the server keeps running")
    try:
        t.join()
    except KeyboardInterrupt:
        stop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log.exception("Car Chief stopped")
        raise
