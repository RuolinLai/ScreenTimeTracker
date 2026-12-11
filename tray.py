"""
右下角托盘图标 + 点开的小面板（左键、右键都能打开）。

面板里能看到今天用了多久、学习 / 娱乐各多少、目标进度、用得最多的几项，
下面是"打开报告 / 设置 / 暂停 / 退出"。点面板外面或按 Esc 就收起来。

Windows 自带的右键菜单改不了样式，所以面板是用 tkinter 自己画的（控件在 ui_theme.py）。
三个线程：主线程跑 tkinter（面板），pystray 托盘图标一个，记录程序一个。
tkinter 只能在主线程里动，所以托盘那边点击时只往队列里放一个消息，由主线程来开面板。
"""

import ctypes
import ctypes.wintypes as wt
import queue
import threading
import time
import tkinter as tk
from datetime import datetime

import pystray
from PIL import Image, ImageDraw

import settings as S
import tracker as T
import ui_theme as U

WIDTH = 340    # 面板宽度（设计像素）


def make_icon(paused):
    """托盘里的小钟：在记录是主色，暂停了是灰色"""
    return U.app_icon_image(paused)


class TrayIcon(pystray.Icon):
    """左键、右键都打开我们自己的面板，而不是 Windows 的菜单"""

    def __init__(self, on_click, *a, **kw):
        super().__init__(*a, **kw)
        self.on_click = on_click

    def _on_notify(self, wparam, lparam):
        if lparam in (0x0202, 0x0205):   # WM_LBUTTONUP, WM_RBUTTONUP
            self.on_click()


class Panel:
    def __init__(self, root, rec, actions):
        self.root, self.rec, self.actions = root, rec, actions
        self.win = None
        self.hidden_at = 0

    @property
    def lang(self):
        return S.language(self.rec.settings.get())

    def t(self, key, **kw):
        return S.tr(self.lang, key, **kw)

    # ---- 显示 / 隐藏 ----
    def toggle(self):
        if self.win:
            self.hide()
        elif time.time() - self.hidden_at > 0.3:   # 点托盘图标时面板先失去焦点关掉了，别马上又打开
            self.show()

    def show(self):
        U.init(self.root, self.lang)
        w = self.win = tk.Toplevel(self.root, bg=U.C["surface"])
        w.overrideredirect(True)
        w.attributes("-topmost", True, "-alpha", 0.0)
        self.build(w)
        w.update()   # 让卡片先按内容算好高度，再量整个面板
        W, H = U.px(WIDTH), self.outer.winfo_reqheight()
        # 放在任务栏上方、鼠标附近
        area = wt.RECT()
        ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)   # SPI_GETWORKAREA
        pt = wt.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        x = min(max(pt.x - W // 2, area.left + U.px(12)), area.right - W - U.px(12))
        y = area.bottom - H - U.px(12)
        w.geometry(f"{W}x{H}+{x}+{y + U.px(10)}")
        self._shadow(w)
        U.style_window(w)
        w.bind("<FocusOut>", lambda e: self.root.after(80, self._maybe_hide))
        w.bind("<Escape>", lambda e: self.hide())
        w.deiconify()
        w.lift()
        w.focus_force()
        try:
            ctypes.windll.user32.SetForegroundWindow(ctypes.windll.user32.GetParent(w.winfo_id()))
        except Exception:
            pass
        self._animate(x, y, 0)

    def _animate(self, x, y, i, steps=8):
        """往上滑 10px，同时淡入"""
        if not self.win:
            return
        k = (i + 1) / steps
        ease = 1 - (1 - k) ** 3
        self.win.attributes("-alpha", ease)
        self.win.geometry(f"+{x}+{y + int(U.px(10) * (1 - ease))}")
        if i + 1 < steps:
            self.root.after(14, self._animate, x, y, i + 1)

    @staticmethod
    def _shadow(w):
        try:   # 没有标题栏的窗口默认没阴影，给窗口类加上 CS_DROPSHADOW
            hwnd = ctypes.windll.user32.GetParent(w.winfo_id()) or w.winfo_id()
            style = ctypes.windll.user32.GetClassLongPtrW(hwnd, -26)
            ctypes.windll.user32.SetClassLongPtrW(hwnd, -26, style | 0x00020000)
        except Exception:
            pass

    def _maybe_hide(self):
        if self.win and self.root.focus_get() is None:
            self.hide()

    def hide(self):
        if self.win:
            self.win.destroy()
            self.win = None
            self.hidden_at = time.time()

    def run(self, name):
        self.hide()
        self.actions[name]()

    # ---- 内容 ----
    def build(self, w):
        C, px, lang = U.C, U.px, self.lang
        s = self.rec.settings.get()
        cats = self.rec.category_totals()
        total = sum(cats.values())
        fm = lambda sec: U.fmt_minutes(sec, lang)

        outer = tk.Frame(w, bg=C["surface"], padx=px(20), pady=px(18))
        outer.pack(fill="both")
        self.outer = outer
        inner_w = px(WIDTH - 40)

        # 顶部：名字 + 日期，右边是"记录中 / 已暂停"
        top = tk.Frame(outer, bg=C["surface"])
        top.pack(fill="x")
        now = datetime.now()
        wd = self.t("weekdays").split()[now.weekday()]
        date = self.t("date", m=now.month, d=now.day, w=wd, mon=now.strftime("%b"))
        U.label(top, self.t("app"), 11, weight="bold").pack(side="left")
        U.label(top, "  " + date, 9, "text3").pack(side="left", pady=(px(2), 0))
        chip = tk.Canvas(top, height=px(22), width=px(80), bg=C["surface"], highlightthickness=0)
        chip.pack(side="right")
        paused = self.rec.paused
        txt = self.t("paused" if paused else "recording")
        tw = tk.font.Font(font=U.f(8, "bold")).measure(txt) + px(26)
        chip.configure(width=tw)
        chip._img = U.rounded(tw, px(22), px(11), C["hover"] if paused else C["accent_soft"])
        chip.create_image(0, 0, image=chip._img, anchor="nw")
        dot = C["text3"] if paused else C["good"]
        chip.create_oval(px(9), px(8), px(15), px(14), fill=dot, outline=dot)
        chip.create_text(px(20), px(11), text=txt, anchor="w", font=U.f(8, "bold"),
                         fill=C["text2"] if paused else C["accent"])

        # 今天总共
        U.label(outer, self.t("today_label"), 9, "text2").pack(anchor="w", pady=(px(16), 0))
        U.label(outer, fm(total), 26, weight="bold", num=lang == "en").pack(anchor="w")

        # 学习 / 娱乐 / 其他：一根分段横条 + 图例
        bar = tk.Label(outer, bg=C["surface"], bd=0)
        parts = [(cats[k] / total, C[k]) for k in U.CAT_KEYS] if total else []
        bar._img = U.pill_bar(inner_w, px(8), parts, C["track"])
        bar.configure(image=bar._img)
        bar.pack(anchor="w", pady=(px(10), px(8)))
        legend = tk.Frame(outer, bg=C["surface"])
        legend.pack(fill="x")
        for i, k in enumerate(U.CAT_KEYS):
            cell = tk.Frame(legend, bg=C["surface"])
            cell.grid(row=0, column=i, sticky="w")
            legend.grid_columnconfigure(i, weight=1, uniform="c")
            head = tk.Frame(cell, bg=C["surface"])
            head.pack(anchor="w")
            sw = tk.Canvas(head, width=px(8), height=px(8), bg=C["surface"], highlightthickness=0)
            sw._img = U.rounded(px(8), px(8), px(2), C[k])
            sw.create_image(0, 0, image=sw._img, anchor="nw")
            sw.pack(side="left", padx=(0, px(6)))
            U.label(head, self.t(k), 9, "text2").pack(side="left")
            U.label(cell, fm(cats[k]), 10, weight="bold", num=lang == "en").pack(anchor="w")

        # 目标进度
        goals = [(k, s["goals"].get(key) or 0) for k, key in (("study", "study_min"), ("fun", "fun_max"))]
        goals = [(k, g * 60) for k, g in goals if g]
        if goals:
            box = U.Card(outer, pad=12, radius=10, color=C["bg"], border=False)
            box.pack(fill="x", pady=(px(16), 0))
            for k, goal in goals:
                used = cats[k]
                done = used >= goal if k == "study" else used <= goal
                row = tk.Frame(box.body, bg=C["bg"])
                row.pack(fill="x", pady=px(3))
                U.icon_label(row, "book" if k == "study" else "game", 11, "text2").pack(side="left")
                U.label(row, " " + self.t(k), 9, "text").pack(side="left")
                if k == "study":
                    state = ("good", "check") if done else ("text2", None)   # 学习没达标只是"进行中"，不算警告
                else:
                    state = ("text2", None) if done else ("critical", "warning")
                right = tk.Frame(row, bg=C["bg"])
                right.pack(side="right")
                if state[1]:
                    U.icon_label(right, state[1], 9, state[0]).pack(side="right", padx=(px(4), 0))
                U.label(right, self.t("goal_of", used=fm(used), goal=fm(goal)), 9, state[0] if state[1] else "text2",
                        weight="bold").pack(side="right")
                b = tk.Label(box.body, bg=C["bg"], bd=0)
                color = C["critical"] if (k == "fun" and not done) else C[k]
                b._img = U.pill_bar(inner_w - px(24), px(6), [(min(used / goal, 1), color)], C["track"])
                b.configure(image=b._img)
                b.pack(anchor="w", pady=(px(2), px(6)))

        # 今天用得最多
        U.label(outer, self.t("top_today"), 9, "text2").pack(anchor="w", pady=(px(16), px(4)))
        top3 = self.rec.today.most_common(3)
        if not top3:
            U.label(outer, self.t("nothing_today"), 9, "text3").pack(anchor="w")
        for g, sec in top3:
            row = tk.Frame(outer, bg=C["surface"])
            row.pack(fill="x", pady=px(3))
            dot = tk.Canvas(row, width=px(6), height=px(6), bg=C["surface"], highlightthickness=0)
            dot.create_oval(0, 0, px(6) - 1, px(6) - 1, fill=C[S.category(s, g)], outline="")
            dot.pack(side="left", padx=(0, px(8)))
            name = g if len(g) <= 26 else g[:25] + "…"
            U.label(row, name, 10).pack(side="left")
            U.label(row, fm(sec), 10, "text2", num=lang == "en").pack(side="right")

        # 按钮
        tk.Frame(outer, bg=C["line"], height=1).pack(fill="x", pady=(px(16), px(12)))
        U.Button(outer, self.t("open_report"), icon="chart", kind="primary", width=inner_w, height=38,
                 command=lambda: self.run("report")).pack(fill="x")
        row = tk.Frame(outer, bg=C["surface"])
        row.pack(fill="x", pady=(px(6), 0))
        third = (inner_w - px(8)) // 3
        for i, (key, icon, name) in enumerate((
                ("btn_settings", "settings", "settings"),
                ("btn_resume" if paused else "btn_pause", "play" if paused else "pause", "pause"),
                ("btn_quit", "power", "quit"))):
            U.Button(row, self.t(key), icon=icon, kind="ghost", width=third, height=34, size=9,
                     command=lambda n=name: self.run(n)).pack(side="left", padx=(0 if i == 0 else px(4), 0))


def run(rec):
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)   # 高分屏上字不发虚（要在创建窗口之前）
    except Exception:
        pass
    root = tk.Tk()
    root.withdraw()
    U.init(root, S.language(rec.settings.get()))
    events = queue.Queue()
    icon = None

    def summary():
        if rec.paused:
            return S.tr(S.language(rec.settings.get()), "paused_tip")
        c = rec.category_totals()
        lang = S.language(rec.settings.get())
        fm = lambda sec: U.fmt_minutes(sec, lang)
        return S.tr(lang, "today", total=fm(sum(c.values())), study=fm(c["study"]), fun=fm(c["fun"]))

    def refresh():
        icon.title = summary()[:127]   # Windows 的提示文字最长 127 个字
        icon.icon = make_icon(rec.paused)

    def toggle_pause():
        rec.paused = not rec.paused
        refresh()

    def quit_():
        rec.stopped.set()
        icon.stop()
        root.quit()

    actions = {
        "report": lambda: threading.Thread(target=T.report, daemon=True).start(),
        "settings": T.open_settings,
        "pause": toggle_pause,
        "quit": quit_,
    }
    panel = Panel(root, rec, actions)

    def poll():
        try:
            while True:
                events.get_nowait()()
        except queue.Empty:
            pass
        root.after(50, poll)

    icon = TrayIcon(lambda: events.put(panel.toggle), "ScreenTimeTracker", make_icon(False), "Screen Time Tracker")
    rec.on_update = lambda: events.put(refresh)
    icon.run_detached()
    events.put(refresh)
    poll()
    root.mainloop()
