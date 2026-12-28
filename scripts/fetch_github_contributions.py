import json
import re
import shutil
import subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path

CONTRIB_URL = "https://github.com/users/orderye/contributions"
OUT_PATH = Path(__file__).resolve().parent.parent / "data" / "github-activity.json"


def fetch_fragment():
    curl = shutil.which("curl") or "curl"
    res = subprocess.run(
        [curl, "-fsSL", "--max-time", "30",
         "-A", "Mozilla/5.0 (compatible; ayok-activity-sync/1.0)", CONTRIB_URL],
        capture_output=True, text=True, check=True,
    )
    return res.stdout


def parse(html):
    cells = {}
    for tag in re.findall(r"<td\b[^>]*>", html):
        if "ContributionCalendar-day" not in tag:
            continue
        m_id = re.search(r'id="contribution-day-component-(\d+)-(\d+)"', tag)
        m_date = re.search(r'data-date="(\d{4}-\d{2}-\d{2})"', tag)
        m_lv = re.search(r'data-level="(\d+)"', tag)
        if m_id and m_date and m_lv:
            key = f"{m_id.group(1)}-{m_id.group(2)}"
            cells[key] = {
                "date": m_date.group(1),
                "level": int(m_lv.group(1)),
                "row": int(m_id.group(1)),
                "col": int(m_id.group(2)),
                "count": 0,
            }

    tips = dict(
        (m.group(1), m.group(2).strip())
        for m in re.finditer(
            r'<tool-tip[^>]*for="(contribution-day-component-[^"]+)"[^>]*>(.*?)</tool-tip>',
            html,
            re.S,
        )
    )
    for key, obj in cells.items():
        r, c = key.split("-")
        full_id = f"contribution-day-component-{r}-{c}"
        txt = tips.get(full_id, "")
        m = re.match(r"(\d+)\s+contribution", txt)
        if m:
            obj["count"] = int(m.group(1))
        if not obj["count"] and txt and not txt.startswith("No "):
            m2 = re.search(r"\d+", txt)
            if m2:
                obj["count"] = int(m2.group(0))

    total = None
    m_tot = re.search(r">\s*([\d,]+)\s*</span>?\s*contributions|([\d,]+)\s+contributions\s+in the last year", re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)))
    if m_tot:
        total = int((m_tot.group(1) or m_tot.group(2)).replace(",", ""))
    return cells, total


def summarize(days, total):
    counts = sorted(
        ((v["date"], v["count"]) for v in days.values()),
        key=lambda x: x[0],
    )
    active_days = sum(1 for _, c in counts if c > 0)
    best_streak = cur = 0
    for _, c in counts:
        if c > 0:
            cur += 1
            best_streak = max(best_streak, cur)
        else:
            cur = 0
    total_sum = sum(c for _, c in counts)
    return {
        "total": total if total is not None else total_sum,
        "active_days": active_days,
        "longest_streak": best_streak,
        "max_day": max((c for _, c in counts), default=0),
    }


def main():
    html = fetch_fragment()
    cells, total = parse(html)
    days = {}
    max_row = max_col = 0
    for v in cells.values():
        days[v["date"]] = v
        max_row = max(max_row, v["row"])
        max_col = max(max_col, v["col"])
    if len(days) < 300:
        raise RuntimeError(f"Unexpectedly few GitHub contribution days: {len(days)}")

    payload = {
        "source": "https://github.com/orderye",
        "updated_at": datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M"),
        "stats": summarize(days, total),
        "grid": {"rows": max_row + 1, "cols": max_col + 1},
        "days": dict(sorted(days.items())),
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    if OUT_PATH.exists():
        try:
            old = json.loads(OUT_PATH.read_text(encoding="utf-8"))
            if old.get("days") == payload["days"] and old.get("stats") == payload["stats"]:
                print(f"No GitHub contribution changes ({len(days)} days).")
                return
        except (ValueError, OSError):
            pass
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({len(days)} days, stats={payload['stats']})")


if __name__ == "__main__":
    main()
