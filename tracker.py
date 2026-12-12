"""
电脑使用记录器 (Windows)

    pythonw tracker.py           后台记录，右下角托盘有图标（开机自动运行的就是这个）
    python tracker.py report     生成网页报告并打开
    python tracker.py settings   打开设置窗口（托盘图标右键 → 设置 也行）
    python tracker.py console    不要托盘图标，在命令行里记录

每 5 秒记录一次当前前台窗口（程序名 + 窗口标题）。
同时记下多少秒没碰键盘鼠标；生成报告时，一般窗口 2 分钟没操作算离开，
not_away.txt 里的窗口（看视频、写作业）按那里写的分钟数算。
数据保存在本文件夹的 data/tracker.db（SQLite 数据库）里，只存在你自己电脑上。
以前的 CSV 记录会自动导入数据库，原文件移到 data/csv_backup/。
分类（学习 / 娱乐）、每天的目标、用太久提醒在设置窗口里改，存在 settings.json（见 settings.py）。

高级规则文件（groups.txt、aliases.txt、not_away.txt）和 settings.json 不在仓库里（settings.json 第一次运行时自动生成），
规则文件第一次用时把对应的 *.example.txt 复制一份、去掉 .example 再改。没有这些文件也能运行。
需要的库：pip install -r requirements.txt
"""

import csv
import ctypes
import ctypes.wintypes as wt
import json
import os
import re
import shutil
import subprocess
import sqlite3
import sys
import threading
import time
import unicodedata
import webbrowser
from collections import Counter
from datetime import datetime

import settings as S

INTERVAL = 5          # 每几秒记录一次
IDLE_LIMIT = 120      # 多少秒没操作算离开（not_away.txt 里的窗口另算）
DAYS_IN_REPORT = 30   # 报告里最多放几天
HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "data")

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.GetForegroundWindow.restype = wt.HWND
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.CreateMutexW.restype = wt.HANDLE


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


# ---------------- 记录 ----------------

def idle_seconds():
    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    user32.GetLastInputInfo(ctypes.byref(info))
    return ((kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000


def active_window():
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return "", ""
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    title = buf.value

    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    app = ""
    handle = kernel32.OpenProcess(0x1000, False, pid.value)  # QUERY_LIMITED_INFORMATION
    if handle:
        size = wt.DWORD(260)
        pbuf = ctypes.create_unicode_buffer(260)
        if kernel32.QueryFullProcessImageNameW(handle, 0, pbuf, ctypes.byref(size)):
            app = os.path.basename(pbuf.value)
        kernel32.CloseHandle(handle)
    site = browser_site(hwnd) if app.lower() in BROWSERS else ""
    return app, title, site


_uia = None


def browser_site(hwnd):
    """读浏览器地址栏，只返回域名（如 bilibili.com），读不到就返回空"""
    global _uia
    try:
        if _uia is None:
            import comtypes.client
            comtypes.client.GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient as UIA
            auto = comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation)
            cond = auto.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_EditControlTypeId)
            _uia = (UIA, auto, cond)
        UIA, auto, cond = _uia
        edit = auto.ElementFromHandle(hwnd).FindFirst(UIA.TreeScope_Descendants, cond)
        if not edit:
            return ""
        url = edit.GetCurrentPattern(UIA.UIA_ValuePatternId) \
                  .QueryInterface(UIA.IUIAutomationValuePattern).CurrentValue
    except Exception:
        return ""
    host = re.sub(r"^[a-z]+://", "", url.strip().lower()).split("/")[0].split("?")[0]
    host = re.sub(r"^www\.", "", host)
    # 正在地址栏里打字时读到的不是网址，丢掉
    return host if re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}(:\d+)?", host) else ""


DB_FILE = os.path.join(DATA_DIR, "tracker.db")
CSV_BACKUP = os.path.join(DATA_DIR, "csv_backup")


def connect():
    os.makedirs(DATA_DIR, exist_ok=True)
    db = sqlite3.connect(DB_FILE, timeout=30)
    # t 是当天的第几秒；idle 为空表示早期的记录（那时还没记多少秒没操作）
    db.execute("""CREATE TABLE IF NOT EXISTS records (
        day TEXT, t INTEGER, app TEXT, title TEXT, site TEXT, idle INTEGER,
        PRIMARY KEY (day, t))""")
    return db


def import_csvs(db):
    """把 data/ 下的 CSV 导入数据库。已导入的行会跳过，所以重复运行没关系。
    导入完的旧文件移到 csv_backup/（今天的先不动，旧版记录程序可能还在往里写）"""
    today = datetime.now().strftime("%Y-%m-%d")
    for name in sorted(os.listdir(DATA_DIR)):
        if not name.endswith(".csv"):
            continue
        day, path = name[:-4], os.path.join(DATA_DIR, name)
        rows = []
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.reader(f):
                # 列：time, app, title, site, idle（早期的记录只有前三列，离开时 app 直接写 idle）
                r += [""] * (5 - len(r))
                try:
                    h, m, sec = map(int, r[0].split(":"))
                except ValueError:
                    continue   # 表头
                idle = int(r[4]) if r[4].isdigit() else None
                rows.append((day, h * 3600 + m * 60 + sec, r[1], r[2], r[3], idle))
        with db:
            db.executemany("INSERT OR IGNORE INTO records VALUES (?,?,?,?,?,?)", rows)
        if day != today:
            os.makedirs(CSV_BACKUP, exist_ok=True)
            shutil.move(path, os.path.join(CSV_BACKUP, name))


def list_days(db):
    return [d for (d,) in db.execute("SELECT DISTINCT day FROM records ORDER BY day")]


def single_instance():
    """只允许一个记录程序在跑，避免时间被重复计算"""
    global _mutex
    _mutex = kernel32.CreateMutexW(None, False, "ScreenTimeTracker_single_instance")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


FOCUS_MIN = 15 * 60   # 连续停在同一项上这么久，才算一段"专注"


def focus_stats(segs, groups):
    """专注度，算法和报告里的 focusOf 一样：同一项连着用的时间合成一段，
    中间夹着不到 30 秒的别的窗口、前后又是同一项，算没打断"""
    runs = []   # [分组, 开始, 结束, 实际在用秒数]
    for a, b, app, title, site in segs:
        if app == "idle":
            continue
        g = group_of(app, title, site, groups)
        if runs and runs[-1][0] == g and a - runs[-1][2] <= 10:
            runs[-1][2] = b
            runs[-1][3] += b - a
        else:
            runs.append([g, a, b, b - a])
    i = 1
    while i < len(runs) - 1:
        p, x, n = runs[i - 1], runs[i], runs[i + 1]
        if x[2] - x[1] < 30 and p[0] == n[0] and x[1] - p[2] <= 10 and n[1] - x[2] <= 10:
            p[2] = n[2]
            p[3] += x[3] + n[3]
            del runs[i:i + 2]
        else:
            i += 1
    active = sum(r[3] for r in runs)
    deep = sum(r[3] for r in runs if r[2] - r[1] >= FOCUS_MIN)
    return {
        "score": deep / active if active else 0,
        "longest": max((r[2] - r[1] for r in runs), default=0),
        "runs": [(r[1], r[2], r[2] - r[1] >= FOCUS_MIN) for r in runs],
        "start": segs[0][0] if segs else 0, "end": segs[-1][1] if segs else 0,
    }


def today_stats(db, day):
    """今天每个分组用了多少秒（不算离开）+ 专注度，算法和报告一样"""
    groups = load_aliases(GROUP_FILE)
    segs = load_day(db, day, load_aliases(), load_not_away())
    use = Counter()
    for a, b, app, title, site in segs:
        if app != "idle":
            use[group_of(app, title, site, groups)] += b - a
    return use, focus_stats(segs, groups)


class Recorder:
    """每 5 秒记一条；每分钟重新算一次今天的用量（给托盘显示和每天上限提醒用）"""

    def __init__(self):
        self.paused = False
        self.stopped = threading.Event()
        self.settings = S.Watcher()
        self.today = Counter()         # 分组 -> 今天用了多少秒
        self.focus = focus_stats([], {})   # 今天的专注度（托盘面板用）
        self.on_update = lambda: None  # 托盘用：今天的用量更新后调用

    def category_totals(self):
        s, tot = self.settings.get(), Counter()
        for g, sec in self.today.items():
            tot[S.category(s, g)] += sec
        return tot

    def run(self):
        db = connect()
        import_csvs(db)
        reminder = Reminder()
        last_sum = 0
        while not self.stopped.is_set():
            try:
                if not self.paused:
                    self.tick(db, reminder)
                if time.time() - last_sum >= 60:
                    last_sum = time.time()
                    self.today, self.focus = today_stats(db, datetime.now().strftime("%Y-%m-%d"))
                    self.on_update()
            except Exception:
                pass  # 比如数据库暂时被占用，跳过这一次，别让程序崩掉
            self.stopped.wait(INTERVAL)

    def tick(self, db, reminder):
        now = datetime.now()
        # 不在这里判断是不是离开了：把窗口和"多少秒没操作"都记下来，生成报告时再按 not_away.txt 判断
        idle = int(idle_seconds())
        app, title, site = active_window()
        t = now.hour * 3600 + now.minute * 60 + now.second
        with db:
            db.execute("INSERT OR IGNORE INTO records VALUES (?,?,?,?,?,?)",
                       (now.strftime("%Y-%m-%d"), t, app, title, site, idle))
        if idle <= away_limit(app, title, site, load_not_away()):
            reminder.tick(group_of(app, title, site, load_aliases(GROUP_FILE)), self.settings.get(),
                          self.today, self.category_totals(), now.strftime("%Y-%m-%d"))


# ---------------- 提醒 ----------------

BREAK = 5 * 60      # 离开这一项超过 5 分钟，下次重新计时
REPEAT = 15 * 60    # 提醒过之后还在用，每 15 分钟再提醒一次


def notify(title, text):
    """弹一条 Windows 通知（借用 PowerShell 的通知身份，不用装别的东西）"""
    esc = lambda x: (x.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                     .replace("'", "''"))
    script = rf"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null
$x = New-Object Windows.Data.Xml.Dom.XmlDocument
$x.LoadXml('<toast><visual><binding template="ToastGeneric"><text>{esc(title)}</text><text>{esc(text)}</text></binding></visual></toast>')
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}}\WindowsPowerShell\v1.0\powershell.exe').Show([Windows.UI.Notifications.ToastNotification]::new($x))
"""
    import base64
    enc = base64.b64encode(script.encode("utf-16-le")).decode()
    subprocess.Popen(["powershell", "-NoProfile", "-EncodedCommand", enc],
                     creationflags=0x08000000)  # CREATE_NO_WINDOW


class Reminder:
    """四种提醒（设置都在 settings.json）：
    1. 某一项连着用太久（limits 的 continuous）。中间切走不到 5 分钟不算断开。
    2. 某一项今天总共用太久（limits 的 daily），而且现在还在用。
    3. 设了"每天最多"的分类（比如娱乐）今天总共用太久，而且现在还在用。
    4. 设了"每天至少"的分类（比如学习）今天达到目标，只提醒一次。
    1~3 提醒过之后还在用，每 15 分钟再提醒一次。"""

    def __init__(self):
        self.runs = {}    # 分组 -> [开始时间, 最后一次在用的时间, 下次提醒的秒数]
        self.day = None
        self.next = {}    # 今天的提醒 -> 用到多少秒时再提醒（每天清空）

    def tick(self, g, s, today, cats, day):
        lang, now = S.language(s), time.time()

        def say(kind, **kw):
            notify(S.tr(lang, kind + "_title", **kw), S.tr(lang, kind + "_text", **kw))

        cat = S.category(s, g)
        cdef = S.cat_def(s, cat) or {}

        if day != self.day:
            self.day, self.next = day, {}
        rule = next((r for r in s["limits"] if r.get("item", "").lower() == g.lower()), {})

        # 1. 连着用
        cont = float(rule.get("continuous") or 0) * 60
        if cont:
            r = self.runs.get(g)
            if not r or now - r[1] > BREAK:
                r = self.runs[g] = [now, now, cont]
            r[1] = now
            if now - r[0] >= r[2]:
                say("cont", g=g, m=int((now - r[0]) // 60))
                r[2] += REPEAT

        # 2、3. 每天上限：超过了并且正在用才提醒
        checks = [("daily", "item:" + g, today.get(g, 0), float(rule.get("daily") or 0) * 60)]
        if cdef.get("goal") == "max":
            checks.append(("cat_over", "max:" + cat, cats.get(cat, 0), float(cdef.get("minutes") or 0) * 60))
        for kind, key, used, limit in checks:
            if limit and used >= self.next.get(key, limit):
                say(kind, g=g, c=S.cat_name(s, cat, lang), m=int(used // 60), limit=int(limit // 60))
                self.next[key] = used + REPEAT

        # 4. "每天至少"的目标完成
        for c in s["cats"]:
            goal = float(c.get("minutes") or 0) * 60
            key = "min:" + c["id"]
            if c.get("goal") == "min" and goal and cats.get(c["id"], 0) >= goal and key not in self.next:
                say("cat_done", c=S.cat_name(s, c["id"], lang), m=int(cats[c["id"]] // 60), limit=int(goal // 60))
                self.next[key] = True


# ---------------- 报告 ----------------

ALIAS_FILE = os.path.join(HERE, "aliases.txt")
BROWSER_SUFFIX = re.compile(r"\s+-\s+(Google Chrome|Microsoft\W*Edge|Mozilla Firefox)$")
UNREAD_COUNT = re.compile(r"\s*\(\d+\)")


GROUP_FILE = os.path.join(HERE, "groups.txt")
BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe"}
SITE_SPLIT = re.compile(r"\s+[-|–—]\s+")


def app_names(rules):
    """groups.txt 里 `xxx.exe => 名字` 的行是程序改名"""
    return {k: n for k, n in rules if k.endswith(".exe")}


def group_of(app, title, site, rules):
    """合并视图里的分组：浏览器按网站（有域名就用域名），其他程序按程序名"""
    if app.lower() not in BROWSERS:
        return app_names(rules).get(app.lower()) or re.sub(r"\.exe$", "", app, flags=re.I)
    if site:
        for key, name in rules:
            if key in site:
                return name
        return site
    low = title.lower()   # 旧记录没有域名，只能靠标题猜
    for key, name in rules:
        if key in low:
            return name
    parts = SITE_SPLIT.split(title)
    return parts[-1].strip() if len(parts) > 1 else (title or "(无标题)")


def load_aliases(path=None):
    """读 aliases.txt / groups.txt：每行 `标题里包含的文字 => 名字`"""
    rules = []
    path = path or ALIAS_FILE
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=>" in line:
                    key, name = (s.strip() for s in line.split("=>", 1))
                    if key and name:
                        rules.append((key.lower(), name))
    return rules


def clean_title(title, aliases):
    """把同一个东西的不同写法统一成一个标题"""
    # 去掉开头的状态符号：Claude 的 ◐ ◑ ✳、VS Code 未保存的 ● 等
    i = 0
    while i < len(title) and not unicodedata.category(title[i])[0] in "LN":
        i += 1
    title = title[i:]
    title = BROWSER_SUFFIX.sub("", title)   # 程序名一栏已经写了是 Chrome
    title = UNREAD_COUNT.sub("", title)     # Inbox (22) -> Inbox
    low = title.lower()
    for key, name in aliases:
        if key in low:
            return name
    return title


NOT_AWAY_FILE = os.path.join(HERE, "not_away.txt")


def load_not_away():
    """读 not_away.txt：每行 `包含的文字 => 分钟`"""
    rules = []
    for key, mins in load_aliases(NOT_AWAY_FILE):
        try:
            rules.append((key, float(mins) * 60))
        except ValueError:
            pass
    return rules


def away_limit(app, title, site, rules):
    """在这个窗口上多久没操作算离开"""
    text = f"{app} {site} {title}".lower()
    for key, limit in rules:
        if key in text:
            return limit
    return IDLE_LIMIT


def load_day(db, day, aliases=(), not_away=()):
    """把每 5 秒一条的记录合并成连续的时间段 [开始秒, 结束秒, 程序, 标题, 域名]，离开的时间段程序记为 idle"""
    rows = [(t, app or "(未知)", clean_title(title, aliases), site, idle) for t, app, title, site, idle
            in db.execute("SELECT t, app, title, site, idle FROM records WHERE day = ? ORDER BY t", (day,))]
    away = [app == "idle" for _, app, _, _, _ in rows]

    # 新记录：同一段没操作的时间（最后一次操作的时刻相同）只要总长超过这个窗口的上限，整段都算离开
    i = 0
    while i < len(rows):
        if rows[i][4] is None:
            i += 1
            continue
        last_input = rows[i][0] - rows[i][4]
        j = i
        while j + 1 < len(rows) and rows[j + 1][4] is not None                 and abs(rows[j + 1][0] - rows[j + 1][4] - last_input) <= 3:
            j += 1
        longest = rows[j][4]
        for k in range(i, j + 1):
            if longest > away_limit(*rows[k][1:4], not_away):
                away[k] = True
        i = j + 1

    # 旧记录：离开是没操作 2 分钟后才记上的，把前面那 2 分钟也算作离开
    for i, (t, app, _, _, _) in enumerate(rows):
        if app == "idle" and (i == 0 or rows[i - 1][1] != "idle"):
            k = i - 1
            while k >= 0 and rows[k][0] >= t - IDLE_LIMIT and rows[k][4] is None                     and away_limit(*rows[k][1:4], not_away) == IDLE_LIMIT:
                away[k] = True
                k -= 1

    segs = []
    for (t, app, title, site, _), gone in zip(rows, away):
        if gone:
            app, title, site = "idle", "", ""
        last = segs[-1] if segs else None
        if last and last[2] == app and last[3] == title and t - last[1] <= INTERVAL * 2:
            last[1] = min(t + INTERVAL, 86400)   # 一天最多算到 24:00
        else:
            segs.append([t, min(t + INTERVAL, 86400), app, title, site])
    return segs


def report():
    db = connect()
    import_csvs(db)   # 旧版记录程序还在跑时，它写的 CSV 也能进报告
    days = list_days(db)[-DAYS_IN_REPORT:]
    if not days:
        print("还没有任何记录。")
        return
    aliases = load_aliases()
    groups = load_aliases(GROUP_FILE)
    not_away = load_not_away()
    data = {d: [s[:4] + [group_of(*s[2:5], groups)] for s in load_day(db, d, aliases, not_away)] for d in days}
    with open(os.path.join(HERE, "report_template.html"), encoding="utf-8") as f:
        html = f.read()
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = html.replace("/*__DATA__*/{}", payload)
    names = json.dumps(app_names(groups), ensure_ascii=False).replace("</", "<\\/")
    html = html.replace("/*__NAMES__*/{}", names)
    st = S.load()
    cfg = json.dumps({k: st[k] for k in ("cats", "pinned", "categories", "limits")}, ensure_ascii=False)
    html = html.replace("/*__SETTINGS__*/{}", cfg.replace("</", "<\\/"))
    out = os.path.join(HERE, "report.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    webbrowser.open("file:///" + out.replace("\\", "/"))


def open_settings():
    """在另一个进程里开设置窗口（tkinter 和托盘不能挤在同一个线程里）"""
    exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    subprocess.Popen([exe if os.path.exists(exe) else sys.executable, os.path.abspath(__file__), "settings"])


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "report":
        return report()
    if cmd == "settings":
        import settings_gui
        return settings_gui.main()
    if not single_instance():
        print("已经有一个记录程序在运行了。")
        return
    rec = Recorder()
    if cmd != "console":
        try:
            import tray
        except ImportError:   # 没装 pystray 就不显示托盘图标，照样记录
            tray = None
        if tray:
            threading.Thread(target=rec.run, daemon=True).start()
            return tray.run(rec)
    print(f"开始记录，每 {INTERVAL} 秒一次。按 Ctrl+C 停止。")
    try:
        rec.run()
    except KeyboardInterrupt:
        print("\n已停止。")


if __name__ == "__main__":
    main()
