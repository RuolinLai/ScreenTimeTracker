"""
设置窗口（tkinter，Python 自带）：分类、每天的目标、用太久提醒、语言。
保存后写进 settings.json，正在运行的记录程序会自动读到新设置。

    python tracker.py settings
"""

import os
import tkinter as tk
from collections import Counter
from tkinter import ttk

import settings as S
import tracker as T

CAT_KEYS = ("study", "fun", "other")


def recent_groups(days=30):
    """最近 30 天用过的每一项（分组）和总时长，用时多的在前"""
    db = T.connect()
    groups, aliases, not_away = T.load_aliases(T.GROUP_FILE), T.load_aliases(), T.load_not_away()
    use = Counter()
    for d in T.list_days(db)[-days:]:
        for a, b, app, title, site in T.load_day(db, d, aliases, not_away):
            if app != "idle":
                use[T.group_of(app, title, site, groups)] += b - a
    return use


class ScrollFrame(ttk.Frame):
    """可以用鼠标滚轮上下滚的区域（分类那一页的项目很多）"""

    def __init__(self, parent):
        super().__init__(parent)
        canvas = tk.Canvas(self, highlightthickness=0, height=360)
        bar = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        self.inner = ttk.Frame(canvas)
        self.inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.inner, anchor="nw")
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(-e.delta // 120, "units"))


class SettingsWindow:
    def __init__(self, root):
        self.root = root
        self.s = S.load()
        self.lang = S.language(self.s)
        self.t = lambda key, **kw: S.tr(self.lang, key, **kw)
        root.title(self.t("win_title"))
        root.geometry("720x600")
        root.minsize(560, 480)

        self.use = recent_groups()
        # 最近用过的 + 以前分过类 / 设过提醒但最近没用的
        self.items = [g for g, _ in self.use.most_common()]
        for g in list(self.s["categories"]) + [r["item"] for r in self.s["limits"]]:
            if g not in self.items:
                self.items.append(g)

        nb = ttk.Notebook(root)
        nb.pack(fill="both", expand=True, padx=10, pady=(10, 0))
        for key, build in (("tab_cat", self.build_categories), ("tab_goal", self.build_goals),
                           ("tab_limit", self.build_limits), ("tab_general", self.build_general)):
            page = ttk.Frame(nb, padding=12)
            nb.add(page, text=self.t(key))
            build(page)

        bottom = ttk.Frame(root, padding=10)
        bottom.pack(fill="x")
        self.status = ttk.Label(bottom, foreground="#2a7d2a")
        self.status.pack(side="left")
        ttk.Button(bottom, text=self.t("cancel"), command=root.destroy).pack(side="right")
        ttk.Button(bottom, text=self.t("save"), command=self.save).pack(side="right", padx=6)

    # ---- 分类 ----
    def build_categories(self, page):
        ttk.Label(page, text=self.t("cat_hint"), wraplength=580, justify="left").pack(anchor="w", pady=(0, 8))
        box = ScrollFrame(page)
        box.pack(fill="both", expand=True)
        labels = [self.t("cat_" + k) for k in CAT_KEYS]
        self.cat_vars = {}
        for i, g in enumerate(self.items):
            ttk.Label(box.inner, text=g, width=34).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Label(box.inner, text=self.t("minutes", m=int(self.use.get(g, 0) // 60)),
                      foreground="#777").grid(row=i, column=1, sticky="w", padx=8)
            v = tk.StringVar(value=labels[CAT_KEYS.index(S.category(self.s, g))])
            ttk.Combobox(box.inner, textvariable=v, values=labels, state="readonly", width=8).grid(row=i, column=2)
            self.cat_vars[g] = v

    # ---- 目标 ----
    def build_goals(self, page):
        ttk.Label(page, text=self.t("goal_hint"), wraplength=580, justify="left").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))
        self.goal_vars = {}
        for r, (key, label) in enumerate((("study_min", "goal_study"), ("fun_max", "goal_fun")), start=1):
            ttk.Label(page, text=self.t(label)).grid(row=r, column=0, sticky="w", pady=6)
            v = tk.StringVar(value=str(int(self.s["goals"].get(key) or 0)))
            ttk.Spinbox(page, from_=0, to=1440, increment=10, textvariable=v, width=8).grid(row=r, column=1, sticky="w", padx=10)
            self.goal_vars[key] = v
        ttk.Label(page, text=self.t("goal_note"), wraplength=580, justify="left",
                  foreground="#777").grid(row=3, column=0, columnspan=2, sticky="w", pady=(16, 0))

    # ---- 提醒 ----
    def build_limits(self, page):
        ttk.Label(page, text=self.t("limit_hint"), wraplength=580, justify="left").pack(anchor="w", pady=(0, 8))
        self.limit_box = ttk.Frame(page)
        self.limit_box.pack(fill="x")
        for c, key in enumerate(("limit_item", "limit_cont", "limit_daily")):
            ttk.Label(self.limit_box, text=self.t(key), foreground="#555").grid(row=0, column=c, sticky="w", padx=4)
        self.limit_rows = []
        for r in self.s["limits"]:
            self.add_limit(r)
        ttk.Button(page, text=self.t("add"), command=self.add_limit).pack(anchor="w", pady=10)

    def add_limit(self, r=None):
        r = r or {"item": "", "continuous": 0, "daily": 0}
        row = len(self.limit_rows) + 1
        item = tk.StringVar(value=r["item"])
        cont = tk.StringVar(value=str(int(r.get("continuous") or 0)))
        daily = tk.StringVar(value=str(int(r.get("daily") or 0)))
        widgets = [
            ttk.Combobox(self.limit_box, textvariable=item, values=self.items, width=26),
            ttk.Spinbox(self.limit_box, from_=0, to=1440, increment=5, textvariable=cont, width=8),
            ttk.Spinbox(self.limit_box, from_=0, to=1440, increment=10, textvariable=daily, width=8),
        ]
        entry = {"vars": (item, cont, daily), "widgets": widgets}
        widgets.append(ttk.Button(self.limit_box, text=self.t("delete"), width=6,
                                  command=lambda: self.remove_limit(entry)))
        for c, w in enumerate(widgets):
            w.grid(row=row, column=c, padx=4, pady=3, sticky="w")
        self.limit_rows.append(entry)

    def remove_limit(self, entry):
        for w in entry["widgets"]:
            w.destroy()
        self.limit_rows.remove(entry)

    # ---- 通用 ----
    def build_general(self, page):
        ttk.Label(page, text=self.t("lang")).grid(row=0, column=0, sticky="w")
        self.lang_opts = {"auto": self.t("lang_auto"), "zh": "中文", "en": "English"}
        self.lang_var = tk.StringVar(value=self.lang_opts.get(self.s.get("language"), self.lang_opts["auto"]))
        ttk.Combobox(page, textvariable=self.lang_var, values=list(self.lang_opts.values()),
                     state="readonly", width=16).grid(row=0, column=1, sticky="w", padx=10)
        ttk.Label(page, text=self.t("lang_note"), wraplength=580, justify="left",
                  foreground="#777").grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 24))
        ttk.Label(page, text=self.t("adv"), wraplength=580, justify="left").grid(row=2, column=0, columnspan=2, sticky="w")
        ttk.Label(page, text="groups.txt   aliases.txt   not_away.txt", foreground="#555").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=6)
        ttk.Button(page, text=self.t("open_folder"), command=lambda: os.startfile(S.HERE)).grid(row=4, column=0, sticky="w")

    # ---- 保存 ----
    def save(self):
        labels = [self.t("cat_" + k) for k in CAT_KEYS]
        cats = {g: CAT_KEYS[labels.index(v.get())] for g, v in self.cat_vars.items()}
        num = lambda v: max(0, float(v.get() or 0)) if v.get().replace(".", "", 1).isdigit() else 0
        limits = []
        for e in self.limit_rows:
            item, cont, daily = e["vars"]
            if item.get().strip() and (num(cont) or num(daily)):
                limits.append({"item": item.get().strip(), "continuous": num(cont), "daily": num(daily)})
        self.s.update({
            "language": next(k for k, v in self.lang_opts.items() if v == self.lang_var.get()),
            "categories": {g: c for g, c in cats.items() if c != "other"},
            "goals": {k: num(v) for k, v in self.goal_vars.items()},
            "limits": limits,
        })
        S.save(self.s)
        self.status.config(text=self.t("saved"))


def main():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)   # 高分屏上字不发虚
    except (AttributeError, OSError):
        pass
    root = tk.Tk()
    try:
        ttk.Style().theme_use("vista")
    except tk.TclError:
        pass
    SettingsWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
