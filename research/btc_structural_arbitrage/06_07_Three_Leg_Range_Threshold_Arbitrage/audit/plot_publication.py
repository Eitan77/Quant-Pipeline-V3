"""Render feed versus order latency for one account using the replay report."""
import argparse
import csv
from html import escape
from pathlib import Path


def render(rows, field, capital, output):
    grid = {(int(r["feed_ms"]), int(r["order_ms"])): float(r[field])
            for r in rows if int(r["capital_usd"]) == capital and r[field]}
    feeds = sorted({f for f, _ in grid})
    orders = sorted({o for _, o in grid})
    magnitude = max(map(abs, grid.values()), default=1) or 1
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="820" height="390">',
           '<rect width="100%" height="100%" fill="white"/>',
           '<g font-family="sans-serif" font-size="13" fill="#192533">',
           f'<text x="20" y="24" font-size="18">{escape(field.replace("_", " "))} · {capital:,} USD</text>',
           '<text x="20" y="48">Rows show feed delay · Columns show one-way order delay</text>']
    for j, order in enumerate(orders):
        svg.append(f'<text x="{155 + 99*j}" y="75" text-anchor="middle">{order} ms</text>')
    for i, feed in enumerate(feeds):
        y = 85 + 36*i
        svg.append(f'<text x="20" y="{y+20}">{feed} ms</text>')
        for j, order in enumerate(orders):
            if (feed, order) not in grid:
                continue
            value = grid[feed, order]
            x = 107 + 99*j
            hue = 151 if value >= 0 else 9
            light = 97 - 42 * (abs(value)/magnitude)**0.6
            svg.append(f'<rect x="{x}" y="{y}" width="96" height="32" rx="3" fill="hsl({hue},54%,{light:.2f}%)"/>')
            svg.append(f'<text x="{x+48}" y="{y+21}" text-anchor="middle">{value:,.2f}</text>')
    output.write_text("\n".join([*svg, "</g></svg>"]), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--capital", type=int, default=10000)
    args = parser.parse_args()
    with (args.directory / "summary.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    for field in ("net_settled_usd", "settlement_floor_usd", "full_basket_fill_pct", "unresolved_after_rescue"):
        render(rows, field, args.capital, args.directory / f"{field}_{args.capital}.svg")
