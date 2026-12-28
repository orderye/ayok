import json
import re
import shutil
import subprocess
from pathlib import Path

OUT_PATH = Path(__file__).resolve().parent.parent / "data" / "github-pinned.json"
GRAPHQL = (
    'query { user(login: "orderye") { pinnedItems(first: 6, types: REPOSITORY) '
    '{ nodes { ... on Repository { name description url homepageUrl stargazerCount '
    'primaryLanguage { name color } } } } } }'
)


def strip_tags(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).strip()


def via_gh():
    gh = shutil.which("gh")
    if not gh:
        return None
    res = subprocess.run(
        [gh, "api", "graphql", "-f", f"query={GRAPHQL}"],
        capture_output=True, text=True, timeout=30,
    )
    if res.returncode != 0:
        return None
    data = json.loads(res.stdout)
    nodes = data["data"]["user"]["pinnedItems"]["nodes"]
    out = []
    for n in nodes:
        lang = n.get("primaryLanguage") or {}
        out.append({
            "name": n["name"],
            "description": n.get("description") or "",
            "url": n["url"],
            "homepage": n.get("homepageUrl") or "",
            "stars": n.get("stargazerCount") or 0,
            "language": lang.get("name", ""),
            "language_color": lang.get("color") or "#8b949e",
        })
    return out


def via_html():
    curl = shutil.which("curl") or "curl"
    res = subprocess.run(
        [curl, "-fsSL", "--max-time", "30",
         "-A", "Mozilla/5.0 (compatible; ayok-pinned-sync/1.0)", "https://github.com/orderye"],
        capture_output=True, text=True, check=True,
    )
    html = res.stdout
    items = re.findall(r'<li[^>]*pinned-item-list-item[^>]*>(.*?)</li>', html, re.S)
    out = []
    for li in items:
        m_url = re.search(r'<a[^>]+href="(/orderye/[^"]+)"[^>]*class="[^"]*text-bold[^"]*"', li)
        if not m_url:
            m_url = re.search(r'href="(/orderye/[^"]+)"', li)
        if not m_url:
            continue
        path = m_url.group(1).split("/")
        m_desc = re.search(r'<p[^>]*pinned-item-desc[^>]*>(.*?)</p>', li, re.S)
        m_lang = re.search(r'itemprop="programmingLanguage"[^>]*>(.*?)</span>', li, re.S)
        m_color = re.search(r'style="background-color:\s*(#[0-9a-fA-F]+)"', li)
        m_star = re.search(r'href="/orderye/[^"]+/stargazers"[^>]*>.*?([\d,]+)\s*</a>', li, re.S)
        stars = int(m_star.group(1).replace(",", "")) if m_star else 0
        out.append({
            "name": path[2],
            "description": strip_tags(m_desc.group(1)) if m_desc else "",
            "url": "https://github.com" + path[0] + "/" + path[1] + "/" + path[2],
            "homepage": "",
            "stars": stars,
            "language": strip_tags(m_lang.group(1)) if m_lang else "",
            "language_color": m_color.group(1) if m_color else "#8b949e",
        })
    return out


def main():
    repos = via_gh()
    if not repos:
        repos = via_html()
    if not repos:
        raise RuntimeError("No pinned repositories parsed")
    payload = {"repos": repos}
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    if OUT_PATH.exists():
        try:
            old = json.loads(OUT_PATH.read_text(encoding="utf-8"))
            if old.get("repos") == payload["repos"]:
                print(f"No pinned changes ({len(repos)} repos).")
                return
        except (ValueError, OSError):
            pass
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({len(repos)} repos)")


if __name__ == "__main__":
    main()
