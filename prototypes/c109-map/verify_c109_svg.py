#!/usr/bin/env python3
"""Verify generated C109 SVG files: structure, coverage, numbering, IDs."""
import math
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent
SVG_DIR = BASE / "svg"
NS = "{http://www.w3.org/2000/svg}"

PAGES = [
    ("east123", "東1-3", 37, 2187, {"東1", "東2", "東3"}, {"ア": set(range(1, 96)) - {89, 90, 91, 92}}),
    ("east7", "東7", 23, 1014, {"東7"}, {"A": set(range(1, 49))}),
    (
        "west12",
        "西1-2",
        34,
        1500,
        {"西1", "西2"},
        {
            "め": set(range(1, 62)) | set(range(66, 74)),
            "あ": set(range(1, 16)) | set(range(22, 62)) | set(range(66, 74)),
        },
    ),
    ("south12", "南1-2", 20, 900, {"南1", "南2"}, {"a": set(range(1, 55))}),
]


def check_page(name, prefix, exp_islands, exp_cells, exp_halls, exp_perim):
    path = SVG_DIR / f"{name}.svg"
    text = path.read_text(encoding="utf-8")
    for bad in ("<image", "xlink:href", "href=\"http", "url(http", "@import", "<script"):
        assert bad not in text, f"{name}: unexpected external/script token {bad}"
    root = ET.fromstring(text)
    assert root.tag == NS + "svg", f"{name}: bad root tag {root.tag}"
    viewbox = [float(v) for v in root.attrib["viewBox"].split()]
    assert viewbox[:2] == [0, 0] and viewbox[2] > 400 and viewbox[3] > 200, f"{name}: odd viewBox {viewbox}"
    assert not [c for c in root if c.tag == NS + "rect"], f"{name}: full-page background rect remains"
    assert "c109-header" not in text and "C109 配置図 /" not in text, f"{name}: header remains"
    num_sizes = {t.attrib.get("font-size") for t in root.findall(f".//{NS}text[@class='c109-num']")}
    assert len(num_sizes) == 1 and None not in num_sizes, f"{name}: mixed cell font sizes {num_sizes}"
    islands = root.findall(f".//{NS}g[@class='c109-island']")
    assert len(islands) == exp_islands, f"{name}: islands {len(islands)} != {exp_islands}"
    perim_groups = [g for g in islands if g.attrib.get("data-kind") == "perimeter"]
    std_groups = [g for g in islands if g.attrib.get("data-kind") != "perimeter"]
    assert len(perim_groups) == len(exp_perim), f"{name}: perimeter islands {len(perim_groups)} != {len(exp_perim)}"
    assert len(std_groups) == exp_islands - len(exp_perim), f"{name}: standard islands {len(std_groups)}"
    halls = {g.attrib["data-hall"] for g in std_groups}
    assert halls == exp_halls, f"{name}: halls {halls} != {exp_halls}"
    all_ids = []
    checked_rows = 0
    has_wall = name != "east123"
    for g in std_groups:
        label = g.attrib["data-island"]
        hall = g.attrib["data-hall"]
        cells = g.findall(f".//{NS}rect[@class='c109-cell']")
        nums = g.findall(f".//{NS}text[@class='c109-num']")
        assert cells and len(cells) % 2 == 0, f"{name}/{label}: cell count {len(cells)}"
        R = len(cells) // 2
        assert len(nums) == 2 * R, f"{name}/{label}: text count {len(nums)} != {2 * R}"
        texts = {int(t.text): t for t in nums}
        assert set(texts) == set(range(1, 2 * R + 1)), f"{name}/{label}: number set incomplete"
        rows = defaultdict(list)
        row_geoms = defaultdict(list)
        for rect in cells:
            cid = rect.attrib.get("data-circle")
            assert cid and rect.attrib.get("data-island") == label and rect.attrib.get("data-hall") == hall
            assert cid.startswith(f"{prefix}-{label}-"), f"{name}: bad circle id {cid}"
            num = int(cid.rsplit("-", 1)[1])
            assert 1 <= num <= 2 * R, f"{name}: out of range {cid}"
            all_ids.append(cid)
            x, y = float(rect.attrib["x"]), float(rect.attrib["y"])
            w, h = float(rect.attrib["width"]), float(rect.attrib["height"])
            assert w > 0 and h > 0, f"{cid}: bad rect size"
            t = texts[num]
            tx, ty = float(t.attrib["x"]), float(t.attrib["y"])
            assert x <= tx <= x + w and y <= ty <= y + h + h * 0.15, f"{cid}: label outside cell"
            rows[round(y + h / 2, 1)].append((x, num))
            row_geoms[round(y + h / 2, 1)].append((x, y, w, h, num))
        assert len(rows) == R, f"{name}/{label}: row buckets {len(rows)} != {R}"
        for i, key in enumerate(sorted(rows)):
            row = sorted(rows[key])
            assert len(row) == 2, f"{name}/{label}: row {i} has {len(row)} cells"
            assert row[0][1] == R + 1 + i and row[1][1] == R - i, (
                f"{name}/{label}: row {i} numbering {row} expected {(R + 1 + i, R - i)}"
            )
            checked_rows += 1
        geoms = []
        for key in sorted(row_geoms):
            row = sorted(row_geoms[key])
            ytop = min(r[1] for r in row)
            ybot = max(r[1] + r[3] for r in row)
            hgap = row[1][0] - (row[0][0] + row[0][2])
            geoms.append((ytop, ybot, hgap))
        gaps = [geoms[i + 1][0] - geoms[i][1] for i in range(len(geoms) - 1)]
        assert gaps[0] >= 0.9 and gaps[-1] >= 0.9, f"{name}/{label}: missing thick horizontal separation {gaps}"
        assert len([g for g in gaps if g >= 0.9]) >= 2, f"{name}/{label}: too few thick separators {gaps}"
        assert all(g <= 0.4 or g >= 0.9 for g in gaps), f"{name}/{label}: ambiguous row gap {gaps}"
        # rows adjacent to a wide >4 gap are block edges (their wall is absent); other interior rows carry the wall
        block_start = 0
        for i in range(R):
            block_edge = i == block_start or i == R - 1 or (i + 1 < R and gaps[i] > 4.0)
            hgap = geoms[i][2]
            if has_wall and not block_edge:
                assert hgap >= 1.0, f"{name}/{label}: missing thick vertical separation on row {i} ({hgap})"
            else:
                assert abs(hgap - 0.22) <= 0.05, f"{name}/{label}: unexpected column gap on row {i} ({hgap})"
            if i + 1 < R and gaps[i] > 4.0:
                block_start = i + 1
    seen_perim = set()
    for g in perim_groups:
        label = g.attrib["data-island"]
        hall = g.attrib["data-hall"]
        assert label in exp_perim, f"{name}: unexpected perimeter island {label}"
        assert label not in seen_perim, f"{name}: duplicate perimeter island {label}"
        seen_perim.add(label)
        expected = exp_perim[label]
        cells = g.findall(f".//{NS}rect[@class='c109-cell']")
        nums = g.findall(f".//{NS}text[@class='c109-num']")
        assert len(cells) == len(nums) == len(expected), (
            f"{name}/{label}: perimeter cells {len(cells)} nums {len(nums)} expected {len(expected)}"
        )
        got = set()
        for rect, t in zip(cells, nums):
            cid = rect.attrib.get("data-circle")
            assert cid and rect.attrib.get("data-island") == label and rect.attrib.get("data-hall") == hall
            assert cid.startswith(f"{prefix}-{label}-"), f"{name}: bad circle id {cid}"
            num = int(cid.rsplit("-", 1)[1])
            assert num in expected, f"{name}: unexpected perimeter number {cid}"
            assert int(t.text) == num, f"{name}/{label}: text {t.text} != circle {cid}"
            assert num not in got, f"{name}: duplicate perimeter circle {cid}"
            got.add(num)
            all_ids.append(cid)
            x, y = float(rect.attrib["x"]), float(rect.attrib["y"])
            w, h = float(rect.attrib["width"]), float(rect.attrib["height"])
            assert w > 0 and h > 0, f"{cid}: bad rect size"
            tx, ty = float(t.attrib["x"]), float(t.attrib["y"])
            assert x <= tx <= x + w and y <= ty <= y + h + h * 0.15, f"{cid}: label outside cell"
        assert got == expected, f"{name}/{label}: perimeter number set incomplete"
    # every island must sit inside its hall card, or inside the outer frame for a page-wide perimeter island
    content = root.find(f".//{NS}g[@class='c109-map-content']")
    m = re.search(r"translate\(([-0-9.]+)[ ,]+([-0-9.]+)\)", content.attrib.get("transform", ""))
    cx, cy = (float(m.group(1)), float(m.group(2))) if m else (0.0, 0.0)

    def shifted(rect):
        x, y = float(rect.attrib["x"]), float(rect.attrib["y"])
        w, h = float(rect.attrib["width"]), float(rect.attrib["height"])
        return (x + cx, y + cy, x + w + cx, y + h + cy)

    hall_boxes = {}
    for g in root.findall(f".//{NS}g[@class='c109-hall']"):
        hall_boxes[g.attrib["data-hall"]] = shifted(g.find(NS + "rect"))
    outer_rect = root.find(f".//{NS}g[@class='c109-map-frame']/{NS}rect")
    outer_box = shifted(outer_rect) if outer_rect is not None else None
    vw, vh = viewbox[2], viewbox[3]
    for box in list(hall_boxes.values()) + ([outer_box] if outer_box else []):
        assert box[0] >= -0.05 and box[1] >= -0.05 and box[2] <= vw + 0.05 and box[3] <= vh + 0.05, (
            f"{name}: content box {box} outside viewBox {viewbox}"
        )
    for t in root.findall(f".//{NS}text[@class='c109-hall-title']"):
        tx, ty = float(t.attrib["x"]) + cx, float(t.attrib["y"]) + cy
        tw = 20 * len(t.text or "") * 1.05
        assert tx >= -0.05 and tx + tw <= vw + 0.05, f"{name}: hall title outside viewBox: {t.text}"
        assert ty - 22.0 >= -0.05, f"{name}: hall title above viewBox: {t.text}"

    def inside(box, pts, what):
        eps = 0.05
        assert box is not None, f"{name}: no frame for {what}"
        assert min(p[0] for p in pts) >= box[0] - eps and max(p[0] for p in pts) <= box[2] + eps, f"{name}: {what} outside frame horizontally"
        assert min(p[1] for p in pts) >= box[1] - eps and max(p[1] for p in pts) <= box[3] + eps, f"{name}: {what} outside frame vertically"

    def corners(rect):
        x0, y0, x1, y1 = shifted(rect)
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]

    for g in std_groups:
        box = hall_boxes[g.attrib["data-hall"]]
        for rect in g.findall(f".//{NS}rect[@class='c109-cell']"):
            inside(box, corners(rect), f"{g.attrib['data-island']}/{rect.attrib.get('data-circle')}")
    for g in perim_groups:
        hall = g.attrib["data-hall"]
        box = hall_boxes.get(hall) or outer_box
        for child in g:
            if child.tag == NS + "rect" and child.attrib.get("class") == "c109-cell":
                inside(box, corners(child), child.attrib.get("data-circle", hall))
            elif child.tag == NS + "g":
                rect = child.find(NS + "rect")
                if rect is None or rect.attrib.get("class") != "c109-cell":
                    continue
                tr = child.attrib.get("transform", "")
                x, y = float(rect.attrib["x"]), float(rect.attrib["y"])
                w, h = float(rect.attrib["width"]), float(rect.attrib["height"])
                pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
                mr = re.search(r"rotate\(([-0-9.]+)\)", tr)
                if mr:
                    a = math.radians(float(mr.group(1)))
                    ca, sa = math.cos(a), math.sin(a)
                    pts = [(px * ca - py * sa, px * sa + py * ca) for px, py in pts]
                mt = re.search(r"translate\(([-0-9.]+)[ ,]+([-0-9.]+)\)", tr)
                if mt:
                    tx, ty = float(mt.group(1)), float(mt.group(2))
                    pts = [(px + tx, py + ty) for px, py in pts]
                pts = [(px + cx, py + cy) for px, py in pts]
                inside(box, pts, rect.attrib.get("data-circle", hall))
    assert len(all_ids) == exp_cells, f"{name}: cells {len(all_ids)} != {exp_cells}"
    assert len(set(all_ids)) == exp_cells, f"{name}: duplicate circle ids"
    print(
        f"{name}: PASS cells={len(all_ids)} islands={len(islands)} (std={len(std_groups)}, perim={len(perim_groups)}) "
        f"unique_ids={len(set(all_ids))} rows={checked_rows} halls={','.join(sorted(halls))} bytes={path.stat().st_size}"
    )


def check_overview():
    path = SVG_DIR / "overview.svg"
    text = path.read_text(encoding="utf-8")
    for bad in ("<image", "xlink:href", "href=\"http", "url(http", "@import", "<script"):
        assert bad not in text, f"overview: unexpected external/script token {bad}"
    root = ET.fromstring(text)
    assert root.tag == NS + "svg", f"overview: bad root tag {root.tag}"
    viewbox = [float(v) for v in root.attrib["viewBox"].split()]
    assert viewbox[:2] == [0, 0] and viewbox[2] > 1500 and viewbox[3] > 800, f"overview: odd viewBox {viewbox}"
    expected = {p[0]: (p[2], p[3]) for p in PAGES}
    areas = root.findall(f".//{NS}g[@class='c109-area']")
    assert sorted(g.attrib.get("data-area", "") for g in areas) == sorted(expected), "overview: area list"
    total_cells = total_islands = 0
    all_ids = []
    halls = set()
    for g in areas:
        name = g.attrib["data-area"]
        exp_islands, exp_cells = expected[name]
        cells = g.findall(f".//{NS}rect[@class='c109-cell']")
        islands = g.findall(f".//{NS}g[@class='c109-island']")
        assert len(cells) == exp_cells, f"overview/{name}: cells {len(cells)} != {exp_cells}"
        assert len(islands) == exp_islands, f"overview/{name}: islands {len(islands)} != {exp_islands}"
        assert re.search(r"scale\([-0-9.]+\)", g.attrib.get("transform", "")), f"overview/{name}: missing scale"
        ids = [r.attrib.get("data-circle") for r in cells]
        assert all(ids) and len(ids) == len(set(ids)), f"overview/{name}: bad circle ids"
        total_cells += len(cells)
        total_islands += len(islands)
        all_ids.extend(ids)
        halls.update(island.attrib["data-hall"] for island in islands if island.attrib.get("data-kind") != "perimeter")
    ids = [e.attrib["id"] for e in root.iter() if "id" in e.attrib]
    assert len(ids) == len(set(ids)), "overview: duplicate XML ids"
    assert total_cells == sum(p[3] for p in PAGES), f"overview: cells {total_cells}"
    assert total_islands == sum(p[2] for p in PAGES), f"overview: islands {total_islands}"
    assert len(all_ids) == len(set(all_ids)) == total_cells, "overview: duplicate circle ids"
    exp_halls = set().union(*(p[4] for p in PAGES))
    assert halls == exp_halls, f"overview: halls {halls} != {exp_halls}"
    print(
        f"overview: PASS areas={len(areas)} cells={total_cells} islands={total_islands} "
        f"halls={','.join(sorted(halls))} bytes={path.stat().st_size}"
    )


def main():
    failed = False
    for page in PAGES:
        try:
            check_page(*page)
        except Exception as e:
            failed = True
            print(f"{page[0]}: FAIL {e}")
    if not failed:
        try:
            check_overview()
        except Exception as e:
            failed = True
            print(f"overview: FAIL {e}")
    if failed:
        sys.exit(1)
    print("ALL PASS")


if __name__ == "__main__":
    main()
