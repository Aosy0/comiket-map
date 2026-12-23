#!/usr/bin/env python3
"""Verify generated C109 SVG files: structure, coverage, numbering, IDs."""
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent
SVG_DIR = BASE / "svg"
NS = "{http://www.w3.org/2000/svg}"

PAGES = [
    ("east123", "東1-3", 36, 2096, {"東1", "東2", "東3"}),
    ("east7", "東7", 22, 966, {"東7"}),
    ("west12", "西1-2", 32, 1368, {"西1", "西2"}),
    ("south12", "南1-2", 19, 846, {"南1", "南2"}),
]


def check_page(name, prefix, exp_islands, exp_cells, exp_halls):
    path = SVG_DIR / f"{name}.svg"
    text = path.read_text(encoding="utf-8")
    for bad in ("<image", "xlink:href", "href=\"http", "url(http", "@import", "<script"):
        assert bad not in text, f"{name}: unexpected external/script token {bad}"
    root = ET.fromstring(text)
    assert root.tag == NS + "svg", f"{name}: bad root tag {root.tag}"
    viewbox = [float(v) for v in root.attrib["viewBox"].split()]
    assert viewbox[:2] == [0, 0] and viewbox[2] > 1000 and viewbox[3] > 700, f"{name}: odd viewBox {viewbox}"
    islands = root.findall(f".//{NS}g[@class='c109-island']")
    assert len(islands) == exp_islands, f"{name}: islands {len(islands)} != {exp_islands}"
    halls = {g.attrib["data-hall"] for g in islands}
    assert halls == exp_halls, f"{name}: halls {halls} != {exp_halls}"
    all_ids = []
    checked_rows = 0
    for g in islands:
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
        assert len(rows) == R, f"{name}/{label}: row buckets {len(rows)} != {R}"
        for i, key in enumerate(sorted(rows)):
            row = sorted(rows[key])
            assert len(row) == 2, f"{name}/{label}: row {i} has {len(row)} cells"
            assert row[0][1] == R + 1 + i and row[1][1] == R - i, (
                f"{name}/{label}: row {i} numbering {row} expected {(R + 1 + i, R - i)}"
            )
            checked_rows += 1
    assert len(all_ids) == exp_cells, f"{name}: cells {len(all_ids)} != {exp_cells}"
    assert len(set(all_ids)) == exp_cells, f"{name}: duplicate circle ids"
    print(f"{name}: PASS cells={len(all_ids)} islands={len(islands)} unique_ids={len(set(all_ids))} rows={checked_rows} halls={','.join(sorted(halls))} bytes={path.stat().st_size}")


def main():
    failed = False
    for page in PAGES:
        try:
            check_page(*page)
        except Exception as e:
            failed = True
            print(f"{page[0]}: FAIL {e}")
    if failed:
        sys.exit(1)
    print("ALL PASS")


if __name__ == "__main__":
    main()
