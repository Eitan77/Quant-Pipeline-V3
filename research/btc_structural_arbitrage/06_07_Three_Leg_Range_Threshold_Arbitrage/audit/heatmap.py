"""Render settlement-floor P&L from a scenario summary as SVG."""
import argparse
import csv
from html import escape
from pathlib import Path


def render(table, destination, title):
    with table.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    values = {(int(r["capital_usd"]), int(r["latency_ms"])):
              float(r.get("pnl_usd", r.get("net_settlement_floor_usd"))) for r in rows}
    capitals = sorted({c for c, _ in values}, key=lambda c: c if c else float("inf"))
    delays = sorted({d for _, d in values})
    bound = max(1, max(map(abs, values.values())))
    width, height = 142 + 89 * len(delays), 110 + 30 * len(capitals)
    items = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
             '<rect width="100%" height="100%" fill="white"/>',
             '<g font-family="system-ui,sans-serif" font-size="12" fill="#182333">',
             f'<text x="20" y="31" font-size="18">{escape(title)}</text>',
             '<text x="20" y="55">Settlement-floor P&amp;L (USD) · One-way order latency</text>']
    for j, delay in enumerate(delays):
        items.append(f'<text x="{169 + j * 89}" y="84" text-anchor="middle">{delay} ms</text>')
    for i, capital in enumerate(capitals):
        y = 93 + i * 30
        label = "$" + format(capital, ",") if capital else "Unlimited"
        items.append(f'<text x="20" y="{y + 18}">{label}</text>')
        for j, delay in enumerate(delays):
            value = values.get((capital, delay))
            if value is None:
                continue
            hue = 150 if value >= 0 else 8
            x = 125 + j * 89
            lightness = 96 - 40 * (abs(value) / bound) ** 0.55
            items.extend([f'<rect x="{x}" y="{y}" width="87" height="28" rx="3" fill="hsl({hue},49%,{lightness:.1f}%)"/>',
                          f'<text x="{x + 43}" y="{y + 18}" text-anchor="middle">{value:,.2f}</text>'])
    items.append("</g></svg>")
    destination.write_text("\n".join(items), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    parser.add_argument("svg", type=Path)
    parser.add_argument("title")
    args = parser.parse_args()
    render(args.summary, args.svg, args.title)
