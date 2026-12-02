"""Draw a contribution activity graph for the profile README.

Reads the last DAYS days of contributions from the GitHub GraphQL API and
writes two SVGs (dark and light) into assets/. Runs in GitHub Actions with the
built-in GITHUB_TOKEN, so no outside service is involved.

Usage: python scripts/activity_graph.py <username>
Set ACTIVITY_SAMPLE=1 to render from made-up numbers without calling the API.
"""

import datetime as dt
import json
import os
import random
import sys
import urllib.request
from pathlib import Path

DAYS = 60
WIDTH, HEIGHT = 900, 300
PAD_L, PAD_R, PAD_T, PAD_B = 50, 25, 55, 45

THEMES = {
    "dark": {"bg": "#0d1117", "text": "#e6edf3", "muted": "#8b949e", "grid": "#21262d",
             "line": "#3fb950", "dot": "#56d364"},
    "light": {"bg": "#ffffff", "text": "#1f2328", "muted": "#59636e", "grid": "#eaeef2",
              "line": "#1a7f37", "dot": "#2da44e"},
}

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def fetch_days(login: str) -> list[tuple[dt.date, int]]:
    token = os.environ["GITHUB_TOKEN"]
    today = dt.datetime.now(dt.timezone.utc).date()
    start = today - dt.timedelta(days=DAYS - 1)
    body = json.dumps({
        "query": QUERY,
        "variables": {"login": login,
                      "from": f"{start}T00:00:00Z",
                      "to": f"{today}T23:59:59Z"},
    }).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=body,
        headers={"Authorization": f"bearer {token}", "User-Agent": "activity-graph"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    if "errors" in data:
        raise SystemExit(f"GraphQL error: {data['errors']}")
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = [(dt.date.fromisoformat(d["date"]), d["contributionCount"])
            for w in weeks for d in w["contributionDays"]]
    return [d for d in days if start <= d[0] <= today]


def sample_days() -> list[tuple[dt.date, int]]:
    today = dt.date.today()
    rnd = random.Random(1)
    return [(today - dt.timedelta(days=DAYS - 1 - i), rnd.choice([0, 0, 1, 2, 3, 5, 8]))
            for i in range(DAYS)]


def render(login: str, days: list[tuple[dt.date, int]], t: dict) -> str:
    counts = [c for _, c in days]
    peak = max(max(counts), 1)
    # Round the y-axis top up to a tidy number with 4 grid steps.
    step = max(1, -(-peak // 4))
    top = step * 4
    plot_w = WIDTH - PAD_L - PAD_R
    plot_h = HEIGHT - PAD_T - PAD_B
    n = len(days)

    def x(i):
        return PAD_L + plot_w * i / max(n - 1, 1)

    def y(v):
        return PAD_T + plot_h * (1 - v / top)

    pts = [(x(i), y(c)) for i, c in enumerate(counts)]
    line = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
    area = f"{PAD_L},{PAD_T + plot_h} {line} {pts[-1][0]:.1f},{PAD_T + plot_h}"

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif">',
        f'<title>{login} contribution activity, last {DAYS} days</title>',
        '<defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{t["line"]}" stop-opacity="0.35"/>'
        f'<stop offset="1" stop-color="{t["line"]}" stop-opacity="0"/></linearGradient></defs>',
        f'<rect width="100%" height="100%" rx="8" fill="{t["bg"]}"/>',
        f'<text x="{WIDTH / 2}" y="30" text-anchor="middle" font-size="17" font-weight="600" '
        f'fill="{t["text"]}">{login}\'s contributions, last {DAYS} days</text>',
        f'<text x="{WIDTH - PAD_R}" y="30" text-anchor="end" font-size="12" fill="{t["muted"]}">'
        f'{sum(counts)} total</text>',
    ]
    for k in range(5):
        v = step * k
        gy = y(v)
        out.append(f'<line x1="{PAD_L}" y1="{gy:.1f}" x2="{WIDTH - PAD_R}" y2="{gy:.1f}" '
                   f'stroke="{t["grid"]}" stroke-width="1"/>')
        out.append(f'<text x="{PAD_L - 10}" y="{gy + 4:.1f}" text-anchor="end" font-size="11" '
                   f'fill="{t["muted"]}">{v}</text>')
    for i, (day, _) in enumerate(days):
        if i % 7 == 0 or i == n - 1:
            out.append(f'<text x="{x(i):.1f}" y="{HEIGHT - 18}" text-anchor="middle" font-size="11" '
                       f'fill="{t["muted"]}">{day.strftime("%d %b")}</text>')
    out.append(f'<polygon points="{area}" fill="url(#fill)"/>')
    out.append(f'<polyline points="{line}" fill="none" stroke="{t["line"]}" stroke-width="2.5" '
               'stroke-linejoin="round" stroke-linecap="round"/>')
    for (px, py), (day, c) in zip(pts, days):
        out.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3" fill="{t["dot"]}">'
                   f'<title>{day}: {c} contribution{"" if c == 1 else "s"}</title></circle>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main() -> None:
    login = sys.argv[1] if len(sys.argv) > 1 else "PrahaladVK"
    days = sample_days() if os.environ.get("ACTIVITY_SAMPLE") else fetch_days(login)
    out_dir = Path(__file__).resolve().parent.parent / "assets"
    out_dir.mkdir(exist_ok=True)
    for name, theme in THEMES.items():
        (out_dir / f"activity-{name}.svg").write_text(render(login, days, theme), encoding="utf-8")
    print(f"Wrote {len(days)} days, {sum(c for _, c in days)} contributions")


if __name__ == "__main__":
    main()
