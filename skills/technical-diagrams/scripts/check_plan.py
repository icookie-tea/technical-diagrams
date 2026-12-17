#!/usr/bin/env python3
"""Static checks for technical .drawio files.

Checks: XML validity, duplicate IDs, page bounds, CJK text overflow,
and partial overlap between non-container boxes.
"""
from __future__ import annotations

import argparse
import html
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path


def parse_style(style: str) -> dict:
    out: dict = {}
    for part in (style or "").split(";"):
        if not part:
            continue
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
        else:
            out[part.strip()] = True
    return out


def char_units(ch: str) -> float:
    if ch == "\t":
        return 2.0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 1.0
    return 0.55


def text_width(line: str, font_size: float) -> float:
    return sum(char_units(ch) for ch in line) * font_size


def cell_text(value: str) -> str:
    if not value:
        return ""
    s = re.sub(r"<br\s*/?>", "\n", value, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\xa0", " ")
    return s.strip()


def num(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def contains(a, b, tol: float = 2.0) -> bool:
    return (a[0] - tol <= b[0] and a[1] - tol <= b[1]
            and a[0] + a[2] + tol >= b[0] + b[2]
            and a[1] + a[3] + tol >= b[1] + b[3])


def overlap_area(a, b) -> float:
    x1 = max(a[0], b[0]); y1 = max(a[1], b[1])
    x2 = min(a[0] + a[2], b[0] + b[2]); y2 = min(a[1] + a[3], b[1] + b[3])
    if x2 <= x1 or y2 <= y1:
        return 0.0
    return (x2 - x1) * (y2 - y1)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("drawio", help=".drawio file to check")
    ap.add_argument("--strict", action="store_true", help="exit non-zero on warnings too")
    ap.add_argument("--width-mm", type=float, help="placed figure width")
    ap.add_argument("--min-pt", type=float, default=8)
    args = ap.parse_args()
    if args.width_mm is not None and args.width_mm <= 0:
        ap.error("positive width required")

    path = Path(args.drawio)
    try:
        tree = ET.parse(path)
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL xml parse: {exc}")
        return 1

    root = tree.getroot()
    model = root.find(".//mxGraphModel")
    page_w = num(model.get("pageWidth"), 0) if model is not None else 0
    page_h = num(model.get("pageHeight"), 0) if model is not None else 0
    if len(root.findall(".//mxGraphModel")) != 1 or len(root.findall(".//diagram")) > 1:
        print("ERROR check one uncompressed page per file")
        return 1
    if page_w <= 0 or page_h <= 0:
        print("ERROR mxGraphModel pageWidth/pageHeight is missing/non-positive")
        return 1

    errors: list[str] = []
    warnings: list[str] = []
    ids: set[str] = set()
    boxes = []
    all_vertices = []

    for c in root.findall(".//mxCell"):
        cid = c.get("id", "")
        if cid and cid not in ("0", "1"):
            if cid in ids:
                errors.append(f"duplicate id: {cid}")
            ids.add(cid)
        if c.get("vertex") != "1":
            continue
        g = c.find("mxGeometry")
        if g is None:
            errors.append(f"{cid}: missing geometry")
            continue
        x, y = num(g.get("x")), num(g.get("y"))
        w, h = num(g.get("width")), num(g.get("height"))
        if w <= 0 or h <= 0:
            errors.append(f"{cid}: non-positive size {w}x{h}")
            continue
        all_vertices.append((cid, x, y, w, h))
        if page_w and (x < -1 or y < -1 or x + w > page_w + 1 or y + h > page_h + 1):
            errors.append(f"{cid}: outside page bounds ({x:.0f},{y:.0f},{w:.0f},{h:.0f}) vs {page_w:.0f}x{page_h:.0f}")

        style = parse_style(c.get("style", ""))
        value = c.get("value", "")
        is_image = "image" in style or style.get("shape") == "image"
        # Text overflow check
        if value and not is_image and style.get("shape") not in ("singleArrow", "doubleArrow"):
            text = cell_text(value)
            if text:
                fs = num(style.get("fontSize"), 12.0)
                line_h = fs * 1.38
                lines = text.split("\n")
                spacing = num(style.get("spacing"), 4.0)
                avail_w = max(1.0, w - 2 * spacing)
                avail_h = max(1.0, h - 2 * spacing)
                too_wide = [ln for ln in lines if text_width(ln, fs) > avail_w + 2.0]
                need_h = len(lines) * line_h
                if too_wide:
                    warnings.append(f"{cid}: text may overflow width ({len(too_wide)} line(s) > {avail_w:.0f}px): {text[:36]!r}")
                if need_h > avail_h + 3.0:
                    warnings.append(f"{cid}: text may overflow height (needs {need_h:.0f}px > {h - 2 * spacing:.0f}px): {text[:36]!r}")

        # Collect substantive boxes for overlap check
        stroke = style.get("strokeColor", "none")
        is_text = style.get("text") is True or str(c.get("style", "")).startswith("text;")
        is_arrow = style.get("shape") in ("singleArrow", "doubleArrow")
        if stroke not in ("none", None) and not is_text and not is_arrow and not is_image:
            if not cid.startswith("_grid"):
                boxes.append((cid, x, y, w, h, style))

    vertices={v[0]:v[1:] for v in all_vertices}
    links=root.findall('.//mxCell[@edge="1"]')
    connected=set()
    def point(rect, side, st):
        x,y,w,h=rect
        return x+w*num(st.get(side+"X"),.5), y+h*num(st.get(side+"Y"),.5)
    for link in links:
        a,b=link.get("source"),link.get("target")
        if a not in vertices or b not in vertices:
            errors.append(f"broken connector {a} -> {b}")
            continue
        connected.update([a,b])
        st=parse_style(link.get("style",""))
        pts=[point(vertices[a],"exit",st)]
        pts.extend((num(p.get("x")),num(p.get("y"))) for p in link.findall(".//Array/mxPoint"))
        pts.append(point(vertices[b],"entry",st))
        for (x,y),(u,v) in zip(pts,pts[1:]):
            for cid,(l,t,w,h) in vertices.items():
                if cid in (a,b) or cid.startswith("_"):
                    continue
                if ((x==u and l<x<l+w and max(y,v)>t and min(y,v)<t+h)
                    or (y==v and t<y<t+h and max(x,u)>l and min(x,u)<l+w)):
                    warnings.append(f"{a} -> {b} crosses {cid}")
    if links:
        for cid in vertices.keys()-connected:
            if not cid.startswith("_"):
                warnings.append(f"isolated node: {cid}")
    if args.width_mm:
        sizes=[num(parse_style(c.get("style","")).get("fontSize"),12)
               for c in root.iter("mxCell") if c.get("value")]
        if sizes:
            pt=min(sizes)*args.width_mm*72/(25.4*page_w)
            print(f"smallest estimated text: {pt:.2f} pt at {args.width_mm:g} mm")
            if pt < args.min_pt:
                warnings.append(f"text below {args.min_pt:g} pt at placed width")
    # Partial overlap among boxes (containment is fine: containers hold children)
    for i in range(len(boxes)):
        a = boxes[i]
        for j in range(i + 1, len(boxes)):
            b = boxes[j]
            ga, gb = a[1:5], b[1:5]
            inter = overlap_area(ga, gb)
            if inter <= 0:
                continue
            if ga == gb:
                errors.append(f"coincident boxes: {a[0]} and {b[0]}")
                continue
            if contains(ga, gb) or contains(gb, ga):
                continue
            if inter / min(ga[2] * ga[3], gb[2] * gb[3]) > 0.08:
                errors.append(f"partial overlap: {a[0]} and {b[0]} ({inter:.0f}px^2)")

    for w in warnings:
        print(f"WARN {w}")
    for e in errors:
        print(f"ERROR {e}")
    print(f"SUMMARY vertices={len(all_vertices)} errors={len(errors)} warnings={len(warnings)} "
          f"page={page_w:.0f}x{page_h:.0f}")
    if errors or (args.strict and warnings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
