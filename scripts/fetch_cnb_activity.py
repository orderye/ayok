import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

PROFILE_URL = "https://cnb.cool/u/cnb.dgyOUWMigHA"
OUT_PATH = Path(__file__).resolve().parent.parent / "data" / "cnb-activity.json"

LEVEL_CLASSES = [
    ("bg-brand-400", 4),
    ("bg-brand-300", 3),
    ("bg-brand-200", 2),
    ("bg-brand-100", 1),
]


def find_browser():
    candidates = [
        os.environ.get("CHROME_BIN", ""),
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
        "/opt/google/chrome/chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    ]
    for c in candidates:
        if not c:
            continue
        if os.path.isabs(c) and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
        found = shutil.which(c)
        if found:
            return found
    raise RuntimeError("No Chromium-based browser found")


def render_dom(browser):
    cmd = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--hide-scrollbars",
        "--window-size=1440,1200",
        "--virtual-time-budget=12000",
        "--dump-dom",
        PROFILE_URL,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=90, check=True)
    return res.stdout


def extract_stats(html):
    labels = ["累计活跃度", "提交", "Issue", "合并请求", "代码审查"]
    positions = []
    cursor = 0
    for label in labels:
        idx = html.find(label, cursor)
        if idx == -1:
            return None
        positions.append(idx + len(label))
        cursor = positions[-1]
    tail = html[cursor:cursor + 20000]
    month_m = re.search(r">\s*1\s*月\s*<|<table\b", tail)
    end_pos = cursor + (month_m.start() if month_m else 1500)
    bounds = positions + [end_pos]

    values = []
    for i in range(5):
        seg = html[bounds[i]:bounds[i + 1]]
        txt = "".join(re.findall(r">([^<>]+)<", seg))
        m = re.search(r"\d+(?:\.\d+)?\s*[kK]?", txt)
        values.append(m.group(0).replace(" ", "").upper() if m else "0")
    return dict(zip(labels, values))


def extract_calendar(html):
    days = {}
    for tag in re.findall(r"<td\b[^>]*>", html):
        m_day = re.search(r'data-day="(\d{4}-\d{2}-\d{2})"', tag)
        if not m_day:
            continue
        cls = re.search(r'class="([^"]*)"', tag)
        cls_str = cls.group(1) if cls else ""
        level = 0
        for name, lv in LEVEL_CLASSES:
            if name in cls_str:
                level = lv
                break
        days[m_day.group(1)] = {"level": level}

    scores = {}
    m_next = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if m_next:
        try:
            data = json.loads(m_next.group(1))
            cal = data["props"]["pageProps"]["initialState"]["user"]["overview"]["userCalendar"]
            for ymd, info in cal.items():
                iso = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:8]}"
                scores[iso] = info.get("score", 0)
        except (ValueError, KeyError, TypeError):
            pass

    for iso, obj in days.items():
        obj["score"] = scores.get(iso, 0)
    return days


def main():
    browser = find_browser()
    html = render_dom(browser)
    days = extract_calendar(html)
    stats = extract_stats(html)
    if len(days) < 300:
        raise RuntimeError(f"Unexpectedly few calendar days parsed: {len(days)}")
    payload = {
        "source": PROFILE_URL,
        "updated_at": datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M"),
        "stats": stats,
        "days": dict(sorted(days.items())),
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    if OUT_PATH.exists():
        try:
            old = json.loads(OUT_PATH.read_text(encoding="utf-8"))
            if old.get("days") == payload["days"] and old.get("stats") == payload["stats"]:
                print(f"No activity data changes ({len(days)} days).")
                return
        except (ValueError, OSError):
            pass
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({len(days)} days, stats={stats})")


if __name__ == "__main__":
    sys.exit(main())
