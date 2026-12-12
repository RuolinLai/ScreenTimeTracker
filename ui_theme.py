"""
设置窗口和托盘面板共用的设计系统：颜色、字体、间距，以及几个自己画的控件
（圆角卡片、按钮、分段选择、加减步进器、开关）。

tkinter 自带的控件很难做好看，所以这里大部分控件是用 Canvas 自己画的，
圆角用 PIL 先画成抗锯齿的图片再贴上去，边缘才不会有锯齿。
颜色是"经典黑"：纯黑底、深灰圆角卡片，学习青绿、娱乐玫红，和报告页面同一套。
"""

import ctypes
import tkinter as tk
import tkinter.font
import winreg

from PIL import Image, ImageDraw, ImageTk

# ---------------- 颜色 ----------------

LIGHT = {
    "bg": "#f4f4f7", "sidebar": "#ececf1", "surface": "#ffffff", "hover": "#f1f1f5", "press": "#e8e8ee",
    "line": "#e3e3e9", "text": "#1a1a1f", "text2": "#5c5c68", "text3": "#8d8d98",
    "accent": "#5b4bdb", "accent_hover": "#4c3dc9", "accent_soft": "#ecebfc", "on_accent": "#ffffff",
    "study": "#257de0", "fun": "#f47230", "other": "#c4c4cc",
    "good": "#0e7a23", "critical": "#d33435", "track": "#ececf1",
}
DARK = {
    "bg": "#1b1b1f", "sidebar": "#161619", "surface": "#25252a", "hover": "#2e2e34", "press": "#36363d",
    "line": "#33333a", "text": "#ededf0", "text2": "#a8a8b3", "text3": "#75757f",
    "accent": "#9887ef", "accent_hover": "#a99af3", "accent_soft": "#2d2a47", "on_accent": "#16141f",
    "study": "#338ced", "fun": "#e76624", "other": "#55555e",
    "good": "#3cc95a", "critical": "#eb6263", "track": "#303036",
}
CAT_KEYS = ("study", "fun", "other")


def dark_mode():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


# 经典黑：设置窗口、托盘面板、报告都用这一套（不再跟着 Windows 的浅色 / 深色走）
CLASSIC = {
    "bg": "#000000", "sidebar": "#000000", "surface": "#111114", "tile": "#1c1c1f", "hover": "#1a1a1f",
    "press": "#26262c", "line": "#1f1f25", "text": "#f4f4f6", "text2": "#a9a9b1", "text3": "#7c7c85",
    "accent": "#5fe0c8", "accent_hover": "#7ce8d5", "accent_soft": "#10261f", "on_accent": "#0b0b0e",
    "study": "#5fe0c8", "fun": "#ff6b8b", "other": "#62626b",
    "good": "#5fe0c8", "critical": "#ff6b8b", "track": "#1f1f24",
}
C = CLASSIC

# ---------------- 字体、尺寸 ----------------

ICON_FONT = "Segoe Fluent Icons"
ICONS = {   # Segoe Fluent Icons 里的图标
    "down": "\ue70d",
    "chart": "", "settings": "", "pause": "", "play": "", "power": "",
    "tag": "", "flag": "", "bell": "", "globe": "", "folder": "",
    "add": "", "delete": "", "search": "", "check": "", "clock": "",
    "minus": "", "info": "", "book": "", "game": "", "warning": "",
}
SCALE = 1.0


def px(n):
    """设计稿里的像素 -> 屏幕像素（高分屏会放大）"""
    return int(round(n * SCALE))


def init(root, lang):
    """在创建任何控件之前调用：确定缩放比例和字体"""
    global SCALE, FONT, FONT_NUM
    SCALE = root.winfo_fpixels("1i") / 96
    families = set(tkinter.font.families())
    FONT = "Microsoft YaHei UI" if lang == "zh" else "Segoe UI Variable Text"
    FONT_NUM = "Segoe UI Variable Display" if "Segoe UI Variable Display" in families else "Segoe UI"
    if ICON_FONT not in families:
        globals()["ICON_FONT"] = "Segoe MDL2 Assets"
    root.configure(bg=C["bg"])


FONT, FONT_NUM = "Segoe UI", "Segoe UI"


def f(size, weight="normal", num=False):
    return (FONT_NUM if num else FONT, size, weight)


def icon_font(size=11):
    return (ICON_FONT, size)


# ---------------- Windows 窗口外观 ----------------

def style_window(win, rounded=True):
    """Windows 11：圆角、深色标题栏、标题栏颜色和背景一致"""
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        dwm = ctypes.windll.dwmapi.DwmSetWindowAttribute
        val = ctypes.c_int
        if rounded:
            dwm(hwnd, 33, ctypes.byref(val(2)), 4)                                   # 圆角
        dwm(hwnd, 20, ctypes.byref(val(1)), 4)                                       # 深色标题栏
        bgr = int(C["bg"][5:7] + C["bg"][3:5] + C["bg"][1:3], 16)
        dwm(hwnd, 35, ctypes.byref(val(bgr)), 4)                                     # 标题栏颜色
    except Exception:
        pass   # 旧版 Windows 不支持就算了


# ---------------- 抗锯齿圆角图片 ----------------

_cache = {}


def rounded(w, h, r, fill, outline=None, width=1):
    """画一个抗锯齿的圆角矩形，返回 PhotoImage（有缓存）"""
    key = (w, h, r, fill, outline, width)
    if key not in _cache:
        k = 3   # 放大 3 倍画再缩小，边缘就平滑了
        im = Image.new("RGBA", (max(w, 1) * k, max(h, 1) * k), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((0, 0, w * k - 1, h * k - 1), radius=r * k, fill=fill,
                            outline=outline, width=width * k if outline else 0)
        _cache[key] = ImageTk.PhotoImage(im.resize((max(w, 1), max(h, 1)), Image.LANCZOS))
    return _cache[key]


def pill_bar(w, h, parts, track):
    """一条圆头的横条：parts 是 [(比例, 颜色)]，段与段之间留 2px 空隙"""
    key = ("bar", w, h, tuple(parts), track)
    if key not in _cache:
        k = 3
        W, H = max(w, 1) * k, max(h, 1) * k
        mask = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, H - 1), radius=H // 2, fill=255)
        layer = Image.new("RGBA", (W, H), track)
        d = ImageDraw.Draw(layer)
        segs = [(p, c) for p, c in parts if p > 0]
        x = 0
        for i, (p, c) in enumerate(segs):
            x2 = x + p * W
            d.rectangle((x, 0, x2 - 1, H), fill=c)
            if i < len(segs) - 1:
                d.rectangle((x2 - 2 * k, 0, x2, H), fill=(0, 0, 0, 0))   # 2px 空隙
            x = x2
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        im.paste(layer, (0, 0), mask)
        _cache[key] = ImageTk.PhotoImage(im.resize((max(w, 1), max(h, 1)), Image.LANCZOS))
    return _cache[key]


def app_icon_image(paused=False, size=64):
    """应用图标：圆角方块里一个小钟（托盘、窗口标题栏共用）"""
    k = 4
    S = 64 * k
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    color = (150, 150, 158) if paused else (95, 224, 200)   # 记录中是学习的青绿色，暂停是灰色
    ink = (11, 11, 14)
    d.rounded_rectangle((2 * k, 2 * k, 62 * k, 62 * k), radius=18 * k, fill=color)
    d.ellipse((14 * k, 14 * k, 50 * k, 50 * k), outline=ink, width=5 * k)
    d.rounded_rectangle((30 * k, 20 * k, 34 * k, 33 * k), radius=2 * k, fill=ink)
    d.line((32 * k, 32 * k, 40 * k, 38 * k), fill=ink, width=4 * k)
    return img.resize((size, size), Image.LANCZOS)


def app_icon():
    return ImageTk.PhotoImage(app_icon_image())


# ---------------- 控件 ----------------

class Card(tk.Frame):
    """圆角卡片：背景是一张圆角图片，内容放在 .body 里，高度跟着内容走"""

    def __init__(self, parent, pad=16, radius=20, color=None, border=False, **kw):
        bg = parent.cget("bg")
        super().__init__(parent, bg=bg, **kw)
        self.color, self.radius, self.border = color or C["surface"], px(radius), border
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, height=1, width=1)
        self.canvas.pack(fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=self.color)
        self.pad = px(pad)
        self.win = self.canvas.create_window(self.pad, self.pad, window=self.body, anchor="nw")
        self.img = self.canvas.create_image(0, 0, anchor="nw")
        self.canvas.tag_lower(self.img)
        self.body.bind("<Configure>", self._fit)
        self.canvas.bind("<Configure>", self._fit)

    def _fit(self, _=None):
        w = self.canvas.winfo_width()
        h = self.body.winfo_reqheight() + 2 * self.pad
        if int(self.canvas.cget("height")) != h:
            self.canvas.configure(height=h)
        self.canvas.itemconfigure(self.win, width=max(w - 2 * self.pad, 1))
        if w > 1:
            self.canvas.itemconfigure(self.img, image=rounded(
                w, h, self.radius, self.color, C["line"] if self.border else None))


class Button(tk.Canvas):
    """圆角按钮，kind = primary（主色）/ ghost（透明，悬停变灰）/ soft（浅灰底）"""

    def __init__(self, parent, text="", icon=None, command=None, kind="soft", size=10, width=None,
                 height=34, anchor="center", fg=None):
        bg = parent.cget("bg")
        self.kind, self.command, self.anchor = kind, command, anchor
        self.font, self.ifont = f(size, "bold" if kind == "primary" else "normal"), icon_font(size + 1)
        tmp = tkinter.font.Font(font=self.font)
        tw = tmp.measure(text) if text else 0
        iw = px(size + 8) if icon else 0
        w = width or (tw + iw + px(28 if text else 14))
        super().__init__(parent, width=w, height=px(height), bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self.w, self.h, self.text, self.icon, self.fg = w, px(height), text, icon, fg
        self.state = "normal"
        self.bind("<Enter>", lambda e: self._draw("hover"))
        self.bind("<Leave>", lambda e: self._draw("normal"))
        self.bind("<ButtonPress-1>", lambda e: self._draw("press"))
        self.bind("<ButtonRelease-1>", self._click)
        self.bind("<Configure>", lambda e: (setattr(self, "w", e.width), self._draw(self.state)))
        self._draw("normal")

    def _colors(self, state):
        if self.kind == "primary":
            return {"normal": C["accent"], "hover": C["accent_hover"], "press": C["accent_hover"]}[state], C["on_accent"]
        if self.kind == "ghost":
            return {"normal": None, "hover": C["hover"], "press": C["press"]}[state], self.fg or C["text"]
        return {"normal": C["hover"], "hover": C["press"], "press": C["line"]}[state], self.fg or C["text"]

    def _draw(self, state):
        self.state = state
        self.delete("all")
        bg, fg = self._colors(state)
        if bg:
            self._img = rounded(self.w, self.h, self.h // 2, bg)
            self.create_image(0, 0, image=self._img, anchor="nw")
        x = px(14) if self.anchor == "w" else None
        cy = self.h // 2
        if self.anchor == "w":
            if self.icon:
                self.create_text(x, cy, text=ICONS[self.icon], font=self.ifont, fill=fg, anchor="w")
                x += px(28)
            self.create_text(x, cy, text=self.text, font=self.font, fill=fg, anchor="w")
        else:
            items = []
            if self.icon:
                items.append(self.create_text(0, cy, text=ICONS[self.icon], font=self.ifont, fill=fg, anchor="w"))
            if self.text:
                items.append(self.create_text(0, cy, text=self.text, font=self.font, fill=fg, anchor="w"))
            total = sum(self.bbox(i)[2] - self.bbox(i)[0] for i in items) + (px(8) if len(items) == 2 else 0)
            x = (self.w - total) // 2
            for i in items:
                bx = self.bbox(i)
                self.move(i, x - bx[0], 0)
                x += bx[2] - bx[0] + px(8)

    def _click(self, e):
        self._draw("hover" if 0 <= e.x <= self.w and 0 <= e.y <= self.h else "normal")
        if self.command and 0 <= e.x <= self.w and 0 <= e.y <= self.h:
            self.command()

    def set(self, text=None, icon=None):
        if text is not None:
            self.text = text
        if icon is not None:
            self.icon = icon
        self._draw(self.state)


class Segmented(tk.Canvas):
    """分段选择：几个选项排成一行，选中的那段填色。colors 可以给每个选项不同的选中颜色"""

    def __init__(self, parent, options, value, command=None, colors=None, seg_w=64, height=30, size=9):
        bg = parent.cget("bg")
        self.options, self.value, self.command = options, value, command   # options: [(值, 文字)]
        self.colors = colors or {}
        self.sw, self.h = px(seg_w), px(height)
        self.font = f(size)
        super().__init__(parent, width=self.sw * len(options), height=self.h, bg=bg, highlightthickness=0, bd=0,
                         cursor="hand2")
        self.hover = None
        self.bind("<Motion>", lambda e: self._hover(e.x // self.sw))
        self.bind("<Leave>", lambda e: self._hover(None))
        self.bind("<ButtonRelease-1>", self._click)
        self._draw()

    def _hover(self, i):
        if i != self.hover:
            self.hover = i
            self._draw()

    def _draw(self):
        self.delete("all")
        W = self.sw * len(self.options)
        self._imgs = [rounded(W, self.h, self.h // 2, C["track"])]
        self.create_image(0, 0, image=self._imgs[0], anchor="nw")
        for i, (val, label) in enumerate(self.options):
            x = i * self.sw
            on = val == self.value
            if on or self.hover == i:
                color = self.colors.get(val, C["accent"]) if on else C["press"]
                img = rounded(self.sw - px(4), self.h - px(4), (self.h - px(4)) // 2, color)
                self._imgs.append(img)
                self.create_image(x + px(2), px(2), image=img, anchor="nw")
            fg = C["on_accent"] if on else C["text2"]
            self.create_text(x + self.sw // 2, self.h // 2, text=label, font=f(9, "bold" if on else "normal"), fill=fg)

    def _click(self, e):
        i = e.x // self.sw
        if 0 <= i < len(self.options) and self.options[i][0] != self.value:
            self.value = self.options[i][0]
            self._draw()
            if self.command:
                self.command(self.value)


class Stepper(tk.Frame):
    """− 数字 ＋：分钟数，0 显示成"关" """

    def __init__(self, parent, value, command=None, step=10, maximum=1440, off_text="—", unit=""):
        bg = parent.cget("bg")
        super().__init__(parent, bg=bg)
        self.value, self.command, self.step, self.max, self.off, self.unit = int(value or 0), command, step, maximum, off_text, unit
        self.minus = Button(self, icon="minus", command=lambda: self.change(-1), kind="soft", width=px(32), height=32, size=8)
        self.minus.pack(side="left")
        self.label = tk.Label(self, bg=bg, fg=C["text"], font=f(11, "bold", num=True), width=6)
        self.label.pack(side="left", padx=px(4))
        self.plus = Button(self, icon="add", command=lambda: self.change(1), kind="soft", width=px(32), height=32, size=8)
        self.plus.pack(side="left")
        self.label.bind("<MouseWheel>", lambda e: self.change(1 if e.delta > 0 else -1))
        self._show()

    def change(self, d):
        self.value = max(0, min(self.max, self.value + d * self.step))
        self._show()
        if self.command:
            self.command(self.value)

    def _show(self):
        self.label.configure(text=f"{self.value}{self.unit}" if self.value else self.off,
                             fg=C["text"] if self.value else C["text3"])


class Toggle(tk.Canvas):
    """开关"""

    def __init__(self, parent, value=False, command=None):
        bg = parent.cget("bg")
        super().__init__(parent, width=px(40), height=px(22), bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self.value, self.command = value, command
        self.bind("<ButtonRelease-1>", self._click)
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h = px(40), px(22)
        self._img = rounded(w, h, h // 2, C["accent"] if self.value else C["press"])
        self.create_image(0, 0, image=self._img, anchor="nw")
        d = h - px(6)
        x = w - d - px(3) if self.value else px(3)
        self._knob = rounded(d, d, d // 2, "#ffffff")
        self.create_image(x, px(3), image=self._knob, anchor="nw")

    def _click(self, _):
        self.value = not self.value
        self._draw()
        if self.command:
            self.command(self.value)


def label(parent, text, size=10, color="text", weight="normal", num=False, **kw):
    return tk.Label(parent, text=text, bg=parent.cget("bg"), fg=C[color], font=f(size, weight, num), **kw)


def icon_label(parent, name, size=12, color="text2", **kw):
    return tk.Label(parent, text=ICONS[name], bg=parent.cget("bg"), fg=C[color], font=icon_font(size), **kw)


def fmt_minutes(sec, lang):
    m = int(sec // 60)
    if lang == "zh":
        return f"{m // 60}小时{m % 60}分" if m >= 60 else f"{m}分钟"
    return f"{m // 60}h {m % 60}m" if m >= 60 else f"{m}m"


# ================= 经典黑：托盘面板用的颜色和"画板" =================
#
# 面板整块先用 PIL 画成一张图：形状放大 3 倍画再缩小（边缘平滑），
# 文字在缩小之后再写上去（FreeType 自己会抗锯齿，字才清楚）。

import os

BLACK = {
    "bg": "#000000", "board": "#0f0f12", "tile": "#1c1c1f", "tile2": "#141418", "line": "#24242a",
    "hover": "#1e1e23", "press": "#2a2a31", "text": "#f4f4f6", "muted": "#8b8b93", "soft": "#c9c9cf",
    "ink": "#0b0b0e", "study": "#5fe0c8", "study_hover": "#7ce8d5", "fun": "#ff6b8b", "focus": "#b4a6ff",
    "gold": "#f2c46d", "other": "#62626b", "idle": "#26262b", "track": "#2a2a2f",
}

_FONTS_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
_FONT_FILES = {
    "text": ["msyh.ttc", "segoeui.ttf"], "bold": ["msyhbd.ttc", "segoeuib.ttf"],
    "num": ["segoeuib.ttf", "msyhbd.ttc"], "num2": ["seguisb.ttf", "msyhbd.ttc"],
    "icon": ["SegoeIcons.ttf", "segmdl2.ttf"],
}
_font_cache = {}


def pil_font(kind, size):
    key = (kind, size)
    if key not in _font_cache:
        from PIL import ImageFont
        for name in _FONT_FILES[kind]:
            try:
                _font_cache[key] = ImageFont.truetype(os.path.join(_FONTS_DIR, name), size)
                break
            except OSError:
                continue
        else:
            _font_cache[key] = ImageFont.load_default()
    return _font_cache[key]


def _rgba(c, a=255):
    c = c.lstrip("#")
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), a)


def mix(c1, c2, k):
    """两种颜色按比例混合：k=0 是 c1，k=1 是 c2"""
    a, b = _rgba(c1), _rgba(c2)
    return "#%02x%02x%02x" % tuple(round(a[i] + (b[i] - a[i]) * k) for i in range(3))


class Painter:
    """在一张图上按"设计像素"画东西，最后 image() 拿到屏幕像素的图"""
    K = 3

    def __init__(self, w, h, bg, scale=None):
        self.s = scale or SCALE
        self.w, self.h = w, h
        k = self.s * self.K
        self.hi = Image.new("RGBA", (round(w * k), round(h * k)), _rgba(bg))
        self.d = ImageDraw.Draw(self.hi)
        self.texts = []

    def _p(self, *v):
        k = self.s * self.K
        return [round(x * k) for x in v]

    # ---- 形状 ----
    def rect(self, x, y, w, h, r, fill, outline=None, width=1):
        self.d.rounded_rectangle(self._p(x, y, x + w, y + h), radius=self._p(r)[0], fill=_rgba(fill),
                                 outline=_rgba(outline) if outline else None,
                                 width=self._p(width)[0] if outline else 0)

    def circle(self, cx, cy, r, fill):
        self.d.ellipse(self._p(cx - r, cy - r, cx + r, cy + r), fill=_rgba(fill))

    def arc(self, cx, cy, r, width, start, end, fill):
        """圆弧（角度：0 是右边，顺时针），两头是圆的"""
        import math
        if end <= start:
            return
        self.d.arc(self._p(cx - r, cy - r, cx + r, cy + r), start, end, fill=_rgba(fill), width=self._p(width)[0])
        rm = r - width / 2
        for a in (start, end):
            t = math.radians(a)
            self.circle(cx + rm * math.cos(t), cy + rm * math.sin(t), width / 2, fill)

    def hatch(self, x, y, w, h, r, color, gap=6, line=2.2, round_left=False):
        """斜纹（超出上限的部分）"""
        X, Y, W, H = self._p(x, y, w, h)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ld = ImageDraw.Draw(layer)
        step, lw = self._p(gap)[0], self._p(line)[0]
        for i in range(-H, W + H, step):
            ld.line((i, H, i + H, 0), fill=_rgba(color), width=lw)
        mask = Image.new("L", (W, H), 0)
        md = ImageDraw.Draw(mask)
        R = self._p(r)[0]
        md.rounded_rectangle((0, 0, W - 1, H - 1), radius=R, fill=255)
        if not round_left:
            md.rectangle((0, 0, R, H), fill=255)
        from PIL import ImageChops
        layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
        self.hi.alpha_composite(layer, (X, Y))

    # ---- 文字（缩小之后再写） ----
    def measure(self, text, kind, size):
        return pil_font(kind, round(size * self.s)).getlength(text) / self.s

    def text(self, x, y, text, kind, size, fill, anchor="ls"):
        """anchor 用 PIL 的写法：ls = 左边、基线；rs = 右边、基线；mm = 正中"""
        self.texts.append((x, y, text, kind, size, fill, anchor))
        return self.measure(text, kind, size)

    def fit(self, text, kind, size, width):
        """太长就截短加"…" """
        if self.measure(text, kind, size) <= width:
            return text
        while text and self.measure(text + "…", kind, size) > width:
            text = text[:-1]
        return text + "…"

    def image(self, height=None):
        h = height or self.h
        hi = self.hi.crop((0, 0, self.hi.width, round(h * self.s * self.K)))
        im = hi.resize((round(self.w * self.s), round(h * self.s)), Image.LANCZOS)
        d = ImageDraw.Draw(im)
        for x, y, text, kind, size, fill, anchor in self.texts:
            d.text((x * self.s, y * self.s), text, font=pil_font(kind, round(size * self.s)), fill=_rgba(fill), anchor=anchor)
        return im
