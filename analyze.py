"""给 Claude 看的简短汇总：python analyze.py [天数，默认 7]"""
import collections
import statistics
import sys

import tracker as T

sys.stdout.reconfigure(encoding="utf-8")


def hm(s):
    return f"{int(s // 3600)}h{int(s % 3600 // 60):02d}m"


def main(n_days=7):
    db = T.connect()
    T.import_csvs(db)
    days = T.list_days(db)[-n_days:]
    al, gr, na = T.load_aliases(), T.load_aliases(T.GROUP_FILE), T.load_not_away()
    for d in days:
        segs = T.load_day(db, d, al, na)
        active = [s for s in segs if s[2] != "idle"]
        if not active:
            continue
        tot, titles = collections.Counter(), collections.Counter()
        hours = collections.defaultdict(collections.Counter)
        runs, prev = [], None
        for a, b, app, title, site in segs:
            g = "离开" if app == "idle" else T.group_of(app, title, site, gr)
            tot[g] += b - a
            if app != "idle":
                titles[(g, title[:50])] += b - a
                # 连续停在同一个分组上算一段，用来看切换次数
                if runs and g == prev and a - runs[-1][1] <= 10:
                    runs[-1][1] = b
                else:
                    runs.append([a, b])
                    prev = g
            t = a
            while t < b:
                h = t // 3600
                e = min(b, (h + 1) * 3600)
                hours[h][g] += e - t
                t = e

        lens = [b - a for a, b in runs]
        act = sum(lens)
        print(f"===== {d}  {hm(active[0][0])}-{hm(active[-1][1])}  在用 {hm(act)}")
        print(f"  切换 {len(runs)} 次 (每小时 {round(len(runs) / (act / 3600))})，"
              f"中位停留 {statistics.median(lens):.0f}s，≥15分钟的时段 {sum(x >= 900 for x in lens)} 次")
        print("  " + "，".join(f"{g} {hm(v)}" for g, v in tot.most_common(12)))
        print("  标题前 10：")
        for (g, t), v in titles.most_common(10):
            print(f"    {hm(v)} [{g}] {t}")
        print("  每小时（在用分钟：主要内容）：")
        for h in sorted(hours):
            c = hours[h]
            m = sum(v for k, v in c.items() if k != "离开") // 60
            if m:
                top = "，".join(f"{k} {v // 60}m" for k, v in c.most_common() if k != "离开" and v >= 180)
                print(f"    {h:02d}: {m:2d}m  {top[:100]}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 7)
