#!/usr/bin/env python3
"""Rebuild C109 hall maps as clean SVG from the geometry in the official PDF.

Usage: python3 generate_c109_svg.py /path/to/C109Map_all_B4.pdf
Only geometry (block rectangles and separator lines) is read; no colours, fonts or
artwork from the PDF are reused. Outputs svg/{east123,east7,west12,south12}.svg and
stats.json next to this script."""
import json
import sys
import time
from pathlib import Path
from xml.sax.saxutils import escape

import pymupdf as fitz

BASE = Path(__file__).resolve().parent
OUT = BASE / "svg"

PAGES = [
    {"name": "east123", "title": "東1・東2・東3", "prefix": "東1-3", "cells": 2096, "islands": 36},
    {"name": "east7", "title": "東7", "prefix": "東7", "cells": 966, "islands": 22},
    {"name": "west12", "title": "西1・西2", "prefix": "西1-2", "cells": 1368, "islands": 32},
    {"name": "south12", "title": "南1・南2", "prefix": "南1-2", "cells": 846, "islands": 19},
]

P1_LABELS = list("ユヤモメムミマホヘフヒハノネヌニナトテツチタソセ") + list("スシサコケクキカオエウイ")
P1_HALLS = [(0, 11, "東3"), (11, 24, "東2"), (24, 36, "東1")]
P2_UPPER = list("MLKJIHGFEDCB")
P2_LOWER = list("WVUTSRQPON")
P3_LEFT_UPPER = list("ふひはのねめになとてつ")
P3_RIGHT_UPPER = list("ちたそせすしさこけくき")
P3_LEFT_LOWER = list("むみまほへ")
P3_RIGHT_LOWER = list("かおえうい")
P4_LABELS = list("tsrqponmlkjihgfedcb")
HALL_TINTS = ["#f1f6fb", "#f8f3ea", "#eef6f0"]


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


def row_count(block, drawings):
    x0, y0, x1, y1 = block["x0"], block["y0"], block["x1"], block["y1"]
    bw = x1 - x0
    ys = []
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
            ys.append(cy)
    ys.sort()
    uniq = []
    for v in ys:
        if not uniq or v - uniq[-1] > 0.8:
            uniq.append(v)
    return len(uniq) + 1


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


def build_islands(drawings, pno):
    blocks = find_blocks(drawings, pno)
    for b in blocks:
        b["R"] = row_count(b, drawings)
    blocks = dedupe_blocks(blocks)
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
    return blocks, islands


def render_svg(page_meta, page_rect, islands):
    W, H = page_rect.width, page_rect.height
    prefix = page_meta["prefix"]
    halls = []
    for isl in islands:
        if isl["hall"] not in halls:
            halls.append(isl["hall"])
    boxes = []
    for hi, hall in enumerate(halls):
        members = [i for i in islands if i["hall"] == hall]
        minx = min(min(b["x0"] for b in i["blocks"]) for i in members)
        maxx = max(max(b["x1"] for b in i["blocks"]) for i in members)
        miny = min(min(b["y0"] for b in i["blocks"]) for i in members)
        maxy = max(max(b["y1"] for b in i["blocks"]) for i in members)
        boxes.append({"hall": hall, "x0": minx - 7, "x1": maxx + 7, "y0": miny - 30, "y1": maxy + 7, "tint": HALL_TINTS[hi % len(HALL_TINTS)]})
    left = min(b["x0"] for b in boxes)
    right = max(b["x1"] for b in boxes)
    dx = (W - (right - left)) / 2 - left
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {f(W)} {f(H)}" width="{f(W)}" height="{f(H)}" class="c109-map" role="img" aria-label="C109 {escape(page_meta["title"])} 配置図">',
        "<defs><style>",
        ".c109-cell{fill:#ffffff;stroke:#b7c2cd;stroke-width:.32}",
        ".c109-num{font-family:ui-sans-serif,system-ui,-apple-system,'Segoe UI',sans-serif;font-weight:600;fill:#24323f;text-anchor:middle;pointer-events:none}",
        ".c109-island-label text{font-family:ui-sans-serif,system-ui,-apple-system,'Segoe UI',sans-serif;font-weight:700;fill:#23405f;text-anchor:middle;pointer-events:none}",
        ".c109-hall-title{font-family:ui-sans-serif,system-ui,-apple-system,'Segoe UI',sans-serif;font-weight:800;fill:#1c3552;letter-spacing:.04em}",
        ".c109-header-title{font-family:ui-sans-serif,system-ui,-apple-system,'Segoe UI',sans-serif;font-weight:800;fill:#1c3552}",
        ".c109-header-sub{font-family:ui-sans-serif,system-ui,-apple-system,'Segoe UI',sans-serif;fill:#66788a}",
        "</style></defs>",
        f'<rect x="0" y="0" width="{f(W)}" height="{f(H)}" fill="#f7f5f0"/>',
        f'<text class="c109-header-title" x="60" y="48" font-size="26">C109 配置図 / {escape(page_meta["title"])}</text>',
        '<text class="c109-header-sub" x="60" y="68" font-size="11">公式PDFの幾何情報から自動再構築（自前デザイン・配色/フォント/装飾は不使用）</text>',
    ]
    if abs(dx) > 0.05:
        parts.append(f'<g class="c109-map-content" transform="translate({f(dx)} 0)">')
    else:
        parts.append('<g class="c109-map-content">')
    # hall cards
    for box in boxes:
        hall, x0, y0, x1, y1, tint = box["hall"], box["x0"], box["y0"], box["x1"], box["y1"], box["tint"]
        parts.append(f'<g class="c109-hall" data-hall="{escape(hall)}">')
        parts.append(f'<rect x="{f(x0)}" y="{f(y0)}" width="{f(x1 - x0)}" height="{f(y1 - y0)}" rx="8" fill="{tint}" stroke="#c9d3dd" stroke-width=".7"/>')
        parts.append(f'<text class="c109-hall-title" x="{f(x0 + 11)}" y="{f(y0 + 22)}" font-size="21">{escape(hall)}</text>')
        parts.append("</g>")
    # islands
    for isl in islands:
        label = isl["label"]
        hall = isl["hall"]
        R = isl["R"]
        fs = isl["font"]
        parts.append(f'<g class="c109-island" data-hall="{escape(hall)}" data-island="{escape(label)}">')
        row_i = 0
        for b in isl["blocks"]:
            bx0, by0, bx1, by1 = b["x0"], b["y0"], b["x1"], b["y1"]
            rb = b["R"]
            cw = (bx1 - bx0) / 2
            rh = (by1 - by0) / rb
            nfs = min(cw * 0.62, rh * 0.78)
            nfs = max(3.2, nfs)
            gap = 0.22
            for r in range(rb):
                g = row_i + r
                ytop = by0 + r * rh
                for side in (0, 1):
                    xleft = bx0 + side * cw
                    num = (R + 1 + g) if side == 0 else (R - g)
                    cid = f'{prefix}-{label}-{num}'
                    cy = ytop + rh / 2
                    cx = xleft + cw / 2
                    parts.append(
                        f'<rect class="c109-cell" x="{f(xleft + gap / 2)}" y="{f(ytop + gap / 2)}" width="{f(cw - gap)}" height="{f(rh - gap)}" rx=".7" data-circle="{escape(cid)}" data-island="{escape(label)}" data-hall="{escape(hall)}"/>'
                    )
                    parts.append(
                        f'<text class="c109-num" x="{f(cx)}" y="{f(cy + nfs * 0.35)}" font-size="{f(nfs)}" pointer-events="none">{num}</text>'
                    )
            row_i += rb
        # island label pill in the widest gap
        lx, ly = isl["cx"], isl["label_y"]
        pw, ph = 17.0, fs + 4.0
        parts.append(f'<g class="c109-island-label">')
        parts.append(f'<rect x="{f(lx - pw / 2)}" y="{f(ly - ph / 2)}" width="{f(pw)}" height="{f(ph)}" rx="4" fill="#ffffff" stroke="#c3ccd6" stroke-width=".5"/>')
        parts.append(f'<text x="{f(lx)}" y="{f(ly + fs * 0.36)}" font-size="{f(fs)}">{escape(label)}</text>')
        parts.append("</g>")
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
        cells = sum(2 * isl["R"] for isl in islands)
        assert len(islands) == meta["islands"], (meta["name"], len(islands))
        assert cells == meta["cells"], (meta["name"], cells)
        ids = []
        for isl in islands:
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
                {"hall": isl["hall"], "island": isl["label"], "rows": isl["R"], "cells": 2 * isl["R"]}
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
