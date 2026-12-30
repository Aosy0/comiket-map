#!/usr/bin/env python3
"""Compose the four generated C109 area maps into one overview SVG.

Usage: python3 generate_c109_overview.py
Reads svg/{east123,east7,west12,south12}.svg and writes svg/overview.svg.
The area maps were drawn at different PDF scales, so each is normalized to the
same median booth-cell size before arranging them in the venue layout."""
import re
import statistics
from pathlib import Path

BASE = Path(__file__).resolve().parent
SVG_DIR = BASE / "svg"
AREAS = ("west12", "east123", "east7", "south12")
TARGET_CELL_SIZE = 10.0
PAD = 40.0
GAP_X = 100.0
GAP_EAST_Y = 60.0
GAP_SOUTH_X = 60.0


def f(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return s if s not in ("-0", "") else "0"


def extract_content(text):
    start = re.search(r'<g class="c109-map-content"[^>]*>', text)
    if not start:
        raise ValueError("c109-map-content group not found")
    depth = 0
    for tok in re.finditer(r'<g\b[^>]*>|</g>', text[start.start():]):
        depth += -1 if tok.group(0).startswith("</") else 1
        if depth == 0:
            end = start.start() + tok.end()
            return text[start.start():end]
    raise ValueError("c109-map-content group is not closed")


def load_area(name):
    text = (SVG_DIR / f"{name}.svg").read_text(encoding="utf-8")
    vb = [float(v) for v in re.search(r'viewBox="([^"]+)"', text).group(1).split()]
    style = re.search(r'<defs><style>(.*?)</style></defs>', text, re.S)
    if not style:
        raise ValueError(f"{name}: shared style not found")
    cells = re.findall(r'<rect class="c109-cell"[^>]*?width="([^"]+)" height="([^"]+)"', text)
    if not cells:
        raise ValueError(f"{name}: no booth cells found")
    side = statistics.median((float(w) * float(h)) ** 0.5 for w, h in cells)
    scale = TARGET_CELL_SIZE / side
    return {
        "vw": vb[2],
        "vh": vb[3],
        "scale": scale,
        "w": vb[2] * scale,
        "h": vb[3] * scale,
        "style": style.group(1).strip(),
        "content": extract_content(text),
    }


def main():
    areas = {name: load_area(name) for name in AREAS}
    styles = {a["style"] for a in areas.values()}
    if len(styles) != 1:
        raise ValueError("area maps use different styles")

    west, east, east7, south = (areas[n] for n in ("west12", "east123", "east7", "south12"))
    pos = {}
    pos["west12"] = (PAD, PAD)
    east_x = PAD + west["w"] + GAP_X
    pos["east123"] = (east_x, PAD)
    east7_x = east_x + (east["w"] - east7["w"]) / 2
    east7_y = PAD + east["h"] + GAP_EAST_Y
    pos["east7"] = (east7_x, east7_y)
    bottom = max(PAD + west["h"], east7_y + east7["h"])
    south_x = east7_x - GAP_SOUTH_X - south["w"]
    south_y = bottom - south["h"]
    pos["south12"] = (south_x, south_y)
    if south_x < PAD or south_y < PAD + west["h"]:
        raise ValueError("south12 overlaps west12")
    if south_x + south["w"] > east7_x:
        raise ValueError("south12 overlaps east7")

    width = max(pos[name][0] + areas[name]["w"] for name in AREAS) + PAD
    height = max(pos[name][1] + areas[name]["h"] for name in AREAS) + PAD
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {f(width)} {f(height)}" width="{f(width)}" height="{f(height)}" class="c109-map" role="img" aria-label="C109 全体配置図">',
        "<defs><style>",
        next(iter(styles)),
        "</style></defs>",
    ]
    for name in AREAS:
        x, y = pos[name]
        area = areas[name]
        parts.append(
            f'<g class="c109-area" data-area="{name}" transform="translate({f(x)} {f(y)}) scale({area["scale"]:.6f})">'
        )
        parts.append(area["content"])
        parts.append("</g>")
    parts.append("</svg>")
    out = SVG_DIR / "overview.svg"
    out.write_text("\n".join(parts) + "\n", encoding="utf-8")
    sizes = ", ".join(f'{n}:{f(areas[n]["w"])}x{f(areas[n]["h"])}@{areas[n]["scale"]:.3f}' for n in AREAS)
    print(f"Generated {out} ({f(width)}x{f(height)}) pages={sizes}")


if __name__ == "__main__":
    main()
