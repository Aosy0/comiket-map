#!/usr/bin/env python3
"""Rebuild C109 hall maps as clean SVG from the geometry in the official PDF.

Usage: python3 generate_c109_svg.py /path/to/C109Map_all_B4.pdf
Only geometry (block rectangles and separator lines) is read; no colours, fonts or
artwork from the PDF are reused. Outputs svg/{east123,east7,west12,south12}.svg and
stats.json next to this script."""
import json
import math
import sys
import time
from pathlib import Path
from xml.sax.saxutils import escape

import pymupdf as fitz

BASE = Path(__file__).resolve().parent
OUT = BASE / "svg"

PAGES = [
    {"name": "east123", "title": "東1・東2・東3", "prefix": "東1-3", "cells": 2187, "islands": 37},
    {"name": "east7", "title": "東7", "prefix": "東7", "cells": 1014, "islands": 23},
    {"name": "west12", "title": "西1・西2", "prefix": "西1-2", "cells": 1500, "islands": 34},
    {"name": "south12", "title": "南1・南2", "prefix": "南1-2", "cells": 900, "islands": 20},
]

P1_LABELS = list("ユヤモメムミマホヘフヒハノネヌニナトテツチタソセ") + list("スシサコケクキカオエウイ")
P1_HALLS = [(0, 11, "東3"), (11, 24, "東2"), (24, 36, "東1")]
P2_UPPER = list("MLKJIHGFEDCB")
P2_LOWER = list("WVUTSRQPON")
P3_LEFT_UPPER = list("ふひはのねぬになとてつ")
P3_RIGHT_UPPER = list("ちたそせすしさこけくき")
P3_LEFT_LOWER = list("むみまほへ")
P3_RIGHT_LOWER = list("かおえうい")
P4_LABELS = list("tsrqponmlkjihgfedcb")
HALL_STYLES = {
    "東1": {"fill": "#dcecfa", "stroke": "#c6dbee", "ink": "#1c4a70"},
    "東2": {"fill": "#dcecfa", "stroke": "#c6dbee", "ink": "#1c4a70"},
    "東3": {"fill": "#dcecfa", "stroke": "#c6dbee", "ink": "#1c4a70"},
    "東7": {"fill": "#dcecfa", "stroke": "#c6dbee", "ink": "#1c4a70"},
    "西1": {"fill": "#ffe8d4", "stroke": "#f0d4b8", "ink": "#6e3c0a"},
    "西2": {"fill": "#ffe8d4", "stroke": "#f0d4b8", "ink": "#6e3c0a"},
    "南1": {"fill": "#d9f3e1", "stroke": "#bfdcc9", "ink": "#1d5735"},
    "南2": {"fill": "#d9f3e1", "stroke": "#bfdcc9", "ink": "#1d5735"},
}
DEFAULT_HALL_STYLE = {"fill": "#f0eeec", "stroke": "#e5e3df", "ink": "#37352f"}
PAGE_LABEL_FS = {"east123": 20.0, "east7": 22.0, "west12": 22.0, "south12": 24.0}
CELL_GAP = 0.22
DIGIT_ADVANCE = 0.55615  # advance width of one digit in em (Chromium measurement)


def f(v, nd=2):
    s = f'{v:.{nd}f}'.rstrip("0").rstrip(".")
    return s if s not in ("-0", "") else "0"


def isdark(c):
    return c is not None and max(c) < 0.5


def find_blocks(drawings, pno):
    blocks = []
    if pno == 1:  # east7 islands are stroked rectangles
        cond = lambda d, w, h: d.get("type") == "s" and isdark(d.get("color")) and 19 <= w <= 22 and 35 <= h <= 140
    else:
        bw = (17.5, 20.5) if pno == 0 else ((23.5, 26) if pno == 2 else (25, 27))
        cond = lambda d, w, h: d.get("type") == "f" and isdark(d.get("fill")) and bw[0] <= w <= bw[1] and 35 <= h <= 145
    for d in drawings:
        r = d["rect"]
        if cond(d, r.width, r.height):
            blocks.append({"x0": r.x0, "y0": r.y0, "x1": r.x1, "y1": r.y1})
    return blocks


def horizontal_separators(block, drawings):
    x0, y0, x1, y1 = block["x0"], block["y0"], block["x1"], block["y1"]
    bw = x1 - x0
    seps = []
    for d in drawings:
        r = d["rect"]
        if abs(r.width - bw) > 2.0:
            continue
        if r.x0 < x0 - 0.8 or r.x1 > x1 + 0.8:
            continue
        cy = (r.y0 + r.y1) / 2
        if not (y0 + 1.5 < cy < y1 - 1.5):
            continue
        sep = (d.get("type") == "s" and abs(r.height) < 0.05 and isdark(d.get("color"))) or (
            d.get("type") in ("f", "fs") and r.height < 3.0 and isdark(d.get("fill"))
        )
        if sep:
            # thin lines occupy no band; filled bars at least 0.5 thick are thick bands
            if d.get("type") in ("f", "fs") and r.height >= 0.5:
                seps.append((cy, r.y0, r.y1))
            else:
                seps.append((cy, cy, cy))
    seps.sort()
    uniq = []
    for cy, top, bottom in seps:
        if not uniq or cy - uniq[-1][0] > 0.8:
            uniq.append([cy, top, bottom])
        else:
            u = uniq[-1]
            u[1] = min(u[1], top)
            u[2] = max(u[2], bottom)
    return [(top, bottom) for _, top, bottom in uniq]


def row_count(block, drawings):
    return len(horizontal_separators(block, drawings)) + 1


def block_layout(block, drawings):
    x0, y0, x1, y1 = block["x0"], block["y0"], block["x1"], block["y1"]
    rows = []
    prev = y0
    for top, bottom in horizontal_separators(block, drawings):
        rows.append((prev, top))
        prev = bottom
    rows.append((prev, y1))
    assert len(rows) == block["R"], (len(rows), block["R"])
    min_h = min(b - a for a, b in rows)
    cx = (x0 + x1) / 2
    walls = []
    for d in drawings:
        r = d["rect"]
        if d.get("type") not in ("f", "fs") or not isdark(d.get("fill")):
            continue
        if not (0.8 <= r.width <= 2.5 and r.height >= 0.6 * min_h):
            continue
        if not (x0 + 1 < r.x0 and r.x1 < x1 - 1):
            continue
        if abs((r.x0 + r.x1) / 2 - cx) > 1.6:
            continue
        if r.y0 < y0 - 0.5 or r.y1 > y1 + 0.5:
            continue
        walls.append((r.x0, r.x1, r.y0, r.y1))
    uniq_walls = []
    for w in sorted(walls, key=lambda w: -(w[3] - w[2])):
        if not any(
            abs(w[0] - u[0]) < 0.25
            and abs(w[1] - u[1]) < 0.25
            and abs(w[2] - u[2]) < 0.5
            and abs(w[3] - u[3]) < 0.5
            for u in uniq_walls
        ):
            uniq_walls.append(w)
    layout = []
    for a, b in rows:
        split = None
        for wx0, wx1, wy0, wy1 in uniq_walls:
            if min(b, wy1) - max(a, wy0) > 0.5 * (b - a):
                split = (wx0, wx1)
                break
        layout.append({"y0": a, "y1": b, "wall": split})
    return layout


def group_columns(blocks, tol=2.5):
    cols = []
    for b in sorted(blocks, key=lambda b: (b["x0"] + b["x1"]) / 2):
        cx = (b["x0"] + b["x1"]) / 2
        if cols and abs(cx - cols[-1]["cx"]) <= tol:
            cols[-1]["blocks"].append(b)
        else:
            cols.append({"cx": cx, "blocks": [b]})
    for c in cols:
        c["blocks"].sort(key=lambda b: b["y0"])
        c["cx"] = sum((b["x0"] + b["x1"]) / 2 for b in c["blocks"]) / len(c["blocks"])
    return cols


def dedupe_blocks(blocks):
    # drop the tiny extra glyph-like blocks and overprinted duplicate rectangles
    blocks = [b for b in blocks if b["R"] > 1]
    kept = []
    for b in sorted(blocks, key=lambda b: -(b["y1"] - b["y0"])):
        bcx = (b["x0"] + b["x1"]) / 2
        dup = any(
            abs((k["x0"] + k["x1"]) / 2 - bcx) < 3
            and b["y0"] >= k["y0"] - 0.6
            and b["y1"] <= k["y1"] + 0.6
            for k in kept
        )
        if not dup:
            kept.append(b)
    return sorted(kept, key=lambda b: (b["x0"], b["y0"]))


def make_island(hall, label, blocks, font_size):
    blocks = sorted(blocks, key=lambda b: b["y0"])
    rows = sum(b["R"] for b in blocks)
    x0 = min(b["x0"] for b in blocks)
    x1 = max(b["x1"] for b in blocks)
    cx = (x0 + x1) / 2
    if len(blocks) > 1:
        gaps = []
        for a, b in zip(blocks, blocks[1:]):
            gaps.append((b["y0"] - a["y1"], (a["y1"] + b["y0"]) / 2))
        _, yc = max(gaps)
    else:
        yc = blocks[-1]["y1"] + font_size
    return {"hall": hall, "label": label, "blocks": blocks, "R": rows, "cx": cx, "label_y": yc, "font": font_size}


def isdark_drawing(d):
    return isdark(d.get("fill")) or isdark(d.get("color"))


def split_chunk(x0, y0, w, h, horizontal, pitch):
    n = max(1, round((w if horizontal else h) / pitch))
    if horizontal:
        cw = w / n
        return [{"x": x0 + i * cw, "y": y0, "w": cw, "h": h} for i in range(n)]
    ch = h / n
    return [{"x": x0, "y": y0 + i * ch, "w": w, "h": ch} for i in range(n)]


def ordered(rects, order):
    return list(reversed(rects)) if order in ("rl", "bt") else list(rects)


def assign_seq(cells, rects, order, start, skip=()):
    num = start
    for c in ordered(rects, order):
        while num in skip:
            num += 1
        c["num"] = num
        cells.append(c)
        num += 1
    return num


def assign_exact(cells, rects, order, nums):
    seq = ordered(rects, order)
    it = iter(nums)
    for c in seq:
        try:
            n = next(it)
        except StopIteration:
            raise AssertionError((len(seq), "not enough numbers"))
        c["num"] = n
        cells.append(c)


def perim_island(hall, label, cells, labels, font_size=12.5):
    return {"hall": hall, "label": label, "perimeter": True, "cells": cells, "labels": labels, "font": font_size, "R": 0}


def perimeter_east123(drawings):
    chunks = []
    for d in drawings:
        r = d["rect"]
        w, h = r.width, r.height
        if d.get("type") != "fs" or not isdark(d.get("fill")) or len(d["items"]) != 2:
            continue
        if not (5 <= min(w, h) <= 8 and 6 <= max(w, h) <= 90):
            continue
        if not (r.y1 < 185 or r.x1 < 60 or r.x0 > 975):
            continue
        chunks.append({"x0": r.x0, "y0": r.y0, "w": w, "h": h})
    assert len(chunks) == 34, len(chunks)
    right = sorted((c for c in chunks if c["w"] < c["h"] and c["x0"] > 975), key=lambda c: -c["y0"])
    top = sorted((c for c in chunks if c["w"] > c["h"]), key=lambda c: -c["x0"])
    left = sorted((c for c in chunks if c["w"] < c["h"] and c["x0"] < 60), key=lambda c: c["y0"])
    assert (len(right), len(top), len(left)) == (6, 23, 5), (len(right), len(top), len(left))
    cells = []
    num = 1
    skip = {89, 90, 91, 92}
    for c in right:
        num = assign_seq(cells, split_chunk(c["x0"], c["y0"], c["w"], c["h"], False, 9.53), "bt", num, skip)
    for c in top:
        num = assign_seq(cells, split_chunk(c["x0"], c["y0"], c["w"], c["h"], True, 8.57), "rl", num, skip)
    for c in left:
        num = assign_seq(cells, split_chunk(c["x0"], c["y0"], c["w"], c["h"], False, 9.53), "tb", num, skip)
    assert len(cells) == 91 and max(c["num"] for c in cells) == 95
    return [perim_island("外周", "ア", cells, [(32.3, 331.3), (1007.7, 334.3)], 12.5)]


def perimeter_east7(drawings):
    top, wall, diag = [], [], []
    for d in drawings:
        if d.get("type") != "s" or not isdark(d.get("color")) or len(d["items"]) != 1 or d["items"][0][0] != "qu":
            continue
        r = d["rect"]
        w, h = r.width, r.height
        q = d["items"][0][1]
        if 45 <= w <= 60 and 6 <= h <= 11 and r.y1 < 120:
            top.append((r, w, h, q))
        elif 6 <= w <= 11 and 20 <= h <= 55 and r.x1 < 110:
            wall.append((r, w, h, q))
        elif 20 <= w <= 36 and 30 <= h <= 48 and 360 < r.x0 < 540 and 380 < r.y0 < 640:
            diag.append((r, w, h, q))
    assert (len(top), len(wall), len(diag)) == (4, 4, 5), (len(top), len(wall), len(diag))
    cells = []
    num = 1
    for r, w, h, q in sorted(diag, key=lambda t: -t[0].y0):
        p0 = q.ur
        ux, uy = q.lr.x - p0.x, q.lr.y - p0.y
        vx, vy = q.ul.x - p0.x, q.ul.y - p0.y
        length = math.hypot(ux, uy)
        width = math.hypot(vx, vy)
        n = max(1, round(length / 11.6))
        angle = math.degrees(math.atan2(uy, ux))
        for i in range(n):
            cells.append({"ox": p0.x + ux * i / n, "oy": p0.y + uy * i / n, "angle": angle, "cw": length / n, "ch": width, "num": num})
            num += 1
    for r, w, h, q in sorted(top, key=lambda t: -t[0].x0):
        num = assign_seq(cells, split_chunk(r.x0, r.y0, w, h, True, 13.2), "rl", num)
    for r, w, h, q in sorted(wall, key=lambda t: t[0].y0):
        num = assign_seq(cells, split_chunk(r.x0, r.y0, w, h, False, 11.75), "tb", num)
    assert len(cells) == 48 and num == 49, (len(cells), num)
    return [perim_island("東7", "A", cells, [(301.2, 99.6), (105.5, 565.7)], 12.5)]


def perimeter_west(drawings):
    chunks = {}
    for d in drawings:
        r = d["rect"]
        w, h = r.width, r.height
        if d.get("type") not in ("s", "fs") or len(d["items"]) != 2 or not isdark_drawing(d):
            continue
        key = (round(r.x0, 1), round(r.y0, 1), round(w, 1), round(h, 1))
        if 5 <= min(w, h) <= 12 and 6 <= max(w, h) <= 60:
            if r.y1 < 110 or r.y0 > 655 or r.x1 < 105 or r.x0 > 945 or (280 < r.x0 < 760 and 260 < r.y1 < 660):
                chunks[key] = {"x0": r.x0, "y0": r.y0, "x1": r.x1, "y1": r.y1, "w": w, "h": h}
        elif 150 <= w <= 200 and 6 <= h <= 10 and r.y0 > 650:
            chunks[key] = {"x0": r.x0, "y0": r.y0, "x1": r.x1, "y1": r.y1, "w": w, "h": h}
    assert len(chunks) == 48, len(chunks)
    cs = list(chunks.values())
    wide = [c for c in cs if c["w"] > 60]
    reg = [c for c in cs if c["w"] <= 60]
    top = [c for c in reg if c["w"] > c["h"] and c["y1"] < 110]
    walls_l = [c for c in reg if c["w"] < c["h"] and c["x0"] < 100]
    walls_r = [c for c in reg if c["w"] < c["h"] and c["x0"] > 945]
    inner_h = [c for c in reg if c["w"] > c["h"] and c["y1"] >= 110]
    inner_v = [c for c in reg if c["w"] < c["h"] and c["y1"] >= 110 and 150 < c["x0"] < 945]
    assert (len(top), len(walls_l), len(walls_r), len(inner_h), len(inner_v), len(wide)) == (20, 12, 8, 2, 4, 2)
    # West 1 (me): 69 cells (62-65 missing)
    cells_me = []
    num = 40
    for c in sorted([c for c in top if c["x0"] < 500], key=lambda c: c["x0"]):
        num = assign_seq(cells_me, split_chunk(c["x0"], c["y0"], c["w"], c["h"], True, 11.75), "lr", num)
    assert num == 58
    nums = iter(range(39, 15, -1))
    for c in sorted(walls_l, key=lambda c: c["y0"]):
        assign_exact(cells_me, split_chunk(c["x0"], c["y0"], c["w"], c["h"], False, 11.75), "tb", nums)
    assert list(nums) == []
    for c in sorted([c for c in inner_h if c["x0"] < 500], key=lambda c: c["x0"]):
        assign_exact(cells_me, split_chunk(c["x0"], c["y0"], c["w"], c["h"], True, 11.75), "lr", [61, 60, 59, 58])
    num = 66
    for c in sorted([c for c in inner_v if c["x0"] < 500], key=lambda c: c["y0"]):
        num = assign_seq(cells_me, split_chunk(c["x0"], c["y0"], c["w"], c["h"], False, 11.75), "tb", num)
    assert num == 74
    for c in [c for c in wide if c["x0"] < 500]:
        assign_exact(cells_me, split_chunk(c["x0"], c["y0"], c["w"], c["h"], True, 11.75), "lr", range(15, 0, -1))
    assert len(cells_me) == 69
    assert sorted(c["num"] for c in cells_me) == list(range(1, 62)) + list(range(66, 74))
    # West 2 (a): 63 cells (16-21 and 62-65 missing)
    cells_a = []
    num = 40
    for c in sorted([c for c in top if c["x0"] >= 500], key=lambda c: -c["x0"]):
        num = assign_seq(cells_a, split_chunk(c["x0"], c["y0"], c["w"], c["h"], True, 11.75), "rl", num)
    assert num == 58
    nums = iter(range(39, 21, -1))
    for c in sorted(walls_r, key=lambda c: c["y0"]):
        assign_exact(cells_a, split_chunk(c["x0"], c["y0"], c["w"], c["h"], False, 11.75), "tb", nums)
    assert list(nums) == []
    for c in sorted([c for c in inner_h if c["x0"] >= 500], key=lambda c: c["x0"]):
        assign_exact(cells_a, split_chunk(c["x0"], c["y0"], c["w"], c["h"], True, 11.75), "lr", [58, 59, 60, 61])
    num = 66
    for c in sorted([c for c in inner_v if c["x0"] >= 500], key=lambda c: c["y0"]):
        num = assign_seq(cells_a, split_chunk(c["x0"], c["y0"], c["w"], c["h"], False, 11.75), "tb", num)
    assert num == 74
    for c in [c for c in wide if c["x0"] >= 500]:
        assign_exact(cells_a, split_chunk(c["x0"], c["y0"], c["w"], c["h"], True, 11.75), "lr", range(1, 16))
    assert len(cells_a) == 63
    assert sorted(c["num"] for c in cells_a) == list(range(1, 16)) + list(range(22, 62)) + list(range(66, 74))
    return [
        perim_island("西1", "め", cells_me, [(123.2, 94.8), (94.4, 647.4), (406.8, 275.5)], 12.5),
        perim_island("西2", "あ", cells_a, [(922.2, 94.9), (923.3, 660.2), (647.0, 279.1)], 12.5),
    ]


def perimeter_south(drawings):
    chunks = []
    for d in drawings:
        r = d["rect"]
        w, h = r.width, r.height
        if d.get("type") != "f" or not isdark(d.get("fill")) or len(d["items"]) != 2:
            continue
        if not (7 <= min(w, h) <= 15 and max(w, h) <= 60):
            continue
        if not (r.y1 < 135 or r.x1 < 75 or r.x0 > 950 or r.y0 > 490):
            continue
        chunks.append({"x0": r.x0, "y0": r.y0, "x1": r.x1, "y1": r.y1, "w": w, "h": h})
    assert len(chunks) == 30, len(chunks)
    bottom_r = [c for c in chunks if c["w"] > c["h"] and c["y0"] > 490 and c["x0"] > 850]
    right = [c for c in chunks if c["x0"] > 950 and c["y0"] < 490]
    top = [c for c in chunks if c["w"] > c["h"] and c["y1"] < 135]
    left = [c for c in chunks if c["w"] < c["h"] and c["x1"] < 75]
    bottom_l = [c for c in chunks if c["w"] > c["h"] and c["y0"] > 490 and c["x0"] < 850]
    assert (len(bottom_r), len(right), len(top), len(left), len(bottom_l)) == (2, 8, 16, 3, 1)
    cells = []
    num = 1
    for c in sorted(bottom_r, key=lambda c: c["x0"]):
        num = assign_seq(cells, split_chunk(c["x0"], c["y0"], c["w"], c["h"], True, 12.8), "lr", num)
    for c in sorted(right, key=lambda c: -c["y0"]):
        num = assign_seq(cells, split_chunk(c["x0"], c["y0"], c["w"], c["h"], False, 12.2), "bt", num)
    for c in sorted(top, key=lambda c: -c["x0"]):
        num = assign_seq(cells, split_chunk(c["x0"], c["y0"], c["w"], c["h"], True, 12.8), "rl", num)
    for c in sorted(left, key=lambda c: c["y0"]):
        num = assign_seq(cells, split_chunk(c["x0"], c["y0"], c["w"], c["h"], False, 12.2), "tb", num)
    for c in sorted(bottom_l, key=lambda c: c["x0"]):
        num = assign_seq(cells, split_chunk(c["x0"], c["y0"], c["w"], c["h"], True, 12.8), "lr", num)
    assert len(cells) == 54 and num == 55, (len(cells), num)
    return [perim_island("外周", "a", cells, [(944.3, 115.7), (57.7, 382.2), (968.8, 473.1)], 13.5)]


def build_islands(drawings, pno):
    blocks = find_blocks(drawings, pno)
    for b in blocks:
        b["R"] = row_count(b, drawings)
    blocks = dedupe_blocks(blocks)
    for b in blocks:
        b["rows"] = block_layout(b, drawings)
    cols = group_columns(blocks)
    islands = []
    if pno == 0:
        assert len(cols) == 36, len(cols)
        for i, col in enumerate(cols):
            hall = next(name for a, z, name in P1_HALLS if a <= i < z)
            islands.append(make_island(hall, P1_LABELS[i], col["blocks"], 11.5))
    elif pno == 1:
        assert len(cols) == 12, len(cols)
        up_cols = [c for c in cols if any(b["y0"] < 375 for b in c["blocks"])]
        lo_cols = [c for c in cols if any(b["y0"] >= 375 for b in c["blocks"])]
        assert len(up_cols) == 12 and len(lo_cols) == 10, (len(up_cols), len(lo_cols))
        for i, col in enumerate(up_cols, start=0):
            up = [b for b in col["blocks"] if b["y0"] < 375]
            islands.append(make_island("東7", P2_UPPER[i], up, 12.5))
        for i, col in enumerate(lo_cols):
            lo = [b for b in col["blocks"] if b["y0"] >= 375]
            islands.append(make_island("東7", P2_LOWER[i], lo, 12.5))
    elif pno == 2:
        assert len(cols) == 22, len(cols)
        left = [c for c in cols if c["cx"] < 500]
        right = [c for c in cols if c["cx"] >= 500]
        assert len(left) == 11 and len(right) == 11, (len(left), len(right))
        for cols_, hall, up_labels, lo_labels in (
            (left, "西1", P3_LEFT_UPPER, P3_LEFT_LOWER),
            (right, "西2", P3_RIGHT_UPPER, P3_RIGHT_LOWER),
        ):
            up_cols = [c for c in cols_ if any(b["y0"] < 375 for b in c["blocks"])]
            lo_cols = [c for c in cols_ if any(b["y0"] >= 375 for b in c["blocks"])]
            assert len(up_cols) == len(up_labels) and len(lo_cols) == len(lo_labels)
            for i, col in enumerate(up_cols):
                up = [b for b in col["blocks"] if b["y0"] < 375]
                islands.append(make_island(hall, up_labels[i], up, 12.5))
            for i, col in enumerate(lo_cols):
                lo = [b for b in col["blocks"] if b["y0"] >= 375]
                islands.append(make_island(hall, lo_labels[i], lo, 12.5))
    else:
        assert len(cols) == 19, len(cols)
        for i, col in enumerate(cols):
            hall = "南1" if i < 10 else "南2"
            islands.append(make_island(hall, P4_LABELS[i], col["blocks"], 13.5))
    perim = [perimeter_east123, perimeter_east7, perimeter_west, perimeter_south][pno](drawings)
    islands.extend(perim)
    return blocks, islands


def render_svg(page_meta, page_rect, islands):
    W, H = page_rect.width, page_rect.height
    prefix = page_meta["prefix"]
    std_islands = [isl for isl in islands if not isl.get("perimeter")]

    def perimeter_bounds(isl):
        xs, ys = [], []
        for c in isl["cells"]:
            if "angle" in c:
                a = math.radians(c["angle"])
                ca, sa = math.cos(a), math.sin(a)
                pts = [
                    (c["ox"] + x * ca - y * sa, c["oy"] + x * sa + y * ca)
                    for x, y in ((0, 0), (c["cw"], 0), (c["cw"], c["ch"]), (0, c["ch"]))
                ]
            else:
                pts = [
                    (c["x"], c["y"]),
                    (c["x"] + c["w"], c["y"]),
                    (c["x"] + c["w"], c["y"] + c["h"]),
                    (c["x"], c["y"] + c["h"]),
                ]
            xs.extend(p[0] for p in pts)
            ys.extend(p[1] for p in pts)
        return min(xs), min(ys), max(xs), max(ys)

    # One number size per page so small perimeter cells and standard cells match.
    width_caps, height_caps, std_sizes = [], [], []
    for isl in islands:
        if isl.get("perimeter"):
            for c in isl["cells"]:
                sw = (c["cw"] if "angle" in c else c["w"]) - CELL_GAP
                sh = (c["ch"] if "angle" in c else c["h"]) - CELL_GAP
                width_caps.append(sw / (DIGIT_ADVANCE * len(str(c["num"]))) * 0.96)
                height_caps.append(sh / 0.78)
            continue
        row_i = 0
        for b in isl["blocks"]:
            rb = b["R"]
            cw = (b["x1"] - b["x0"]) / 2
            rh = (b["y1"] - b["y0"]) / rb
            std_sizes.append(min(cw * 0.62, rh * 0.78))
            for r, row in enumerate(b["rows"]):
                g = row_i + r
                if row["wall"]:
                    wx0, wx1 = row["wall"]
                    slots = ((b["x0"], wx0), (wx1, b["x1"]))
                else:
                    mid = b["x0"] + cw
                    slots = ((b["x0"], mid), (mid, b["x1"]))
                for side, (sx0, sx1) in enumerate(slots):
                    num = (isl["R"] + 1 + g) if side == 0 else (isl["R"] - g)
                    sw = sx1 - sx0 - CELL_GAP
                    sh = row["y1"] - row["y0"] - CELL_GAP
                    width_caps.append(sw / (DIGIT_ADVANCE * len(str(num))) * 0.96)
                    height_caps.append(sh / 0.78)
            row_i += rb
    cell_fs = min(width_caps + height_caps + std_sizes)
    label_fs = PAGE_LABEL_FS[page_meta["name"]]

    halls = []
    for isl in std_islands:
        if isl["hall"] not in halls:
            halls.append(isl["hall"])
    boxes = []
    for hall in halls:
        members = [i for i in std_islands if i["hall"] == hall]
        perims = [i for i in islands if i.get("perimeter") and i["hall"] == hall]
        minx = min(min(b["x0"] for b in i["blocks"]) for i in members)
        maxx = max(max(b["x1"] for b in i["blocks"]) for i in members)
        miny = min(min(b["y0"] for b in i["blocks"]) for i in members)
        maxy = max(max(b["y1"] for b in i["blocks"]) for i in members)
        if perims:
            for p in perims:
                px0, py0, px1, py1 = perimeter_bounds(p)
                minx, maxx = min(minx, px0), max(maxx, px1)
                miny, maxy = min(miny, py0), max(maxy, py1)
        boxes.append({
            "hall": hall, "x0": minx - 7, "x1": maxx + 7, "y0": miny - 7, "y1": maxy + 7,
            "style": HALL_STYLES.get(hall, DEFAULT_HALL_STYLE),
        })
    outer = None
    if any(i.get("perimeter") and i["hall"] not in halls for i in islands):
        allx0 = min(min(b["x0"] for b in i["blocks"]) for i in std_islands)
        allx1 = max(max(b["x1"] for b in i["blocks"]) for i in std_islands)
        ally0 = min(min(b["y0"] for b in i["blocks"]) for i in std_islands)
        ally1 = max(max(b["y1"] for b in i["blocks"]) for i in std_islands)
        for p in (i for i in islands if i.get("perimeter")):
            px0, py0, px1, py1 = perimeter_bounds(p)
            allx0, allx1 = min(allx0, px0), max(allx1, px1)
            ally0, ally1 = min(ally0, py0), max(ally1, py1)
        outer = {"x0": allx0 - 7, "x1": allx1 + 7, "y0": ally0 - 7, "y1": ally1 + 7}
    all_boxes = boxes + ([outer] if outer else [])
    left = min(b["x0"] for b in all_boxes)
    right = max(b["x1"] for b in all_boxes)
    dx = (W - (right - left)) / 2 - left
    top_box = min(b["y0"] for b in all_boxes)
    bottom_box = max(b["y1"] for b in all_boxes)
    # Keep room for hall titles above the cards (baseline y0-8, size 20).
    dy = max(0.0, 100.0 - top_box)
    assert bottom_box + dy <= H, (bottom_box, dy, H)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {f(W)} {f(H)}" width="{f(W)}" height="{f(H)}" class="c109-map" role="img" aria-label="C109 {escape(page_meta["title"])} 配置図">',
        "<defs><style>",
        ".c109-cell{fill:#ffffff;stroke:#d4d1cb;stroke-width:.32}",
        ".c109-num{font-family:ui-sans-serif,system-ui,-apple-system,'Segoe UI','Hiragino Sans','Noto Sans JP',sans-serif;font-weight:600;fill:#1a1a1a;text-anchor:middle;pointer-events:none}",
        ".c109-island-label text{font-family:ui-sans-serif,system-ui,-apple-system,'Segoe UI','Hiragino Sans','Noto Sans JP',sans-serif;font-weight:700;fill:#5d5b54;fill-opacity:.38;text-anchor:middle;pointer-events:none}",
        ".c109-hall-title{font-family:ui-sans-serif,system-ui,-apple-system,'Segoe UI','Hiragino Sans','Noto Sans JP',sans-serif;font-weight:700;letter-spacing:.04em}",
        ".c109-header-title{font-family:ui-sans-serif,system-ui,-apple-system,'Segoe UI','Hiragino Sans','Noto Sans JP',sans-serif;font-weight:700;fill:#1a1a1a}",
        ".c109-header-sub{font-family:ui-sans-serif,system-ui,-apple-system,'Segoe UI','Hiragino Sans','Noto Sans JP',sans-serif;fill:#6b6963}",
        "</style></defs>",
        f'<rect x="0" y="0" width="{f(W)}" height="{f(H)}" fill="#f6f5f4"/>',
        f'<text class="c109-header-title" x="60" y="48" font-size="26">C109 配置図 / {escape(page_meta["title"])}</text>',
        '<text class="c109-header-sub" x="60" y="68" font-size="11">公式PDFの幾何情報から自動再構築（自前デザイン・配色/フォント/装飾は不使用）</text>',
    ]
    if abs(dx) > 0.05 or abs(dy) > 0.05:
        parts.append(f'<g class="c109-map-content" transform="translate({f(dx)} {f(dy)})">')
    else:
        parts.append('<g class="c109-map-content">')
    if outer:
        parts.append('<g class="c109-map-frame">')
        parts.append(
            f'<rect x="{f(outer["x0"])}" y="{f(outer["y0"])}" width="{f(outer["x1"] - outer["x0"])}" height="{f(outer["y1"] - outer["y0"])}" rx="8" fill="#ffffff" stroke="#e5e3df" stroke-width=".7"/>'
        )
        parts.append("</g>")
    # hall cards
    for box in boxes:
        hall, x0, y0, x1, y1, style = box["hall"], box["x0"], box["y0"], box["x1"], box["y1"], box["style"]
        parts.append(f'<g class="c109-hall" data-hall="{escape(hall)}">')
        parts.append(f'<rect x="{f(x0)}" y="{f(y0)}" width="{f(x1 - x0)}" height="{f(y1 - y0)}" rx="8" fill="{style["fill"]}" stroke="{style["stroke"]}" stroke-width=".7"/>')
        title_y = (outer["y0"] if outer else y0) - 8
        parts.append(f'<text class="c109-hall-title" x="{f(x0)}" y="{f(title_y)}" font-size="20" fill="{style["ink"]}">{escape(hall)}</text>')
        parts.append("</g>")
    # islands: cells, then translucent labels, then numbers
    gap = CELL_GAP
    for isl in islands:
        label = isl["label"]
        hall = isl["hall"]
        if isl.get("perimeter"):
            parts.append(
                f'<g class="c109-island" data-hall="{escape(hall)}" data-island="{escape(label)}" data-kind="perimeter">'
            )
            cell_parts, label_parts, num_parts = [], [], []
            for c in isl["cells"]:
                num = c["num"]
                cid = f'{prefix}-{label}-{num}'
                if "angle" in c:
                    cw, ch = c["cw"], c["ch"]
                    tr = f'translate({f(c["ox"])} {f(c["oy"])}) rotate({f(c["angle"])})'
                    cell_parts.append(f'<g transform="{tr}">')
                    cell_parts.append(
                        f'<rect class="c109-cell" x="{f(gap / 2)}" y="{f(gap / 2)}" width="{f(cw - gap)}" height="{f(ch - gap)}" rx=".7" data-circle="{escape(cid)}" data-island="{escape(label)}" data-hall="{escape(hall)}"/>'
                    )
                    cell_parts.append("</g>")
                    num_parts.append(f'<g transform="{tr}">')
                    num_parts.append(
                        f'<text class="c109-num" x="{f(cw / 2)}" y="{f(ch / 2 + cell_fs * 0.35)}" font-size="{f(cell_fs)}" pointer-events="none">{num}</text>'
                    )
                    num_parts.append("</g>")
                else:
                    x, y, w, h = c["x"], c["y"], c["w"], c["h"]
                    cell_parts.append(
                        f'<rect class="c109-cell" x="{f(x + gap / 2)}" y="{f(y + gap / 2)}" width="{f(w - gap)}" height="{f(h - gap)}" rx=".7" data-circle="{escape(cid)}" data-island="{escape(label)}" data-hall="{escape(hall)}"/>'
                    )
                    num_parts.append(
                        f'<text class="c109-num" x="{f(x + w / 2)}" y="{f(y + h / 2 + cell_fs * 0.35)}" font-size="{f(cell_fs)}" pointer-events="none">{num}</text>'
                    )
            for lx, ly in isl["labels"]:
                label_parts.append(
                    f'<g class="c109-island-label"><text x="{f(lx)}" y="{f(ly + label_fs * 0.36)}" font-size="{f(label_fs)}">{escape(label)}</text></g>'
                )
            parts.extend(cell_parts)
            parts.extend(label_parts)
            parts.extend(num_parts)
            parts.append("</g>")
            continue
        R = isl["R"]
        parts.append(f'<g class="c109-island" data-hall="{escape(hall)}" data-island="{escape(label)}">')
        cell_parts, num_parts = [], []
        row_i = 0
        for b in isl["blocks"]:
            bx0, by0, bx1, by1 = b["x0"], b["y0"], b["x1"], b["y1"]
            rb = b["R"]
            cw = (bx1 - bx0) / 2
            for r, row in enumerate(b["rows"]):
                g = row_i + r
                ry0, ry1 = row["y0"], row["y1"]
                if row["wall"]:
                    wx0, wx1 = row["wall"]
                    slots = ((bx0, wx0), (wx1, bx1))
                else:
                    mid = bx0 + cw
                    slots = ((bx0, mid), (mid, bx1))
                for side, (sx0, sx1) in enumerate(slots):
                    num = (R + 1 + g) if side == 0 else (R - g)
                    cid = f'{prefix}-{label}-{num}'
                    cy = ry0 + (ry1 - ry0) / 2
                    cx = (sx0 + sx1) / 2
                    cell_parts.append(
                        f'<rect class="c109-cell" x="{f(sx0 + gap / 2)}" y="{f(ry0 + gap / 2)}" width="{f(sx1 - sx0 - gap)}" height="{f(ry1 - ry0 - gap)}" rx=".7" data-circle="{escape(cid)}" data-island="{escape(label)}" data-hall="{escape(hall)}"/>'
                    )
                    num_parts.append(
                        f'<text class="c109-num" x="{f(cx)}" y="{f(cy + cell_fs * 0.35)}" font-size="{f(cell_fs)}" pointer-events="none">{num}</text>'
                    )
            row_i += rb
        lx, ly = isl["cx"], isl["label_y"]
        parts.extend(cell_parts)
        parts.append(
            f'<g class="c109-island-label"><text x="{f(lx)}" y="{f(ly + label_fs * 0.36)}" font-size="{f(label_fs)}">{escape(label)}</text></g>'
        )
        parts.extend(num_parts)
        parts.append("</g>")
    parts.append("</g>")
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: generate_c109_svg.py /path/to/C109Map_all_B4.pdf")
    pdf_path = sys.argv[1]
    OUT.mkdir(parents=True, exist_ok=True)
    t_all = time.perf_counter()
    t_open = time.perf_counter()
    doc = fitz.open(pdf_path)
    pdf_open_s = time.perf_counter() - t_open
    pages_stats = []
    for pno, meta in enumerate(PAGES):
        t0 = time.perf_counter()
        pg = doc[pno]
        d0 = time.perf_counter()
        drawings = pg.get_drawings()
        drawings_s = time.perf_counter() - d0
        g0 = time.perf_counter()
        blocks, islands = build_islands(drawings, pno)
        geometry_s = time.perf_counter() - g0
        cells = sum(len(isl["cells"]) if isl.get("perimeter") else 2 * isl["R"] for isl in islands)
        assert len(islands) == meta["islands"], (meta["name"], len(islands))
        assert cells == meta["cells"], (meta["name"], cells)
        ids = []
        for isl in islands:
            if isl.get("perimeter"):
                for c in isl["cells"]:
                    ids.append(f'{meta["prefix"]}-{isl["label"]}-{c["num"]}')
            else:
                for n in range(1, 2 * isl["R"] + 1):
                    ids.append(f'{meta["prefix"]}-{isl["label"]}-{n}')
        assert len(ids) == len(set(ids)), f'duplicate circle ids on {meta["name"]}'
        r0 = time.perf_counter()
        svg = render_svg(meta, pg.rect, islands)
        render_s = time.perf_counter() - r0
        out_path = OUT / f'{meta["name"]}.svg'
        w0 = time.perf_counter()
        out_path.write_text(svg, encoding="utf-8")
        write_s = time.perf_counter() - w0
        total_s = time.perf_counter() - t0
        st = {
            "name": meta["name"],
            "title": meta["title"],
            "cells": cells,
            "islands": len(islands),
            "blocks": len(blocks),
            "halls": sorted({isl["hall"] for isl in islands}),
            "regions": [
                (
                    {"hall": isl["hall"], "island": isl["label"], "cells": len(isl["cells"]), "perimeter": True}
                    if isl.get("perimeter")
                    else {"hall": isl["hall"], "island": isl["label"], "rows": isl["R"], "cells": 2 * isl["R"]}
                )
                for isl in islands
            ],
            "bytes": out_path.stat().st_size,
            "svg": out_path.name,
            "drawings_s": round(drawings_s, 4),
            "geometry_s": round(geometry_s, 4),
            "render_s": round(render_s, 4),
            "write_s": round(write_s, 4),
            "total_s": round(total_s, 4),
        }
        pages_stats.append(st)
        print(
            f'{meta["name"]}: cells={cells} islands={len(islands)} blocks={len(blocks)} bytes={st["bytes"]} '
            f'drawings={drawings_s:.3f}s geometry={geometry_s:.3f}s render={render_s:.3f}s write={write_s:.3f}s total={total_s:.3f}s'
        )
    total_s = time.perf_counter() - t_all
    stats = {
        "source": Path(pdf_path).name,
        "method": "geometry reconstruction + own clean design",
        "pdf_open_s": round(pdf_open_s, 4),
        "total_s": round(total_s, 4),
        "total_cells": sum(p["cells"] for p in pages_stats),
        "total_islands": sum(p["islands"] for p in pages_stats),
        "pages": pages_stats,
    }
    (BASE / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f'TOTAL: cells={stats["total_cells"]} islands={stats["total_islands"]} time={total_s:.3f}s')


if __name__ == "__main__":
    main()
