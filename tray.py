"""
右下角托盘图标：鼠标移上去看今天用了多久；左键单击打开报告；右键菜单可以打开设置、暂停记录、退出。
需要 pystray（pip install pystray），没装的话 tracker.py 会照样记录，只是没有图标。
"""

import threading

import pystray
from PIL import Image, ImageDraw

import settings as S
import tracker as T


def make_icon(paused):
    """画一个小钟：蓝色是在记录，灰色是暂停了"""
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((4, 4, 60, 60), fill=(150, 150, 150) if paused else (37, 125, 224))
    d.line((32, 32, 32, 14), fill="white", width=6)
    d.line((32, 32, 46, 38), fill="white", width=6)
    d.ellipse((28, 28, 36, 36), fill="white")
    return img


def fmt(sec):
    m = int(sec // 60)
    return f"{m // 60}h{m % 60:02d}m" if m >= 60 else f"{m}m"


def run(rec):
    lang = lambda: S.language(rec.settings.get())

    def summary(_=None):
        if rec.paused:
            return S.tr(lang(), "paused_tip")
        c = rec.category_totals()
        return S.tr(lang(), "today", total=fmt(sum(c.values())), study=fmt(c["study"]), fun=fmt(c["fun"]))

    def refresh():
        icon.title = summary()[:127]   # Windows 的提示文字最长 127 个字
        icon.icon = make_icon(rec.paused)
        icon.update_menu()

    def toggle_pause(*_):
        rec.paused = not rec.paused
        refresh()

    def quit_(*_):
        rec.stopped.set()
        icon.stop()

    icon = pystray.Icon("ScreenTimeTracker", make_icon(False), "Screen Time Tracker", pystray.Menu(
        pystray.MenuItem(summary, None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(lambda _: S.tr(lang(), "open_report"),
                         lambda *_: threading.Thread(target=T.report, daemon=True).start(), default=True),
        pystray.MenuItem(lambda _: S.tr(lang(), "settings"), lambda *_: T.open_settings()),
        pystray.MenuItem(lambda _: S.tr(lang(), "resume" if rec.paused else "pause"), toggle_pause),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(lambda _: S.tr(lang(), "quit"), quit_),
    ))
    rec.on_update = refresh
    icon.run(setup=lambda i: (setattr(i, "visible", True), refresh()))
