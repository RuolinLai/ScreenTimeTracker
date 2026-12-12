"""
设置窗口：左边是导航，右边是内容。改了马上自动保存到 settings.json，
正在运行的记录程序会自动读到新设置。

    python tracker.py settings

界面控件（卡片、分段选择、步进器……）在 ui_theme.py 里，颜色和托盘面板、报告是同一套。
"""

import ctypes
import os
import threading
import tkinter as tk
from collections import Counter
from tkinter import ttk

import settings as S
import tracker as T
import ui_theme as U
from ui_theme import C, px

MAX_ROWS = 80   # 分类页一次最多显示多少行（太多 tkinter 会卡）

TEXT = {
    "zh": {
        "subtitle": "设置", "saved": "已自动保存", "saving": "正在保存…",
        "cat_title": "归类", "cat_desc": "给最近30天用过的每一项选个分类。报告和托盘面板会按分类统计时间。分类本身在「分类和目标」里增删改。",
        "search": "搜索网站或程序", "only_uncat": "只看未分类", "loading": "正在读取最近30天的记录…",
        "n_other": "未分类", "items": "{n} 项",
        "more": "还有 {n} 项没显示，用上面的搜索框找。", "none_found": "没有找到符合的项目。",
        "goal_title": "分类和目标", "goal_desc": "改名字、点色块换颜色、给每个分类设每天的目标。「每天至少」达到时会弹通知；「每天最多」超过之后还在用，每15分钟提醒一次。没归类的都算「其他」。",
        "g_none": "不设目标", "g_min": "每天至少", "g_max": "每天最多", "pin": "放在上面",
        "pin_d": "报告和托盘面板最上面的两个彩色大块，显示「放在上面」的两个分类。",
        "cat_add": "添加分类", "cat_new": "新分类", "del_q": "删除分类「{n}」？\n归到它下面的 {k} 项会变回「其他」。",
        "off": "未设置", "min": " 分钟",
        "lim_title": "提醒", "lim_desc": "给单独某一项设提醒。中间切走不到5分钟不算断开；超过之后还在用，每15分钟再提醒一次。",
        "lim_cont": "连着最多", "lim_daily": "每天最多", "lim_add": "添加提醒",
        "lim_empty": "还没有提醒。点下面的按钮给某个游戏或网站加一个。",
        "gen_title": "通用", "gen_desc": "语言和高级选项。",
        "lang": "语言", "lang_d": "托盘面板、设置窗口和提醒通知用的语言。报告在报告页面右上角单独切换。",
        "lang_auto": "跟随系统",
        "adv": "高级规则", "adv_d": "程序改名、网页合并、哪些窗口不算离开，写在这几个文件里，用记事本改：",
        "open_folder": "打开文件夹",
        "privacy": "隐私", "privacy_d": "所有记录只保存在这台电脑上（data 文件夹），不会上传到任何地方。",
    },
    "en": {
        "subtitle": "Settings", "saved": "Saved automatically", "saving": "Saving…",
        "cat_title": "Sort items", "cat_desc": "Pick a category for everything you used in the last 30 days. The report and tray panel total time by category. Add, rename or remove categories under Categories & goals.",
        "search": "Search sites or apps", "only_uncat": "Uncategorized only", "loading": "Reading the last 30 days of records…",
        "n_other": "Uncategorized", "items": "{n} items",
        "more": "{n} more not shown; use the search box above.", "none_found": "Nothing matches.",
        "goal_title": "Categories & goals", "goal_desc": "Rename, click the dot to change colour, and set a daily goal for each category. \"At least\" goals notify you when reached; after an \"at most\" limit you're reminded every 15 minutes. Anything not sorted counts as Other.",
        "g_none": "No goal", "g_min": "At least", "g_max": "At most", "pin": "Show on top",
        "pin_d": "The two big coloured tiles at the top of the report and tray panel show the categories marked \"Show on top\".",
        "cat_add": "Add category", "cat_new": "New category", "del_q": "Delete the category \"{n}\"?\n{k} item(s) in it will go back to Other.",
        "off": "Off", "min": " min",
        "lim_title": "Reminders", "lim_desc": "Reminders for a single item. Switching away for under 5 minutes doesn't reset the timer; after the limit you're reminded every 15 minutes.",
        "lim_cont": "In a row", "lim_daily": "Per day", "lim_add": "Add reminder",
        "lim_empty": "No reminders yet. Add one for a game or a website below.",
        "gen_title": "General", "gen_desc": "Language and advanced options.",
        "lang": "Language", "lang_d": "Used by the tray panel, this window and notifications. The report has its own switch.",
        "lang_auto": "System",
        "adv": "Advanced rules", "adv_d": "Renaming apps, grouping pages and not-away windows live in these files; edit them in Notepad:",
        "open_folder": "Open folder",
        "privacy": "Privacy", "privacy_d": "Everything stays on this computer (the data folder). Nothing is uploaded.",
    },
}

PAGES = (("cat", "tag"), ("goal", "flag"), ("lim", "bell"), ("gen", "settings"))


def recent_groups(days=30):
    """最近 30 天用过的每一项（分组）和总时长"""
    db = T.connect()
    groups, aliases, not_away = T.load_aliases(T.GROUP_FILE), T.load_aliases(), T.load_not_away()
    use = Counter()
    for d in T.list_days(db)[-days:]:
        for a, b, app, title, site in T.load_day(db, d, aliases, not_away):
            if app != "idle":
                use[T.group_of(app, title, site, groups)] += b - a
    return use


class NavItem(tk.Canvas):
    """侧边栏的一项：图标 + 文字，选中时有白底和左边的主色小竖条"""

    def __init__(self, parent, text, icon, command, width):
        super().__init__(parent, width=width, height=px(38), bg=C["sidebar"], highlightthickness=0, cursor="hand2")
        self.text, self.icon, self.command, self.w = text, icon, command, width
        self.selected, self.hover = False, False
        self.bind("<Enter>", lambda e: self._set(hover=True))
        self.bind("<Leave>", lambda e: self._set(hover=False))
        self.bind("<ButtonRelease-1>", lambda e: command())
        self._draw()

    def _set(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self._draw()

    def _draw(self):
        self.delete("all")
        h = px(38)
        if self.selected or self.hover:
            self._img = U.rounded(self.w, h, h // 2, C["tile"] if self.selected else C["hover"])
            self.create_image(0, 0, image=self._img, anchor="nw")
        if self.selected:
            self._bar = U.rounded(px(6), px(6), px(3), C["accent"])
            self.create_image(self.w - px(18), (h - px(6)) // 2, image=self._bar, anchor="nw")
        self.create_text(px(16), h // 2, text=U.ICONS[self.icon], font=U.icon_font(12),
                         fill=C["accent"] if self.selected else C["text2"], anchor="w")
        self.create_text(px(46), h // 2, text=self.text, font=U.f(10, "bold" if self.selected else "normal"),
                         fill=C["text"] if self.selected else C["text2"], anchor="w")


class Popup:
    """点一下弹出的小菜单（黑底圆角），选完或者点别处就关掉"""

    def __init__(self, anchor, rows, on_pick, width=None):
        top = self.top = tk.Toplevel(anchor, bg=C["tile"])
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        box = tk.Frame(top, bg=C["tile"], padx=px(6), pady=px(6))
        box.pack()
        for widget_fn, value in rows:
            item = tk.Frame(box, bg=C["tile"], cursor="hand2")
            item.pack(fill="x")
            widget_fn(item)
            def enter(e, it=item): self._paint(it, C["press"])
            def leave(e, it=item): self._paint(it, C["tile"])
            def click(e, v=value): self.close(); on_pick(v)
            for w in [item] + item.winfo_children():
                w.bind("<Enter>", enter); w.bind("<Leave>", leave); w.bind("<ButtonRelease-1>", click)
        top.update_idletasks()
        x, y = anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height() + px(4)
        if y + top.winfo_reqheight() > anchor.winfo_screenheight() - px(48):
            y = anchor.winfo_rooty() - top.winfo_reqheight() - px(4)
        top.geometry(f"+{x}+{y}")
        U.style_window(top)
        top.focus_force()
        top.bind("<FocusOut>", lambda e: self.close())
        top.bind("<Escape>", lambda e: self.close())

    @staticmethod
    def _paint(item, color):
        for w in [item] + item.winfo_children():
            if not isinstance(w, tk.Canvas):
                w.configure(bg=color)
            else:
                w.configure(bg=color)

    def close(self):
        try:
            self.top.destroy()
        except tk.TclError:
            pass


def dot(parent, color, size=10):
    c = tk.Canvas(parent, width=px(size), height=px(size), bg=parent.cget("bg"), highlightthickness=0, bd=0)
    c._img = U.rounded(px(size), px(size), px(size) // 2, color)
    c.create_image(0, 0, image=c._img, anchor="nw")
    return c


class CatPicker(tk.Canvas):
    """胶囊按钮：● 分类名 ▾，点一下弹出所有分类"""

    def __init__(self, parent, win, value, command):
        super().__init__(parent, height=px(30), width=px(130), bg=parent.cget("bg"), highlightthickness=0, bd=0, cursor="hand2")
        self.win, self.value, self.command, self.hover = win, value, command, False
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", self._open)
        self._draw()

    def _set_hover(self, v):
        self.hover = v
        self._draw()

    def _draw(self):
        self.delete("all")
        s, w, h = self.win.s, px(130), px(30)
        other = self.value == "other"
        color = S.cat_color(s, self.value)
        self._img = U.rounded(w, h, h // 2, (C["press"] if self.hover else C["tile"]) if other else color)
        self.create_image(0, 0, image=self._img, anchor="nw")
        fg = C["text2"] if other else C["on_accent"]
        name = S.cat_name(s, self.value, self.win.lang)
        self.create_text(px(14), h // 2, text=name if len(name) <= 10 else name[:9] + "…", anchor="w",
                         font=U.f(9, "bold"), fill=fg)
        self.create_text(w - px(14), h // 2, text=U.ICONS["down"], anchor="e", font=U.icon_font(7), fill=fg)

    def _open(self, _):
        s, lang = self.win.s, self.win.lang

        def row(cid):
            def make(item):
                dot(item, S.cat_color(s, cid)).pack(side="left", padx=(px(10), px(10)), pady=px(9))
                tk.Label(item, text=S.cat_name(s, cid, lang), bg=C["tile"], fg=C["text"], font=U.f(10),
                         anchor="w", width=14).pack(side="left", padx=(0, px(10)))
            return make, cid
        Popup(self, [row(c) for c in S.cat_ids(s) + ["other"]], self._pick)

    def _pick(self, v):
        if v != self.value:
            self.value = v
            self._draw()
            self.command(v)


class SettingsWindow:
    def __init__(self, root):
        self.root = root
        self.s = S.load()
        self.use = None           # 最近 30 天每一项的用时，后台线程读好之后填进来
        self.page = "cat"
        self.search, self.only_uncat = "", False
        self.save_job = None
        U.init(root, self.lang)
        root.geometry(f"{px(900)}x{px(640)}")
        root.minsize(px(760), px(520))
        self.build()
        threading.Thread(target=self._load_groups, daemon=True).start()

    # ---- 文字 ----
    @property
    def lang(self):
        return S.language(self.s)

    def t(self, key, **kw):
        v = TEXT[self.lang][key]
        return v.format(**kw) if kw else v

    # ---- 整体框架 ----
    def build(self):
        for w in self.root.winfo_children():
            w.destroy()
        U.init(self.root, self.lang)
        self.root.title(S.tr(self.lang, "win_title"))
        self.root._icon = U.app_icon()
        self.root.iconphoto(True, self.root._icon)
        U.style_window(self.root, rounded=False)

        side = tk.Frame(self.root, bg=C["sidebar"], width=px(230))
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        brand = tk.Frame(side, bg=C["sidebar"])
        brand.pack(fill="x", padx=px(18), pady=(px(22), px(26)))
        # "屏幕时间"双色标题，和报告、托盘面板一样
        names = tk.Frame(brand, bg=C["sidebar"])
        names.pack(side="left", padx=px(4))
        title = tk.Frame(names, bg=C["sidebar"])
        title.pack(anchor="w")
        U.label(title, S.tr(self.lang, "app_a"), 15, weight="bold", padx=0, bd=0).pack(side="left")
        U.label(title, S.tr(self.lang, "app_b"), 15, "accent", weight="bold", padx=0, bd=0).pack(side="left")
        U.label(names, self.t("subtitle"), 9, "text3").pack(anchor="w")

        self.nav = {}
        for key, icon in PAGES:
            item = NavItem(side, self.t(key + "_title"), icon, lambda k=key: self.show(k), px(194))
            item.pack(padx=px(18), pady=px(2))
            self.nav[key] = item

        self.status = U.label(side, "", 9, "text3")
        self.status.pack(side="bottom", anchor="w", padx=px(24), pady=px(18))

        # 右边：可以滚动的内容区
        right = tk.Frame(self.root, bg=C["bg"])
        right.pack(side="left", fill="both", expand=True)
        self.canvas = tk.Canvas(right, bg=C["bg"], highlightthickness=0)
        bar = ttk.Scrollbar(right, orient="vertical", command=self.canvas.yview)
        self.content = tk.Frame(self.canvas, bg=C["bg"])
        self.cwin = self.canvas.create_window(0, 0, window=self.content, anchor="nw")
        self.content.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.cwin, width=e.width))
        self.canvas.configure(yscrollcommand=bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        self.root.bind_all("<MouseWheel>", lambda e: self.canvas.yview_scroll(-e.delta // 120 * 3, "units"))
        self._style_ttk()
        self.show(self.page)

    def _style_ttk(self):
        st = ttk.Style()
        st.theme_use("clam")
        st.configure("Vertical.TScrollbar", background=C["line"], troughcolor=C["bg"], bordercolor=C["bg"],
                     arrowcolor=C["bg"], lightcolor=C["line"], darkcolor=C["line"], gripcount=0, arrowsize=px(6))
        st.map("Vertical.TScrollbar", background=[("active", C["press"])])
        st.configure("TCombobox", fieldbackground=C["surface"], background=C["surface"], foreground=C["text"],
                     bordercolor=C["line"], lightcolor=C["surface"], darkcolor=C["surface"], arrowcolor=C["text2"],
                     padding=(px(8), px(5)), selectbackground=C["surface"], selectforeground=C["text"])
        st.map("TCombobox", bordercolor=[("focus", C["accent"])])
        for k, v in (("background", C["surface"]), ("foreground", C["text"]),
                     ("selectBackground", C["accent_soft"]), ("selectForeground", C["text"])):
            self.root.option_add("*TCombobox*Listbox." + k, v)
        self.root.option_add("*TCombobox*Listbox.font", U.f(10))

    def show(self, page):
        self.page = page
        for k, item in self.nav.items():
            item._set(selected=k == page)
        for w in self.content.winfo_children():
            w.destroy()
        self.canvas.yview_moveto(0)
        body = tk.Frame(self.content, bg=C["bg"])
        body.pack(fill="both", expand=True, padx=px(36), pady=(px(30), px(36)))
        U.label(body, self.t(page + "_title"), 20, weight="bold").pack(anchor="w")
        desc = U.label(body, self.t(page + "_desc"), 10, "text2", wraplength=px(560), justify="left")
        desc.pack(anchor="w", pady=(px(6), px(22)))
        body.bind("<Configure>", lambda e: desc.configure(wraplength=max(e.width - px(8), px(200))), add="+")   # 跟着窗口宽度换行
        getattr(self, "page_" + page)(body)

    # ---- 保存：改完 0.4 秒后自动保存 ----
    def changed(self):
        self.status.configure(text=self.t("saving"))
        if self.save_job:
            self.root.after_cancel(self.save_job)
        self.save_job = self.root.after(400, self._save)

    def _save(self):
        S.save(self.s)
        self.status.configure(text="✓  " + self.t("saved"))

    # ---- 分类 ----
    def _load_groups(self):
        use = recent_groups()
        self.root.after(0, self._groups_ready, use)

    def _groups_ready(self, use):
        self.use = use
        if self.page == "cat":
            self.show("cat")

    def items(self):
        names = [g for g, _ in (self.use or Counter()).most_common()]
        for g in list(self.s["categories"]) + [r["item"] for r in self.s["limits"]]:
            if g and g not in names:
                names.append(g)
        return names

    def page_cat(self, body):
        if self.use is None:
            U.label(body, self.t("loading"), 10, "text3").pack(anchor="w")
            return
        # 三个统计小卡片
        stats = tk.Frame(body, bg=C["bg"])
        stats.pack(fill="x", pady=(0, px(4)))
        self.count_labels = {}
        keys = S.cat_ids(self.s) + ["other"]
        per = len(keys) if len(keys) <= 5 else 4   # 5 张以内排一行
        for i, k in enumerate(keys):
            solid = k != "other"
            bg = S.cat_color(self.s, k) if solid else C["surface"]
            card = U.Card(stats, pad=16, color=bg)
            card.grid(row=i // per, column=i % per, sticky="ew", padx=(0 if i % per == 0 else px(12), 0), pady=(0, px(12)))
            stats.grid_columnconfigure(i % per, weight=1, uniform="s")
            name = self.t("n_other") if k == "other" else S.cat_name(self.s, k, self.lang)
            tk.Label(card.body, text=name, bg=bg, fg=U.mix(bg, C["on_accent"], .7) if solid else C["text2"],
                     font=U.f(9, "bold")).pack(anchor="w")
            lab = tk.Label(card.body, text="", bg=bg, fg=C["on_accent"] if solid else C["text"], font=U.f(18, "bold"))
            lab.pack(anchor="w", pady=(px(2), 0))
            self.count_labels[k] = lab
        self._update_counts()

        # 搜索 + 只看未分类
        tools = tk.Frame(body, bg=C["bg"])
        tools.pack(fill="x", pady=(0, px(12)))
        sbox = U.Card(tools, pad=8, radius=8)
        sbox.pack(side="left", fill="x", expand=True)
        U.icon_label(sbox.body, "search", 10, "text3").pack(side="left", padx=(px(4), px(8)))
        var = tk.StringVar(value=self.search)
        entry = tk.Entry(sbox.body, textvariable=var, relief="flat", bd=0, bg=C["surface"], fg=C["text"],
                         insertbackground=C["text"], font=U.f(10))
        entry.pack(side="left", fill="x", expand=True)
        hint = U.label(sbox.body, self.t("search"), 10, "text3")
        if not self.search:
            hint.place(in_=entry, x=0, rely=0.5, anchor="w")
        hint.bind("<Button-1>", lambda e: entry.focus_set())

        def on_search(*_):
            self.search = var.get()
            if self.search:
                hint.place_forget()
            else:
                hint.place(in_=entry, x=0, rely=0.5, anchor="w")
            self._fill_rows()
        var.trace_add("write", on_search)
        tog = tk.Frame(tools, bg=C["bg"])
        tog.pack(side="right", padx=(px(16), 0))
        U.label(tog, self.t("only_uncat"), 9, "text2").pack(side="left", padx=(0, px(8)))
        U.Toggle(tog, self.only_uncat, lambda v: (setattr(self, "only_uncat", v), self._fill_rows())).pack(side="left")

        self.rows_card = U.Card(body, pad=6)
        self.rows_card.pack(fill="x")
        self._fill_rows()

    def _update_counts(self):
        n = Counter(S.category(self.s, g) for g in self.items())
        for k, lab in getattr(self, "count_labels", {}).items():
            if not lab.winfo_exists():
                continue
            lab.configure(text=self.t("items", n=n[k]))

    def _fill_rows(self):
        box = self.rows_card.body
        for w in box.winfo_children():
            w.destroy()
        q = self.search.strip().lower()
        names = [g for g in self.items() if q in g.lower()
                 and not (self.only_uncat and S.category(self.s, g) != "other")]
        if not names:
            U.label(box, self.t("none_found"), 10, "text3").pack(anchor="w", padx=px(12), pady=px(12))
        for i, g in enumerate(names[:MAX_ROWS]):
            if i:
                tk.Frame(box, bg=C["line"], height=1).pack(fill="x", padx=px(12))
            row = tk.Frame(box, bg=C["surface"])
            row.pack(fill="x", padx=px(12), pady=px(8))
            CatPicker(row, self, S.category(self.s, g), lambda v, g=g: self._set_cat(g, v)).pack(side="right")
            left = tk.Frame(row, bg=C["surface"])
            left.pack(side="left", fill="x", expand=True)
            U.label(left, g if len(g) <= 40 else g[:39] + "…", 10).pack(anchor="w")
            U.label(left, U.fmt_minutes(self.use.get(g, 0), self.lang), 9, "text3").pack(anchor="w")
        if len(names) > MAX_ROWS:
            U.label(box, self.t("more", n=len(names) - MAX_ROWS), 9, "text3").pack(anchor="w", padx=px(12), pady=px(10))

    def _set_cat(self, g, v):
        if v == "other":
            self.s["categories"].pop(g, None)
        else:
            self.s["categories"][g] = v
        self._update_counts()
        self.changed()

    # ---- 分类和目标 ----
    def page_goal(self, body):
        for c in self.s["cats"]:
            self._cat_card(body, c)
        U.Button(body, self.t("cat_add"), icon="add", kind="primary", command=self._add_cat,
                 height=36).pack(anchor="w", pady=(px(6), px(14)))
        U.label(body, self.t("pin_d"), 9, "text3", wraplength=px(560), justify="left").pack(anchor="w")

    def _cat_card(self, body, c):
        card = U.Card(body, pad=16)
        card.pack(fill="x", pady=(0, px(12)))
        top = tk.Frame(card.body, bg=C["surface"])
        top.pack(fill="x")
        # 色块：点一下换颜色
        sw = tk.Canvas(top, width=px(30), height=px(30), bg=C["surface"], highlightthickness=0, cursor="hand2")
        sw._img = U.rounded(px(30), px(30), px(15), c["color"])
        sw.create_image(0, 0, image=sw._img, anchor="nw")
        sw.pack(side="left")
        sw.bind("<ButtonRelease-1>", lambda e: self._pick_color(sw, c))
        # 名字
        default = S.CAT_NAMES[self.lang].get(c["id"], "")
        var = tk.StringVar(value=c.get("name") or default or self.t("cat_new"))
        tk.Entry(top, textvariable=var, relief="flat", bd=0, bg=C["tile"], fg=C["text"], insertbackground=C["text"],
                 font=U.f(11, "bold"), width=16, highlightthickness=px(6), highlightbackground=C["tile"],
                 highlightcolor=C["press"]).pack(side="left", padx=(px(12), 0))

        def on_name(*_):
            v = var.get().strip()
            c["name"] = "" if v == default else v
            self.changed()
        var.trace_add("write", on_name)
        U.Button(top, icon="delete", kind="ghost", fg=C["text2"], width=px(34), height=32,
                 command=lambda: self._del_cat(c)).pack(side="right")
        pin = tk.Frame(top, bg=C["surface"])
        pin.pack(side="right", padx=(0, px(12)))
        U.label(pin, self.t("pin"), 9, "text2").pack(side="left", padx=(0, px(8)))
        U.Toggle(pin, c["id"] in self.s["pinned"], lambda v: self._set_pin(c, v)).pack(side="left")
        # 目标：不设 / 每天至少 / 每天最多 + 分钟
        goal = tk.Frame(card.body, bg=C["surface"])
        goal.pack(fill="x", pady=(px(14), 0))
        step = U.Stepper(goal, c.get("minutes") or 0, lambda v: self._set_cat_field(c, "minutes", v), step=10,
                         off_text=self.t("off"), unit=self.t("min"))

        def on_goal(v):
            self._set_cat_field(c, "goal", v)
            step.pack(side="left", padx=(px(16), 0)) if v != "none" else step.pack_forget()
        U.Segmented(goal, [("none", self.t("g_none")), ("min", self.t("g_min")), ("max", self.t("g_max"))],
                    c.get("goal", "none"), on_goal, seg_w=84 if self.lang == "zh" else 78, height=32,
                    colors={"none": C["text2"], "min": c["color"], "max": c["color"]}).pack(side="left")
        if c.get("goal", "none") != "none":
            step.pack(side="left", padx=(px(16), 0))

    def _pick_color(self, anchor, c):
        def make(item):
            for col in S.PALETTE:
                d = dot(item, col, 22)
                d.pack(side="left", padx=px(4), pady=px(4))
                d.bind("<ButtonRelease-1>", lambda e, col=col: (pop.close(), self._set_cat_field(c, "color", col), self.show("goal")))
        pop = Popup(anchor, [(make, None)], lambda v: None)

    def _set_cat_field(self, c, key, v):
        c[key] = v
        self.changed()

    def _set_pin(self, c, v):
        pins = [p for p in self.s["pinned"] if p != c["id"]]
        if v:
            pins = (pins + [c["id"]])[-2:]   # 最多两个：再打开一个，最早的那个自动关掉
        self.s["pinned"] = pins
        self.changed()
        self.root.after(150, self.show, "goal")

    def _add_cat(self):
        c = S.new_cat(self.s)
        c["name"] = self.t("cat_new")
        self.s["cats"].append(c)
        self.changed()
        self.show("goal")
        self.root.after(50, lambda: self.canvas.yview_moveto(1))

    def _del_cat(self, c):
        from tkinter import messagebox
        n = sum(1 for v in self.s["categories"].values() if v == c["id"])
        if not messagebox.askyesno(S.tr(self.lang, "win_title"),
                                   self.t("del_q", n=S.cat_name(self.s, c["id"], self.lang), k=n), parent=self.root):
            return
        self.s["cats"].remove(c)
        self.s["categories"] = {g: v for g, v in self.s["categories"].items() if v != c["id"]}
        self.s["pinned"] = [p for p in self.s["pinned"] if p != c["id"]]
        self.changed()
        self.show("goal")

    # ---- 提醒 ----
    def page_lim(self, body):
        self.lim_box = tk.Frame(body, bg=C["bg"])
        self.lim_box.pack(fill="x")
        self._fill_limits()
        U.Button(body, self.t("lim_add"), icon="add", kind="primary", command=self._add_limit,
                 height=36).pack(anchor="w", pady=(px(6), 0))

    def _fill_limits(self):
        for w in self.lim_box.winfo_children():
            w.destroy()
        if not self.s["limits"]:
            card = U.Card(self.lim_box, pad=22)
            card.pack(fill="x", pady=(0, px(12)))
            U.icon_label(card.body, "bell", 18, "text3").pack(side="left", padx=(0, px(14)))
            U.label(card.body, self.t("lim_empty"), 10, "text2").pack(side="left")
        unit = self.t("min")
        for r in self.s["limits"]:
            card = U.Card(self.lim_box, pad=16)
            card.pack(fill="x", pady=(0, px(12)))
            top = tk.Frame(card.body, bg=C["surface"])
            top.pack(fill="x")
            var = tk.StringVar(value=r["item"])
            ttk.Combobox(top, textvariable=var, values=self.items(), font=U.f(10), width=30).pack(side="left")

            def on_item(*_, r=r, var=var):
                r["item"] = var.get().strip()
                self.changed()
            var.trace_add("write", on_item)
            U.Button(top, icon="delete", kind="ghost", fg=C["text2"], width=px(34), height=32,
                     command=lambda r=r: self._remove_limit(r)).pack(side="right")
            nums = tk.Frame(card.body, bg=C["surface"])
            nums.pack(fill="x", pady=(px(14), 0))
            for key, step in (("continuous", 5), ("daily", 10)):
                cell = tk.Frame(nums, bg=C["surface"])
                cell.pack(side="left", padx=(0, px(36)))
                U.label(cell, self.t("lim_cont" if key == "continuous" else "lim_daily"), 9, "text2").pack(
                    anchor="w", pady=(0, px(6)))
                U.Stepper(cell, r.get(key) or 0, lambda v, r=r, key=key: self._set_limit(r, key, v), step=step,
                          off_text=self.t("off"), unit=unit).pack(anchor="w")

    def _add_limit(self):
        self.s["limits"].append({"item": "", "continuous": 30, "daily": 0})
        self._fill_limits()
        self.changed()

    def _remove_limit(self, r):
        self.s["limits"].remove(r)
        self._fill_limits()
        self.changed()

    def _set_limit(self, r, key, v):
        r[key] = v
        self.changed()

    # ---- 通用 ----
    def page_gen(self, body):
        card = U.Card(body, pad=18)
        card.pack(fill="x", pady=(0, px(12)))
        U.Segmented(card.body, [("auto", self.t("lang_auto")), ("zh", "中文"), ("en", "English")],
                    self.s.get("language", "auto"), self._set_lang, seg_w=80).pack(side="right", padx=(px(16), 0))
        text = tk.Frame(card.body, bg=C["surface"])
        text.pack(side="left", fill="x", expand=True)
        U.label(text, self.t("lang"), 11, weight="bold").pack(anchor="w")
        U.label(text, self.t("lang_d"), 9, "text2", wraplength=px(300), justify="left").pack(anchor="w")

        card = U.Card(body, pad=18)
        card.pack(fill="x", pady=(0, px(12)))
        U.label(card.body, self.t("adv"), 11, weight="bold").pack(anchor="w")
        U.label(card.body, self.t("adv_d"), 9, "text2", wraplength=px(560), justify="left").pack(anchor="w")
        files = tk.Frame(card.body, bg=C["surface"])
        files.pack(fill="x", pady=(px(12), 0))
        for name in ("groups.txt", "aliases.txt", "not_away.txt"):
            tk.Label(files, text=name, bg=C["tile"], fg=C["text2"], font=("Cascadia Mono", 9),
                     padx=px(8), pady=px(3)).pack(side="left", padx=(0, px(6)))
        U.Button(files, self.t("open_folder"), icon="folder", kind="soft", height=32, size=9,
                 command=lambda: os.startfile(S.HERE)).pack(side="right")

        card = U.Card(body, pad=18)
        card.pack(fill="x")
        U.icon_label(card.body, "info", 16, "accent").pack(side="left", anchor="n", padx=(0, px(14)))
        text = tk.Frame(card.body, bg=C["surface"])
        text.pack(side="left", fill="x", expand=True)
        U.label(text, self.t("privacy"), 11, weight="bold").pack(anchor="w")
        U.label(text, self.t("privacy_d"), 9, "text2", wraplength=px(520), justify="left").pack(anchor="w")

    def _set_lang(self, v):
        self.s["language"] = v
        S.save(self.s)
        self.page = "gen"
        self.build()   # 换语言：整个界面马上用新语言重画


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)   # 高分屏上字不发虚
    except (AttributeError, OSError):
        pass
    root = tk.Tk()
    SettingsWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
