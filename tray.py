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
from PIL import ImageTk

import settings as S
import tracker as T
import ui_theme as U

WIDTH = 372    # 面板宽度（设计像素）
B = U.BLACK    # 经典黑配色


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
    """点托盘图标弹出来的黑色面板。整块用 PIL 画成一张图（U.Painter），按钮的悬停效果另外贴小图"""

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
        w = self.win = tk.Toplevel(self.root, bg=B["bg"])
        w.overrideredirect(True)
        w.attributes("-topmost", True, "-alpha", 0.0)
        img, H, self.buttons = self.paint()
        W = U.px(WIDTH)
        cv = self.canvas = tk.Canvas(w, width=img.width, height=img.height, bg=B["bg"], highlightthickness=0, bd=0)
        cv.pack()
        self._img = ImageTk.PhotoImage(img)
        cv.create_image(0, 0, image=self._img, anchor="nw")
        self.hover_item, self.hovered = None, None
        cv.bind("<Motion>", self._motion)
        cv.bind("<Leave>", lambda e: self._set_hover(None))
        cv.bind("<ButtonRelease-1>", self._click)
        H = img.height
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

    # ---- 按钮：鼠标移上去换成"悬停"那张小图 ----
    def _hit(self, e):
        s = U.SCALE
        for b in self.buttons:
            x, y, w, h = b["rect"]
            if x * s <= e.x <= (x + w) * s and y * s <= e.y <= (y + h) * s:
                return b
        return None

    def _motion(self, e):
        self._set_hover(self._hit(e))

    def _set_hover(self, b):
        if b is self.hovered:
            return
        self.hovered = b
        if self.hover_item:
            self.canvas.delete(self.hover_item)
            self.hover_item = None
        self.canvas.configure(cursor="hand2" if b else "")
        if b:
            x, y, w, h = b["rect"]
            self._hover_img = ImageTk.PhotoImage(self.button_image(b, hover=True))
            self.hover_item = self.canvas.create_image(round(x * U.SCALE), round(y * U.SCALE),
                                                       image=self._hover_img, anchor="nw")

    def _click(self, e):
        b = self._hit(e)
        if b:
            self.run(b["action"])

    def draw_button(self, P, b, x, y, hover=False):
        _, _, w, h = b["rect"]
        bg = b["hover"] if hover else b["bg"]
        P.rect(x, y, w, h, h / 2, bg)
        iw = P.measure(U.ICONS[b["icon"]], "icon", 13)
        tw = P.measure(b["text"], "bold", 12.5) if b["text"] else 0
        cx = x + (w - iw - tw - (6 if tw else 0)) / 2
        P.text(cx, y + h / 2 + 1, U.ICONS[b["icon"]], "icon", 13, b["fg"], "lm")
        if tw:
            P.text(cx + iw + 6, y + h / 2, b["text"], "bold", 12.5, b["fg"], "lm")

    def button_image(self, b, hover):
        _, _, w, h = b["rect"]
        P = U.Painter(w, h, B["board"])
        self.draw_button(P, b, 0, 0, hover)
        return P.image()

    # ---- 画整块面板 ----
    def paint(self):
        lang, s = self.lang, self.rec.settings.get()
        cats = self.rec.category_totals()
        total = sum(cats.values())
        foc = self.rec.focus
        tt = self.t
        W, pad = WIDTH, 16
        P = U.Painter(W, 900, B["board"])

        def short(sec):
            m = int(round(sec / 60))
            return f"{m // 60}h{m % 60:02d}m" if m >= 60 and m % 60 else (f"{m // 60}h" if m >= 60 else f"{m}m")

        def big(x, y, sec, color, size=30):
            """大号数字：1h 05m 或 12 分钟"""
            m = int(round(sec / 60))
            parts = ([(str(m // 60), True), ("h", False), (f"{m % 60:02d}", True), ("m", False)] if m >= 60
                     else [(str(m), True), (tt("unit_min"), False)])
            for txt, is_num in parts:
                if is_num:
                    x += P.text(x, y, txt, "num", size, color)
                else:
                    x += P.text(x + 2, y, txt, "bold" if not txt.isascii() else "num2", size * .45, color) + 5

        # 顶栏："屏幕时间"双色，右边是 记录中 / 已暂停
        y = pad + 22
        x = pad + 4 + P.text(pad + 4, y, tt("app_a"), "bold", 19, B["text"])
        P.text(x, y, tt("app_b"), "bold", 19, B["study"])
        paused = self.rec.paused
        chip = tt("paused" if paused else "recording")
        cw = P.measure(chip, "bold", 11) + 30
        cx = W - pad - cw
        P.rect(cx, y - 19, cw, 26, 13, "#26262b" if paused else "#10261f")
        P.circle(cx + 13, y - 6, 3.5, B["muted"] if paused else B["study"])
        P.text(cx + 22, y - 6, chip, "bold", 11, B["muted"] if paused else B["study"], "lm")
        now = datetime.now()
        wd = tt("weekdays").split()[now.weekday()]
        P.text(pad + 4, y + 22, tt("date", m=now.month, d=now.day, w=wd, mon=now.strftime("%b")) + now.strftime("  %H:%M"),
               "text", 11.5, B["muted"])

        # 今天实际在用：大数字 + 按分类的分段条，图例太长就换行
        y += 38
        iw = W - 2 * pad
        keys = S.cat_ids(s) + ["other"]
        name = lambda c: S.cat_name(s, c, lang)
        color = lambda c: S.cat_color(s, c)
        bx, bw = pad + 16, iw - 32
        legend, lx, ly = [], 0, 0
        for c in keys:
            if c == "other" or cats[c] or c in S.pinned(s, cats):
                label = f"{name(c)} {short(cats[c])}"
                w_ = 14 + P.measure(label, "text", 11.5)
                if lx and lx + w_ > bw:
                    lx, ly = 0, ly + 20
                legend.append((lx, ly, c, label))
                lx += w_ + 14
        hh = 124 + ly
        P.rect(pad, y, iw, hh, 18, "#121217", outline="#222229")
        P.text(pad + 16, y + 26, tt("active_today"), "text", 11.5, B["muted"])
        big(pad + 16, y + 70, total, B["text"], 40)
        by = y + 84
        parts = [(cats[c], color(c)) for c in keys if cats[c]]
        if parts:
            xx = bx
            for i, (v, c) in enumerate(parts):
                ww = max(v / total * bw - (3 if i < len(parts) - 1 else 0), 3)
                P.rect(xx, by, ww, 8, 3, c)
                xx += ww + 3
        else:
            P.rect(bx, by, bw, 8, 3, B["track"])
        for lx, ly, c, label in legend:
            P.rect(bx + lx, by + 18 + ly, 8, 8, 2, color(c))
            P.text(bx + lx + 14, by + 26 + ly, label, "text", 11.5, B["soft"])

        # 上面两个彩色大块：设置里选的两个分类（没选就用今天用得最多的）
        y += hh + 10
        tw_, th = (iw - 10) / 2, 112
        for col, k in enumerate(S.pinned(s, cats)):
            cdef = S.cat_def(s, k)
            x0 = pad + col * (tw_ + 10)
            P.rect(x0, y, tw_, th, 18, color(k))
            ink, dim = B["ink"], U.mix(color(k), B["ink"], .7)
            P.text(x0 + 14, y + 24, P.fit(name(k), "bold", 12, tw_ * .45), "bold", 12, dim)
            used = cats[k]
            kind = cdef.get("goal", "none")
            goal = (cdef.get("minutes") or 0) * 60 if kind != "none" else 0
            big(x0 + 14, y + 62, used, ink, 30)
            track = U.mix(color(k), B["ink"], .16)
            if not goal:
                P.text(x0 + tw_ - 14, y + 24, tt("no_goal"), "bold", 11, dim, "rs")
                p = used / total if total else 0
                P.rect(x0 + 14, y + th - 36, tw_ - 28, 7, 3.5, track)
                if p:
                    P.rect(x0 + 14, y + th - 36, max((tw_ - 28) * p, 7), 7, 3.5, ink)
                P.text(x0 + 14, y + th - 12, tt("share", p=round(p * 100)), "bold", 11, dim)
            elif kind == "min":
                # 每天至少：半圆仪表，离目标还差多少
                P.text(x0 + tw_ - 14, y + 24, tt("goal_short", t=short(goal)), "bold", 11, dim, "rs")
                gx, gy, gr = x0 + tw_ - 14 - 34, y + th - 18, 34
                P.arc(gx, gy, gr, 9, 180, 360, track)
                k_ = min(used / goal, 1)
                if k_ > 0:
                    P.arc(gx, gy, gr, 9, 180, 180 + 180 * k_, ink)
                P.text(gx, gy - 3, f"{round(used / goal * 100)}%", "num", 12, ink, "ms")
                P.text(x0 + 14, y + th - 12, tt("reached") if used >= goal else tt("left", t=short(goal - used)),
                       "bold", 11, dim)
            else:
                # 每天最多：横条 + 上限刻度线，超出的部分画斜纹
                over = used > goal
                P.text(x0 + tw_ - 14, y + 24, tt("over" if over else "remain", t=short(abs(used - goal))), "bold", 11, dim, "rs")
                lx, ly, lw, lh = x0 + 14, y + th - 24, tw_ - 28, 12
                scale = used if over else goal * 1.25
                mx = lx + goal / scale * lw
                P.rect(lx, ly, lw, lh, 6, track)
                if used:
                    P.rect(lx, ly, max(min(used, goal) / scale * lw, lh), lh, 6, ink)
                if over:
                    P.hatch(mx, ly, lx + lw - mx, lh, 6, ink)
                P.rect(mx - 1, ly - 14, 2, lh + 18, 1, "#ffffff")
                lab = tt("limit_short", t=short(goal))
                if mx - lx > lw * .6:
                    P.text(mx - 5, ly - 5, lab, "bold", 10, ink, "rs")
                else:
                    P.text(mx + 5, ly - 5, lab, "bold", 10, ink, "ls")

        # 专注度 / 用得最多：深色块
        y += th + 10
        th2 = 112
        x0 = pad
        P.rect(x0, y, tw_, th2, 18, B["tile"])
        P.circle(x0 + 18, y + 19, 3.5, B["focus"])
        P.text(x0 + 27, y + 24, tt("focus"), "bold", 12, B["text"])
        if foc["longest"]:
            P.text(x0 + tw_ - 14, y + 24, tt("longest", t=short(foc["longest"])), "text", 11, B["muted"], "rs")
        if total:
            xx = x0 + 14 + P.text(x0 + 14, y + 62, str(round(foc["score"] * 100)), "num", 30, B["text"])
            P.text(xx + 2, y + 62, "%", "num2", 14, B["soft"])
        else:
            P.text(x0 + 14, y + 62, "-", "num", 30, B["muted"])
        bx, by, bw, bh = x0 + 14, y + th2 - 34, tw_ - 28, 16
        P.rect(bx, by, bw, bh, 5, B["idle"])
        span = max(foc["end"] - foc["start"], 3600)
        for a, b, deep in foc["runs"]:
            rx = bx + (a - foc["start"]) / span * bw
            rw = max((b - a) / span * bw, .6)
            P.rect(rx, by, rw, bh, 0, B["focus"] if deep else U.mix(B["idle"], B["focus"], .3))
        if foc["runs"]:
            P.text(bx, by + bh + 13, time.strftime("%H:%M", time.gmtime(foc["start"])), "text", 9.5, B["muted"])
            P.text(bx + bw, by + bh + 13, time.strftime("%H:%M", time.gmtime(min(foc["end"], 86399))), "text", 9.5, B["muted"], "rs")

        x0 = pad + tw_ + 10
        P.rect(x0, y, tw_, th2, 18, B["tile"])
        P.circle(x0 + 18, y + 19, 3.5, B["gold"])
        P.text(x0 + 27, y + 24, tt("top3"), "bold", 12, B["text"])
        top = self.rec.today.most_common(3)
        if not top:
            P.text(x0 + 14, y + 56, tt("nothing_today"), "text", 11, B["muted"])
        mx_ = top[0][1] if top else 1
        for i, (g, sec) in enumerate(top):
            ry = y + 50 + i * 22
            tm = short(sec)
            tmw = P.text(x0 + tw_ - 14, ry, tm, "num2", 11, B["muted"], "rs")
            P.text(x0 + 14, ry, P.fit(g, "text", 11.5, tw_ - 34 - tmw), "text", 11.5, B["text"])
            P.rect(x0 + 14, ry + 5, tw_ - 28, 4, 2, B["track"])
            P.rect(x0 + 14, ry + 5, max((tw_ - 28) * sec / mx_, 4), 4, 2, S.cat_color(s, S.category(s, g)))

        # 胶囊按钮：打开报告（主色，占满剩下的宽度）+ 设置 / 暂停 / 退出
        y += th2 + 14
        bh = 40
        small = [("btn_settings", "settings", "settings", B["hover"], B["press"], B["text"]),
                 ("btn_resume" if paused else "btn_pause", "play" if paused else "pause", "pause",
                  "#3a1820" if not paused else "#10261f", "#4a1f2a" if not paused else "#143328",
                  B["fun"] if not paused else B["study"]),
                 ("btn_quit", "power", "quit", B["hover"], B["press"], B["text"])]
        widths = [P.measure(tt(k), "bold", 12.5) + P.measure(U.ICONS[ic], "icon", 13) + 30 for k, ic, *_ in small]
        if sum(widths) + 3 * 8 + 120 > iw:   # 太挤就只留图标
            widths = [bh] * 3
            texts = [""] * 3
        else:
            texts = [tt(k) for k, *_ in small]
        main_w = iw - sum(widths) - 3 * 8
        buttons = [{"rect": (pad, y, main_w, bh), "text": tt("open_report"), "icon": "chart", "action": "report",
                    "bg": B["study"], "hover": B["study_hover"], "fg": B["ink"]}]
        xx = pad + main_w + 8
        for (k, ic, act, bg, hv, fg), w_, txt in zip(small, widths, texts):
            buttons.append({"rect": (xx, y, w_, bh), "text": txt, "icon": ic, "action": act, "bg": bg, "hover": hv, "fg": fg})
            xx += w_ + 8
        for b in buttons:
            self.draw_button(P, b, b["rect"][0], b["rect"][1])
        H = y + bh + pad
        return P.image(H), H, buttons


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
        c, s = rec.category_totals(), rec.settings.get()
        lang = S.language(s)
        fm = lambda sec: U.fmt_minutes(sec, lang)
        sep = "，" if lang == "zh" else ", "
        parts = sep.join(f"{S.cat_name(s, k, lang)} {fm(c[k])}" for k in S.pinned(s, c))
        return S.tr(lang, "today", total=fm(sum(c.values())), cats=parts)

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
