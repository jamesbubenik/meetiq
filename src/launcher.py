"""
MeetIQ desktop launcher.

Starts the Streamlit server in the background, opens the dashboard in the
default browser, and installs a system tray icon so the app can be minimised
without being closed.  Works on Windows, macOS, and Linux.

Usage:
    python src/launcher.py           # normal launch (console-less on Windows via pythonw)
    pythonw src/launcher.py          # explicitly suppress the console window
"""

import os
import sys
import time
import socket
import threading
import subprocess
import webbrowser
from pathlib import Path

try:
    import pystray
    from PIL import Image, ImageDraw
except ImportError:
    print("pystray and Pillow are required: pip install pystray Pillow")
    sys.exit(1)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

if getattr(sys, "frozen", False):
    # Running as a PyInstaller bundle — exe lives at the project root.
    PROJECT_ROOT = Path(sys.executable).resolve().parent
else:
    PROJECT_ROOT = Path(__file__).resolve().parent.parent

PORT = 8501
URL = f"http://localhost:{PORT}"

_server_proc: "subprocess.Popen | None" = None
_proc_lock = threading.Lock()

# ---------------------------------------------------------------------------
# Icon
# ---------------------------------------------------------------------------

def _load_icon() -> Image.Image:
    for candidate in (
        PROJECT_ROOT / "assets" / "icon.png",
        PROJECT_ROOT / "assets" / "icon.ico",
    ):
        if candidate.exists():
            return Image.open(candidate).convert("RGBA")
    return _draw_fallback_icon(64)


def _draw_fallback_icon(size: int = 64) -> Image.Image:
    """Minimal red-circle microphone icon drawn with PIL primitives."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    p = max(2, size // 16)
    d.ellipse([p, p, size - p - 1, size - p - 1], fill=(220, 38, 38, 255))
    lw = max(1, size // 20)
    cx = size // 2
    mw = size // 7
    cap_top, cap_mid, cap_bot = size * 22 // 100, size * 42 // 100, size * 56 // 100
    d.ellipse([cx - mw, cap_top, cx + mw, cap_mid], fill="white")
    d.rectangle([cx - mw, cap_mid - 2, cx + mw, cap_bot], fill="white")
    arc_r = mw + size // 10
    d.arc([cx - arc_r, cap_top + size // 12, cx + arc_r, cap_bot + size // 8],
          start=0, end=180, fill="white", width=lw)
    stand_top = cap_bot + size // 8 - size // 30
    stand_bot = stand_top + size // 7
    d.line([cx, stand_top, cx, stand_bot], fill="white", width=lw)
    bw = size // 4
    d.line([cx - bw // 2, stand_bot, cx + bw // 2, stand_bot], fill="white", width=lw)
    return img

# ---------------------------------------------------------------------------
# Server management
# ---------------------------------------------------------------------------

def _port_open() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def _start_server() -> None:
    global _server_proc
    with _proc_lock:
        if _port_open():
            return  # Already running (another instance or manual start)
        cmd = [
            sys.executable, "-m", "streamlit", "run",
            str(PROJECT_ROOT / "src" / "dashboard" / "streamlit_app.py"),
            f"--server.port={PORT}",
            "--server.address=127.0.0.1",
            "--server.headless=true",
            "--browser.gatherUsageStats=false",
        ]
        _server_proc = subprocess.Popen(
            cmd,
            cwd=str(PROJECT_ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            # Prevent the subprocess from inheriting a console on Windows
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )


def _wait_and_open(timeout: int = 30) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _port_open():
            webbrowser.open(URL)
            return
        time.sleep(0.4)

# ---------------------------------------------------------------------------
# Tray callbacks
# ---------------------------------------------------------------------------

def _on_open(icon: pystray.Icon, _item) -> None:  # noqa: ANN001
    if _port_open():
        webbrowser.open(URL)
    else:
        threading.Thread(target=_wait_and_open, daemon=True).start()


def _on_quit(icon: pystray.Icon, _item) -> None:  # noqa: ANN001
    global _server_proc
    icon.stop()
    with _proc_lock:
        if _server_proc and _server_proc.poll() is None:
            _server_proc.terminate()
            try:
                _server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                _server_proc.kill()

# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    threading.Thread(target=_start_server, daemon=True).start()
    threading.Thread(target=_wait_and_open, daemon=True).start()

    menu = pystray.Menu(
        pystray.MenuItem("Open MeetIQ", _on_open, default=True),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", _on_quit),
    )
    tray = pystray.Icon("MeetIQ", _load_icon(), "MeetIQ", menu)
    tray.run()


if __name__ == "__main__":
    main()
