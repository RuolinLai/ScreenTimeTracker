"""
设置：保存在本文件夹的 settings.json（不进 git），由设置窗口（settings_gui.py）修改。

    {
      "language": "auto",                       # auto / zh / en，托盘、设置窗口、通知用的语言
      "cats": [                                  # 分类：可以增删、改名、换颜色
        {"id": "study", "name": "", "color": "#5fe0c8", "goal": "min", "minutes": 120},   # name 空 = 用默认名字
        {"id": "fun", "name": "", "color": "#ff6b8b", "goal": "max", "minutes": 60},      # goal: none / min / max
      ],
      "pinned": ["study", "fun"],                # 报告和托盘面板上面那两个彩色大块显示哪两个分类
      "categories": {"Google Docs": "study"},   # 分组名 -> 分类 id；没写的算 other（其他）
      "limits": [{"item": "第五人格", "continuous": 40, "daily": 60}]   # 某一项连着 / 每天最多几分钟，0 表示不设
    }

分组名就是报告里"时间都花在哪了"显示的名字（groups.txt 里可以改名）。
"""

import ctypes
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS_FILE = os.path.join(HERE, "settings.json")
OLD_REMIND_FILE = os.path.join(HERE, "reminders.txt")   # 旧版的提醒设置，第一次运行时搬进 settings.json
# 分类可选的颜色（在黑底上，相邻两种色弱也分得清）
PALETTE = ["#5fe0c8", "#6aa8ff", "#ff6b8b", "#f2c46d", "#b4a6ff", "#ff9f5a", "#e58cf0", "#9be07a"]
OTHER_COLOR = "#62626b"
CAT_NAMES = {
    "zh": {"study": "学习", "work": "工作", "fun": "娱乐", "social": "社交", "other": "其他"},
    "en": {"study": "Study", "work": "Work", "fun": "Fun", "social": "Social", "other": "Other"},
}


def default_cats():
    return [{"id": "study", "name": "", "color": PALETTE[0], "goal": "min", "minutes": 0},
            {"id": "work", "name": "", "color": PALETTE[1], "goal": "none", "minutes": 0},
            {"id": "fun", "name": "", "color": PALETTE[2], "goal": "max", "minutes": 0},
            {"id": "social", "name": "", "color": PALETTE[3], "goal": "none", "minutes": 0}]


def default():
    return {"language": "auto", "cats": default_cats(), "pinned": ["study", "fun"], "categories": {}, "limits": []}


def _migrate():
    """把旧的 reminders.txt（`分组名 => 分钟`、`language => xx`）搬进新设置，旧文件改名留底"""
    s = default()
    if not os.path.exists(OLD_REMIND_FILE):
        return s
    with open(OLD_REMIND_FILE, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=>" not in line:
                continue
            key, val = (x.strip() for x in line.split("=>", 1))
            if key.lower() == "language":
                s["language"] = val.lower() if val.lower() in ("zh", "en") else "auto"
            else:
                try:
                    s["limits"].append({"item": key, "continuous": float(val), "daily": 0})
                except ValueError:
                    pass
    os.replace(OLD_REMIND_FILE, OLD_REMIND_FILE[:-4] + ".old.txt")
    return s


def load():
    if not os.path.exists(SETTINGS_FILE):
        s = _migrate()
        save(s)
        return s
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return default()   # 文件坏了就先用默认值，不让记录程序停下来
    s = default()
    s.update({k: v for k, v in data.items() if k in s})
    if "cats" not in data:   # 旧版只有学习 / 娱乐两个固定分类，目标写在 goals 里
        old = data.get("goals") or {}
        for c in s["cats"]:
            c["minutes"] = int({"study": old.get("study_min"), "fun": old.get("fun_max")}.get(c["id"]) or 0)
    ids = {c["id"] for c in s["cats"]}
    s["pinned"] = [p for p in s["pinned"] if p in ids][:2]
    return s


def save(s):
    tmp = SETTINGS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)
    os.replace(tmp, SETTINGS_FILE)   # 先写临时文件再替换，记录程序不会读到写了一半的文件


class Watcher:
    """记录程序用：settings.json 改过了就重新读，不用重启"""

    def __init__(self):
        self.mtime, self.value = None, default()

    def get(self):
        try:
            m = os.path.getmtime(SETTINGS_FILE)
        except OSError:
            m = None
        if m is None or m != self.mtime:
            self.value, self.mtime = load(), m
            if m is None:   # load() 刚创建了文件
                self.mtime = os.path.getmtime(SETTINGS_FILE)
        return self.value


def language(s):
    lang = s.get("language", "auto")
    if lang in ("zh", "en"):
        return lang
    return "zh" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x04 else "en"   # 0x04 = 中文


def cat_ids(s):
    return [c["id"] for c in s["cats"]]


def category(s, group):
    """这一项（分组）属于哪个分类；没归类、或者分类被删了，都算 other"""
    c = s["categories"].get(group, "other")
    return c if c in cat_ids(s) else "other"


def cat_def(s, cid):
    return next((c for c in s["cats"] if c["id"] == cid), None)


def cat_name(s, cid, lang):
    c = cat_def(s, cid)
    if c and c.get("name"):
        return c["name"]
    return CAT_NAMES[lang].get(cid, cid)


def cat_color(s, cid):
    c = cat_def(s, cid)
    return c["color"] if c else OTHER_COLOR


def pinned(s, totals=None):
    """上面两个彩色大块显示的分类：设置里选的；不够两个就用今天用得最多的补上"""
    ids = [p for p in s.get("pinned", []) if cat_def(s, p)][:2]
    rest = sorted((c for c in cat_ids(s) if c not in ids), key=lambda c: -(totals or {}).get(c, 0))
    return (ids + rest)[:2]


def new_cat(s):
    n = 1
    while cat_def(s, f"c{n}"):
        n += 1
    used = {c["color"] for c in s["cats"]}
    color = next((p for p in PALETTE if p not in used), PALETTE[len(s["cats"]) % len(PALETTE)])
    return {"id": f"c{n}", "name": "", "color": color, "goal": "none", "minutes": 0}


# ---------------- 托盘、通知、设置窗口用到的文字 ----------------

TEXT = {
    "zh": {
        "today": "今天：在用 {total}（{cats}）",
        "paused_tip": "已暂停记录",
        "app": "屏幕时间", "today_label": "今天在用", "recording": "记录中", "paused": "已暂停",
        "top_today": "今天用得最多", "nothing_today": "今天还没有记录", "study": "学习", "fun": "娱乐", "other": "其他",
        "goal_of": "{used} / {goal}", "date": "{m}月{d}日 {w}", "weekdays": "周一 周二 周三 周四 周五 周六 周日",
        "btn_settings": "设置", "btn_pause": "暂停", "btn_resume": "继续", "btn_quit": "退出",
        "app_a": "屏幕", "app_b": "时间", "active_today": "今天实际在用", "focus": "专注度", "longest": "最长 {t}",
        "top3": "用得最多", "goal_short": "目标 {t}", "limit_short": "上限 {t}", "left": "还差 {t}",
        "reached": "目标达成 ✓", "over": "超了 {t}", "remain": "还剩 {t}", "no_goal": "没设目标", "share": "占今天 {p}%",
        "unit_min": "分钟",
        "open_report": "打开报告", "settings": "设置…", "pause": "暂停记录", "resume": "继续记录", "quit": "退出",
        "cont_title": "{g} 已经连着用了 {m} 分钟", "cont_text": "站起来活动一下，或者换件事做吧。",
        "daily_title": "{g} 今天已经用了 {m} 分钟", "daily_text": "超过你给自己定的每天 {limit} 分钟了。",
        "cat_over_title": "今天{c}已经 {m} 分钟了", "cat_over_text": "超过你给自己定的每天 {limit} 分钟了。",
        "cat_done_title": "今天的{c}目标完成了！", "cat_done_text": "{c}已经 {m} 分钟，目标是 {limit} 分钟。",
        # 设置窗口
        "win_title": "设置 - 电脑使用记录",
        "tab_cat": "分类", "tab_goal": "目标", "tab_limit": "提醒", "tab_general": "通用",
        "cat_hint": "给最近 30 天用过的每一项选一个分类。报告会按分类统计，并计算学习时的专注度。",
        "cat_study": "学习", "cat_fun": "娱乐", "cat_other": "其他",
        "goal_hint": "每天的目标，报告里会显示完成了没有。填 0 表示不设。",
        "goal_study": "学习每天至少（分钟）", "goal_fun": "娱乐每天最多（分钟）",
        "goal_note": "学习目标完成时会弹通知；娱乐超过上限、并且还在玩时，每 15 分钟提醒一次。",
        "limit_hint": "单独给某一项设提醒。填 0 表示不设。\n连着用：中间切走不到 5 分钟不算断开；超过之后还在用，每 15 分钟再提醒一次。",
        "limit_item": "项目", "limit_cont": "连着最多（分钟）", "limit_daily": "每天最多（分钟）",
        "add": "＋ 添加一条", "delete": "删除",
        "lang": "语言（托盘、设置窗口、提醒通知）", "lang_auto": "跟随 Windows", "lang_note": "语言改完重新打开设置窗口生效。报告里的语言在报告右上角切换。",
        "adv": "高级规则（改名、合并、不算离开）在这几个文件里，用记事本改：",
        "open_folder": "打开所在文件夹",
        "save": "保存", "cancel": "关闭", "saved": "已保存，马上生效。", "loading": "正在读取最近 30 天的记录…",
        "minutes": "{m} 分钟（最近 30 天）",
    },
    "en": {
        "today": "Today: {total} active ({cats})",
        "paused_tip": "Recording paused",
        "app": "Screen Time", "today_label": "Active today", "recording": "Recording", "paused": "Paused",
        "top_today": "Most used today", "nothing_today": "Nothing recorded yet today", "study": "Study", "fun": "Fun",
        "other": "Other", "goal_of": "{used} / {goal}", "date": "{w}, {mon} {d}", "weekdays": "Mon Tue Wed Thu Fri Sat Sun",
        "btn_settings": "Settings", "btn_pause": "Pause", "btn_resume": "Resume", "btn_quit": "Quit",
        "app_a": "Screen ", "app_b": "Time", "active_today": "Active today", "focus": "Focus", "longest": "Longest {t}",
        "top3": "Most used", "goal_short": "Goal {t}", "limit_short": "Limit {t}", "left": "{t} to go",
        "reached": "Goal reached ✓", "over": "{t} over", "remain": "{t} left", "no_goal": "No goal set",
        "share": "{p}% of today", "unit_min": "min",
        "open_report": "Open report", "settings": "Settings…", "pause": "Pause recording", "resume": "Resume recording",
        "quit": "Quit",
        "cont_title": "You've been on {g} for {m} minutes straight",
        "cont_text": "Time to stand up, stretch, or switch to something else.",
        "daily_title": "{m} minutes on {g} today", "daily_text": "That's over your daily limit of {limit} minutes.",
        "cat_over_title": "{m} minutes of {c} today", "cat_over_text": "That's over your daily limit of {limit} minutes.",
        "cat_done_title": "Today's {c} goal is done!", "cat_done_text": "{m} minutes of {c} so far (goal: {limit}).",
        "win_title": "Settings - Screen Time Tracker",
        "tab_cat": "Categories", "tab_goal": "Goals", "tab_limit": "Reminders", "tab_general": "General",
        "cat_hint": "Pick a category for each item used in the last 30 days. The report totals by category and measures focus while studying.",
        "cat_study": "Study", "cat_fun": "Fun", "cat_other": "Other",
        "goal_hint": "Daily goals; the report shows whether you met them. 0 = no goal.",
        "goal_study": "Study at least (min/day)", "goal_fun": "Fun at most (min/day)",
        "goal_note": "You get a notification when the study goal is met; once fun goes over the limit, a reminder every 15 minutes while you keep going.",
        "limit_hint": "Reminders for a single item. 0 = off.\nIn a row: switching away for under 5 minutes doesn't reset it; after the limit, you're reminded every 15 minutes.",
        "limit_item": "Item", "limit_cont": "In a row (min)", "limit_daily": "Per day (min)",
        "add": "+ Add", "delete": "Delete",
        "lang": "Language (tray, settings, notifications)", "lang_auto": "Same as Windows",
        "lang_note": "Reopen this window after changing the language. The report has its own switch in its top-right corner.",
        "adv": "Advanced rules (renaming, grouping, not-away) live in these files; edit them in Notepad:",
        "open_folder": "Open folder",
        "save": "Save", "cancel": "Close", "saved": "Saved. Takes effect right away.",
        "loading": "Reading the last 30 days of records…",
        "minutes": "{m} min (last 30 days)",
    },
}


def tr(lang, key, **kw):
    return TEXT[lang][key].format(**kw)
