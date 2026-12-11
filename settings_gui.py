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
        "cat_title": "分类", "cat_desc": "给最近30天用过的每一项选个分类。报告会按分类统计时间，还会单独计算学习时的专注度。",
        "search": "搜索网站或程序", "only_uncat": "只看未分类", "loading": "正在读取最近30天的记录…",
        "n_study": "学习", "n_fun": "娱乐", "n_other": "未分类", "items": "{n} 项",
        "more": "还有 {n} 项没显示，用上面的搜索框找。", "none_found": "没有找到符合的项目。",
        "goal_title": "目标", "goal_desc": "给每天定个目标。报告和托盘面板里会显示进度。",
        "goal_study": "每天学习至少", "goal_study_d": "达到时会弹通知祝贺你。",
        "goal_fun": "每天娱乐最多", "goal_fun_d": "超过之后还在玩，每15分钟提醒一次。",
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
        "cat": {"study": "学习", "fun": "娱乐", "other": "其他"},
    },
    "en": {
        "subtitle": "Settings", "saved": "Saved automatically", "saving": "Saving…",
        "cat_title": "Categories", "cat_desc": "Pick a category for everything you used in the last 30 days. The report totals time by category and measures focus while studying.",
        "search": "Search sites or apps", "only_uncat": "Uncategorized only", "loading": "Reading the last 30 days of records…",
        "n_study": "Study", "n_fun": "Fun", "n_other": "Uncategorized", "items": "{n} items",
        "more": "{n} more not shown; use the search box above.", "none_found": "Nothing matches.",
        "goal_title": "Goals", "goal_desc": "Set daily goals. The report and the tray panel show your progress.",
        "goal_study": "Study at least", "goal_study_d": "You'll get a notification when you reach it.",
        "goal_fun": "Fun at most", "goal_fun_d": "Once over, a reminder every 15 minutes while you keep going.",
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
        "cat": {"study": "Study", "fun": "Fun", "other": "Other"},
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
            self._img = U.rounded(self.w, h, px(8), C["surface"] if self.selected else C["hover"])
            self.create_image(0, 0, image=self._img, anchor="nw")
        if self.selected:
            self._bar = U.rounded(px(3), px(16), px(2), C["accent"])
            self.create_image(px(2), (h - px(16)) // 2, image=self._bar, anchor="nw")
        self.create_text(px(16), h // 2, text=U.ICONS[self.icon], font=U.icon_font(12),
                         fill=C["accent"] if self.selected else C["text2"], anchor="w")
        self.create_text(px(46), h // 2, text=self.text, font=U.f(10, "bold" if self.selected else "normal"),
                         fill=C["text"] if self.selected else C["text2"], anchor="w")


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
        logo = tk.Canvas(brand, width=px(36), height=px(36), bg=C["sidebar"], highlightthickness=0)
        logo._img = U.rounded(px(36), px(36), px(10), C["accent"])
        logo.create_image(0, 0, image=logo._img, anchor="nw")
        logo.create_text(px(18), px(18), text=U.ICONS["clock"], font=U.icon_font(14), fill=C["on_accent"])
        logo.pack(side="left")
        names = tk.Frame(brand, bg=C["sidebar"])
        names.pack(side="left", padx=px(10))
        U.label(names, S.tr(self.lang, "app"), 11, weight="bold").pack(anchor="w")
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
        U.label(body, self.t(page + "_desc"), 10, "text2", wraplength=px(560), justify="left").pack(
            anchor="w", pady=(px(6), px(22)))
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
        stats.pack(fill="x", pady=(0, px(16)))
        self.count_labels = {}
        for i, k in enumerate(U.CAT_KEYS):
            card = U.Card(stats, pad=14)
            card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else px(12), 0))
            stats.grid_columnconfigure(i, weight=1, uniform="s")
            head = tk.Frame(card.body, bg=C["surface"])
            head.pack(anchor="w")
            dot = tk.Canvas(head, width=px(10), height=px(10), bg=C["surface"], highlightthickness=0)
            dot._img = U.rounded(px(10), px(10), px(3), C[k])
            dot.create_image(0, 0, image=dot._img, anchor="nw")
            dot.pack(side="left", padx=(0, px(8)))
            U.label(head, self.t("n_" + k), 9, "text2").pack(side="left")
            lab = U.label(card.body, "", 16, weight="bold")
            lab.pack(anchor="w", pady=(px(4), 0))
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
        for k, lab in self.count_labels.items():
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
        cats = TEXT[self.lang]["cat"]
        options = [(k, cats[k]) for k in U.CAT_KEYS]
        colors = {"study": C["study"], "fun": C["fun"], "other": C["text3"]}
        for i, g in enumerate(names[:MAX_ROWS]):
            if i:
                tk.Frame(box, bg=C["line"], height=1).pack(fill="x", padx=px(12))
            row = tk.Frame(box, bg=C["surface"])
            row.pack(fill="x", padx=px(12), pady=px(8))
            U.Segmented(row, options, S.category(self.s, g), lambda v, g=g: self._set_cat(g, v),
                        colors=colors, seg_w=58 if self.lang == "zh" else 64).pack(side="right")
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

    # ---- 目标 ----
    def page_goal(self, body):
        unit = self.t("min")
        for key, icon, color in (("study_min", "book", "study"), ("fun_max", "game", "fun")):
            card = U.Card(body, pad=18)
            card.pack(fill="x", pady=(0, px(12)))
            row = card.body
            tile = tk.Canvas(row, width=px(40), height=px(40), bg=C["surface"], highlightthickness=0)
            tile._img = U.rounded(px(40), px(40), px(10), C[color])
            tile.create_image(0, 0, image=tile._img, anchor="nw")
            tile.create_text(px(20), px(20), text=U.ICONS[icon], font=U.icon_font(15), fill="#ffffff")
            tile.pack(side="left")
            U.Stepper(row, self.s["goals"].get(key) or 0, lambda v, k=key: self._set_goal(k, v), step=10,
                      off_text=self.t("off"), unit=unit).pack(side="right")
            text = tk.Frame(row, bg=C["surface"])
            text.pack(side="left", padx=px(14), fill="x", expand=True)
            name = "goal_study" if key == "study_min" else "goal_fun"
            U.label(text, self.t(name), 11, weight="bold").pack(anchor="w")
            U.label(text, self.t(name + "_d"), 9, "text2").pack(anchor="w")

    def _set_goal(self, key, v):
        self.s["goals"][key] = v
        self.changed()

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
            tk.Label(files, text=name, bg=C["hover"], fg=C["text2"], font=("Cascadia Mono", 9),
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
