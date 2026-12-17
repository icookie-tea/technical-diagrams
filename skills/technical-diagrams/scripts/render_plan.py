#!/usr/bin/env python3
"""Render a technical diagram from JSON to .drawio.

Choose a graph, discrete timeline or classic illustrated panel.
"""
from __future__ import annotations

import argparse
import base64
import html
import json
import math
import mimetypes
import os
import shutil
import subprocess
import sys
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

if __package__:
    from . import insets, icon_store
else:
    import insets, icon_store

ROOT = Path(__file__).resolve().parent.parent
ICON_DIR = ROOT / "assets" / "icons"
PALETTE_SETS_FILE = ROOT / "assets" / "palette-sets.json"

DEFAULT_THEME = {
    "font_family": "Microsoft YaHei",
    "title_size": 26,
    "title_height": 62,
    "section_label_size": 19,
    "section_title_size": 21,
    "row_title_size": 15,
    "col_title_size": 15,
    "item_size": 13,
    "caption_size": 11,
    "item_gap": 7,
    "col_gap": 16,
    "arrow_gap": 30,
    "row_gap": 12,
    "section_gap": 38,
    "row_pad": 12,
    "pad": 18,
    "image_height": 105,
    "icon_size": 32,
}


# --------------------------------------------------------------------------- #
# Colors and palette loading
# --------------------------------------------------------------------------- #
def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    if len(value) != 6:
        raise ValueError(f"invalid hex color: {value!r}")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#" + "".join(f"{max(0, min(255, int(round(v)))):02X}" for v in rgb)


def mix(c1: str, c2: str, t: float) -> str:
    a, b = hex_to_rgb(c1), hex_to_rgb(c2)
    return rgb_to_hex(tuple(a[i] * (1 - t) + b[i] * t for i in range(3)))  # type: ignore[arg-type]


def lighten(color: str, t: float) -> str:
    return mix(color, "#FFFFFF", t)


def darken(color: str, t: float) -> str:
    return mix(color, "#000000", t)


def luminance(color: str) -> float:
    def channel(v: int) -> float:
        x = v / 255.0
        return x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4

    r, g, b = hex_to_rgb(color)
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast_on_white(color: str) -> float:
    return 1.05 / (luminance(color) + 0.05)


def text_on(color: str) -> str:
    return "#FFFFFF" if luminance(color) < 0.45 else "#1A1A1A"


def ink_color(color: str) -> str:
    """Darken pastel palette colors until colored text has readable contrast."""
    if contrast_on_white(color) >= 4.5:
        return color
    for step in range(5, 75, 5):
        candidate = darken(color, step / 100.0)
        if contrast_on_white(candidate) >= 4.5:
            return candidate
    return "#333333"


def load_palette_set(name_or_colors, sets_file: Path = PALETTE_SETS_FILE) -> dict:
    if isinstance(name_or_colors, list):
        if not name_or_colors:
            raise ValueError("palette list cannot be empty")
        return {"name": "custom", "colors": list(name_or_colors), "roles": []}
    sets = json.loads(sets_file.read_text(encoding="utf-8"))
    name = name_or_colors or sets.get("default") or "nature-teal-coral"
    sets = sets.get("sets", sets)
    if name not in sets:
        raise KeyError(f"unknown palette {name!r}; available: {', '.join(sorted(sets))}")
    pal = dict(sets[name])
    pal["_set_name"] = name
    return pal


def resolve_color(value, palette: dict, default_index: int = 0) -> str:
    colors = palette["colors"]
    if value is None:
        return colors[default_index % len(colors)]
    if isinstance(value, int):
        return colors[value % len(colors)]
    if isinstance(value, str):
        s = value.strip()
        if s.startswith("#"):
            return s
        roles = palette.get("roles", [])
        if s in roles:
            return colors[roles.index(s) % len(colors)]
        # allow role names as integer strings
        if s.isdigit():
            return colors[int(s) % len(colors)]
    raise ValueError(f"cannot resolve color {value!r}; use palette index, role name, or #RRGGBB")


# --------------------------------------------------------------------------- #
# CJK text measurement / wrapping
# --------------------------------------------------------------------------- #
def char_units(ch: str) -> float:
    if ch == "\t":
        return 2.0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 1.0
    return 0.55


def wrap_lines(text, width_px: float, font_size: float) -> list[str]:
    """Deterministic CJK-aware line breaking for draw.io HTML labels."""
    max_units = max(1.0, (width_px - 4) / max(font_size, 1.0))
    lines: list[str] = []
    for para in str(text).split("\n"):
        if not para:
            lines.append("")
            continue
        cur = ""
        units = 0.0
        for ch in para:
            u = char_units(ch)
            if cur and units + u > max_units:
                # Do not start a new line with common closing punctuation.
                if ch in "，。；：、）】》〉！？,.!?;:)":
                    cur += ch
                    lines.append(cur)
                    cur = ""
                    units = 0.0
                    continue
                lines.append(cur.rstrip())
                cur = ch.lstrip()
                units = char_units(ch) if cur else 0.0
            else:
                cur += ch
                units += u
        if cur or not lines:
            lines.append(cur.rstrip())
    return lines or [""]


def html_label(text, width_px: float, font_size: float) -> tuple[str, int]:
    lines = wrap_lines(text, width_px, font_size)
    return "<br>".join(html.escape(line, quote=False) for line in lines), len(lines)


# --------------------------------------------------------------------------- #
# Image / icon loading
# --------------------------------------------------------------------------- #
def image_data_uri(ref, color: str | None, base_dir: Path) -> str:
    """Read a local PNG/JPG/SVG or built-in icon and return a data URI."""
    if isinstance(ref, dict):
        ref = ref.get("path") or ref.get("icon") or ref.get("name")
    if not isinstance(ref, str):
        raise ValueError(f"invalid image reference: {ref!r}")
    if ref.startswith(("tabler-", "lucide-")) and "/" not in ref and "." not in ref.removesuffix(".svg"):
        key = ref.removesuffix(".svg")
        icon_store.identify(key)
        bundled = ICON_DIR / (key + ".svg")
        raw = bundled.read_bytes() if bundled.is_file() else icon_store.local(key)
        encoded = base64.b64encode(icon_store.embed(key,raw,color)).decode("ascii")
        return "data:image/svg+xml," + encoded
    p = Path(ref).expanduser()
    if not p.is_absolute():
        # Built-in icon names take priority; then resolve relative to spec file.
        icon_path = ICON_DIR / (ref if ref.endswith(".svg") else ref + ".svg")
        if icon_path.exists() and "/" not in ref:
            p = icon_path
        else:
            p = base_dir / ref
    if not p.exists():
        raise FileNotFoundError(f"image not found: {p}")
    suffix = p.suffix.lower()
    if suffix not in (".svg", ".png", ".jpg", ".jpeg"):
        raise ValueError(f"expected SVG, PNG or JPEG: {p.name}")
    raw = p.read_bytes()
    if suffix == ".svg":
        text = raw.decode("utf-8")
        if color:
            text = text.replace("{{color}}", color)
        raw = text.encode("utf-8")
        mime = "image/svg+xml"
    else:
        mime = mimetypes.guess_type(str(p))[0] or "image/png"
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{mime},{b64}"


def list_icons() -> list[str]:
    return sorted(p.stem for p in ICON_DIR.glob("*.svg"))


# --------------------------------------------------------------------------- #
# Draw.io document builder
# --------------------------------------------------------------------------- #
class Diagram:
    def __init__(self, width: int):
        self.width = width
        self.items: list[dict] = []
        self.ids: set[str] = set()
        self.bottom = 0.0
        self.right = 0.0

    def _unique_id(self, cid: str) -> str:
        base = cid
        n = 2
        while cid in self.ids:
            cid = f"{base}_{n}"
            n += 1
        self.ids.add(cid)
        return cid

    def add(self, cid: str, value: str, style: str, x: float, y: float, w: float, h: float) -> None:
        if w <= 0 or h <= 0:
            raise ValueError(f"non-positive geometry for {cid}: {w}x{h}")
        cid = self._unique_id(cid)
        self.items.append({
            "id": cid, "value": value, "style": style,
            "x": x, "y": y, "w": w, "h": h,
        })
        self.bottom = max(self.bottom, y + h)
        self.right = max(self.right, x + w)

    @staticmethod
    def _num(v: float) -> str:
        return str(int(round(v))) if abs(v - round(v)) < 1e-6 else f"{v:.2f}"

    def to_xml(self, height: int, name: str = "实施方案示意图") -> ET.ElementTree:
        mxfile = ET.Element("mxfile", {
            "host": "app.diagrams.net",
            "agent": "technical-diagrams",
            "version": "24.7.17",
            "pages": "1",
        })
        diagram = ET.SubElement(mxfile, "diagram", {"id": "plan", "name": name})
        model = ET.SubElement(diagram, "mxGraphModel", {
            "dx": str(self.width), "dy": str(height),
            "grid": "0", "gridSize": "10", "guides": "1", "tooltips": "1",
            "connect": "1", "arrows": "1", "fold": "1",
            "page": "1", "pageScale": "1",
            "pageWidth": str(self.width), "pageHeight": str(height),
            "background": "#FFFFFF", "math": "0", "shadow": "0",
        })
        root = ET.SubElement(model, "root")
        ET.SubElement(root, "mxCell", {"id": "0"})
        ET.SubElement(root, "mxCell", {"id": "1", "parent": "0"})
        for it in self.items:
            cell = ET.SubElement(root, "mxCell", {
                "id": it["id"], "value": it["value"], "style": it["style"],
                "vertex": "1", "parent": "1",
            })
            ET.SubElement(cell, "mxGeometry", {
                "x": self._num(it["x"]), "y": self._num(it["y"]),
                "width": self._num(it["w"]), "height": self._num(it["h"]),
                "as": "geometry",
            })
        return ET.ElementTree(mxfile)


# --------------------------------------------------------------------------- #
# Style strings
# --------------------------------------------------------------------------- #
def font_part(theme: dict) -> str:
    return f"fontFamily={theme['font_family']};"


def text_style(theme: dict, size: float, color: str = "#1A1A1A",
               bold: bool = False, align: str = "center", valign: str = "middle") -> str:
    return (
        "text;html=1;strokeColor=none;fillColor=none;rounded=0;"
        "whiteSpace=wrap;spacing=0;"
        f"align={align};verticalAlign={valign};fontSize={size};"
        f"{font_part(theme)}fontColor={color};"
        + ("fontStyle=1;" if bold else "")
    )


def box_style(theme: dict, color: str, *, fill: str = "#FFFFFF",
              stroke_width: float = 1.4, rounded: bool = True,
              dashed: bool = False, dash_pattern: str = "10 6",
              font_size: float | None = None, font_color: str = "#1E1E1E",
              bold: bool = False, align: str = "center", valign: str = "middle",
              arc: int = 8, extra: str = "") -> str:
    s = (
        f"rounded={1 if rounded else 0};arcSize={arc};html=1;whiteSpace=wrap;"
        f"fillColor={fill};strokeColor={color};strokeWidth={stroke_width};"
        f"align={align};verticalAlign={valign};spacing=4;"
        f"fontSize={font_size or theme['item_size']};{font_part(theme)}fontColor={font_color};"
    )
    if dashed:
        s += f"dashed=1;dashPattern={dash_pattern};"
    if bold:
        s += "fontStyle=1;"
    return s + extra


def image_style(data_uri: str, extra: str = "") -> str:
    return (
        "shape=image;html=1;verticalLabelPosition=bottom;verticalAlign=top;"
        "labelBackgroundColor=none;imageAspect=1;aspect=fixed;"
        f"strokeColor=none;fillColor=none;image={data_uri};" + extra
    )


def arrow_style(color: str, direction: str = "east") -> str:
    return (
        f"shape=singleArrow;direction={direction};html=1;"
        f"fillColor=#FFFFFF;strokeColor={color};strokeWidth=1.3;"
        "arrowWidth=0.58;arrowSize=0.4;"
    )


# --------------------------------------------------------------------------- #
# Layout / rendering
# --------------------------------------------------------------------------- #
def column_layout(col: dict, col_w: float, theme: dict, base_dir: Path) -> dict:
    inner_w = col_w - 16
    title = col.get("title")
    title_lines = wrap_lines(title, col_w - 20, theme["col_title_size"]) if title else []
    title_h = (len(title_lines) * round(theme["col_title_size"] * 1.4) + 4) if title else 0

    items = col.get("items") or []
    item_infos = []
    item_gap = theme["item_gap"]
    for item in items:
        if isinstance(item, str):
            item = {"text": item}
        text = item.get("text", "")
        fs = item.get("font_size", theme["item_size"])
        lines = wrap_lines(text, inner_w - 14, fs)
        h = item.get("height") or max(32, len(lines) * round(fs * 1.45) + 12)
        item_infos.append({"text": text, "lines": lines, "h": h, "item": item, "fs": fs})
    if item_infos:
        max_ih = max(x["h"] for x in item_infos)
        for x in item_infos:
            x["h"] = max_ih
    items_h = sum(x["h"] for x in item_infos) + item_gap * (len(item_infos) - 1) if item_infos else 0

    image = col.get("image")
    image_info = None
    if image:
        if isinstance(image, str):
            image = {"path": image}
        ih = float(image.get("height", theme["image_height"]))
        iw = float(image.get("width", inner_w))
        iw = min(iw, inner_w)
        caption = image.get("caption")
        if caption:
            ih += 18
        image_info = {"ref": image.get("path") or image.get("icon") or image, "w": iw, "h": ih,
                      "caption": caption}

    icons = col.get("icons") or []
    icon_info = None
    if icons:
        icon_size = float(theme["icon_size"])
        has_caption = any(isinstance(x, dict) and x.get("caption") for x in icons)
        ih = icon_size + (20 if has_caption else 0)
        icon_info = {"items": icons, "h": ih, "size": icon_size}

    total = 10 + title_h
    if title_h and items_h:
        total += 6
    total += items_h
    if image_info:
        total += (10 if (title_h or items_h) else 0) + image_info["h"]
    if icon_info:
        total += (10 if (title_h or items_h or image_info) else 0) + icon_info["h"]
    if "body" in col:
        total += (6 if title_h else 0) + insets.layout(
            sys.modules[__name__],col["body"],inner_w,theme,base_dir)
    total += 10
    return {
        "col": col, "w": col_w, "h": total, "title": title, "title_lines": title_lines,
        "title_h": title_h, "items": item_infos, "items_h": items_h,
        "image": image_info, "icons": icon_info,
    }


def columns_layout(columns: list[dict], width: float, theme: dict,
                   arrows: bool, base_dir: Path) -> dict:
    n = len(columns)
    if n == 0:
        raise ValueError("a row/section needs at least one column")
    gap = theme["arrow_gap"] if arrows and n > 1 else theme["col_gap"]
    sizes = insets.widths(columns, width - gap*(n-1))
    col_w = min(sizes)
    if col_w < 110:
        raise ValueError(f"columns too narrow ({col_w:.1f}px); reduce columns or widen the canvas")
    infos = [column_layout(c, col_w, theme, base_dir) for c,col_w in zip(columns,sizes)]
    max_h = max(i["h"] for i in infos)
    return {"n": n, "gap": gap, "col_w": col_w, "max_h": max_h, "infos": infos}


def draw_columns(dg: Diagram, columns: list[dict], x: float, y: float, width: float,
                 default_color: str, palette: dict, theme: dict, arrows: bool,
                 base_dir: Path, id_prefix: str) -> float:
    lay = columns_layout(columns, width, theme, arrows, base_dir)
    col_w, gap, col_h = lay["col_w"], lay["gap"], lay["max_h"]
    for idx, (col, info) in enumerate(zip(columns, lay["infos"])):
        cx = x + sum(t["w"] for t in lay["infos"][:idx]) + idx*gap
        col_w = info["w"]
        color = resolve_color(col.get("color"), palette, 0) if "color" in col else default_color
        # panel frame
        dg.add(f"{id_prefix}_c{idx+1}_bg", "", box_style(
            theme, color, fill="#FFFFFF", stroke_width=1.4, rounded=True, arc=5,
            extra=""), cx, y, col_w, col_h)
        cursor = y + 10
        if info["title"]:
            title_value, _ = html_label(info["title"], col_w - 20, theme["col_title_size"])
            dg.add(f"{id_prefix}_c{idx+1}_title", title_value, text_style(
                theme, theme["col_title_size"], ink_color(color), bold=True), cx + 6, cursor,
                col_w - 12, info["title_h"])
            cursor += info["title_h"]
            if info["items"]:
                cursor += 6
        if "body" in col:
            body_y = cursor + (6 if info["title"] else 0) + (col_h-info["h"])/2
            insets.layout(sys.modules[__name__],col["body"],col_w-16,theme,base_dir,
                          f"{id_prefix}_c{idx+1}_body",dg,cx+8,body_y,color)
        # items
        if info["items"]:
            for j, it in enumerate(info["items"]):
                item = it["item"]
                item_color = resolve_color(item.get("color"), palette, 0) if "color" in item else color
                fill = item.get("fill", "none")
                if isinstance(fill, str) and not fill.startswith("#") and fill != "none":
                    fill = resolve_color(fill, palette, 0)
                value = "<br>".join(html.escape(line, quote=False) for line in it["lines"])
                dg.add(f"{id_prefix}_c{idx+1}_i{j+1}", value, box_style(
                    theme, item_color, fill=fill, stroke_width=1.2, rounded=True, arc=8,
                    font_size=it["fs"], font_color=item.get("font_color", "#1E1E1E"),
                    bold=bool(item.get("bold")), extra=""), cx + 8, cursor, col_w - 16, it["h"])
                cursor += it["h"] + theme["item_gap"]
            if info["items"]:
                cursor -= theme["item_gap"]
        # image
        if info["image"]:
            img = info["image"]
            if info["title"] or info["items"]:
                cursor += 10
            uri = image_data_uri(img["ref"], color, base_dir)
            iw, ih = img["w"], img["h"] - (18 if img["caption"] else 0)
            ix = cx + (col_w - iw) / 2
            dg.add(f"{id_prefix}_c{idx+1}_img", "", image_style(uri), ix, cursor, iw, ih)
            if img["caption"]:
                cap_val, _ = html_label(img["caption"], col_w - 16, theme["caption_size"])
                dg.add(f"{id_prefix}_c{idx+1}_imgcap", cap_val, text_style(
                    theme, theme["caption_size"], "#333333"), cx + 8, cursor + ih,
                    col_w - 16, 18)
            cursor += img["h"]
        # icon row
        if info["icons"]:
            icon_info = info["icons"]
            if info["title"] or info["items"] or info["image"]:
                cursor += 10
            icon_items = icon_info["items"]
            n = len(icon_items)
            slot_w = (col_w - 16) / n
            size = icon_info["size"]
            for k, icon in enumerate(icon_items):
                if isinstance(icon, str):
                    icon = {"name": icon}
                name = icon.get("name") or icon.get("icon") or icon.get("path")
                caption = icon.get("caption", "")
                ix = cx + 8 + k * slot_w + (slot_w - size) / 2
                uri = image_data_uri(name, ink_color(color), base_dir)
                dg.add(f"{id_prefix}_c{idx+1}_ic{k+1}", "", image_style(uri), ix, cursor, size, size)
                if caption:
                    cap_val, _ = html_label(caption, slot_w - 2, theme["caption_size"])
                    dg.add(f"{id_prefix}_c{idx+1}_ic{k+1}cap", cap_val, text_style(
                        theme, theme["caption_size"], ink_color(color), bold=True),
                        cx + 8 + k * slot_w, cursor + size, slot_w, 20)
            cursor += icon_info["h"]
        # arrows between columns
        if arrows and idx < lay["n"] - 1:
            ax = cx + col_w + (gap - 18) / 2
            ay = y + max(8.0, (col_h - 30) / 2)
            dg.add(f"{id_prefix}_arrow{idx+1}", "", arrow_style(ink_color(color), "east"), ax, ay, 18, 30)
    return col_h


def draw_section(dg: Diagram, sec: dict, sec_index: int, y: float, canvas_w: float,
                 margin: float, palette: dict, theme: dict, base_dir: Path,
                 sec_color: str) -> float:
    pad = theme["pad"]
    sec_x = margin
    sec_w = canvas_w - 2 * margin
    inner_x = sec_x + pad
    inner_w = sec_w - 2 * pad
    has_label = bool(sec.get("label"))
    has_title = bool(sec.get("title"))
    header_h = 56 if (has_label or has_title) else 0
    stroke_width = sec.get("stroke_width", 3)
    dash_pattern = sec.get("dash_pattern", "10 6")

    rows = sec.get("rows")
    direct_columns = None if rows else (sec.get("columns") or [])
    row_layouts = []
    row_gap = max(36,theme["row_gap"]) if sec.get("connect_rows") else theme["row_gap"]

    if rows:
        for r_idx, row in enumerate(rows):
            row_color = resolve_color(row.get("color"), palette, sec_index) if "color" in row else sec_color
            row_pad = theme["row_pad"]
            row_w = inner_w
            boxed = row.get("boxed", True)
            cols_w = row_w - (2 * row_pad if boxed else 0)
            arrows = row.get("arrows", sec.get("arrows", True))
            lay = columns_layout(row.get("columns") or [], cols_w, theme, arrows, base_dir)
            title = row.get("title")
            title_h = 28 if title else 0
            top = 10
            row_h = top + title_h + (4 if title else 0) + lay["max_h"] + 10
            row_layouts.append({
                "row": row, "color": row_color, "lay": lay, "h": row_h,
                "title": title, "title_h": title_h, "top": top,
                "boxed": boxed, "row_pad": row_pad, "cols_w": cols_w, "arrows": arrows,
            })
        content_h = sum(r["h"] for r in row_layouts) + row_gap * (len(row_layouts) - 1)
    else:
        arrows = sec.get("arrows", True)
        direct_lay = columns_layout(direct_columns, inner_w, theme, arrows, base_dir)
        content_h = direct_lay["max_h"]

    sec_h = (header_h + 4 if header_h else 12) + content_h + 14

    # Dashed section frame
    dg.add(f"sec{sec_index+1}_frame", "", box_style(
        theme, sec_color, fill="none", stroke_width=stroke_width, rounded=False,
        dashed=True, dash_pattern=dash_pattern, extra=""), sec_x, y, sec_w, sec_h)

    # Header: colored label on one line, black bold subtitle below
    if has_label:
        label_val, _ = html_label(sec.get("label", ""), sec_w - 40, theme["section_label_size"])
        dg.add(f"sec{sec_index+1}_label", label_val, text_style(
            theme, theme["section_label_size"], ink_color(sec_color), bold=True),
            sec_x + 10, y + 6, sec_w - 20, 24)
    if has_title:
        ty = y + (32 if has_label else 12)
        title_val, _ = html_label(sec.get("title", ""), sec_w - 40, theme["section_title_size"])
        dg.add(f"sec{sec_index+1}_title", title_val, text_style(
            theme, theme["section_title_size"], "#1A1A1A", bold=True),
            sec_x + 10, ty, sec_w - 20, 30)

    content_y = y + (header_h + 4 if header_h else 12)
    if rows:
        row_y = content_y
        for r_idx, rl in enumerate(row_layouts):
            row = rl["row"]
            row_x = inner_x
            row_w = inner_w
            row_color = rl["color"]
            if rl["boxed"]:
                dg.add(f"sec{sec_index+1}_row{r_idx+1}_frame", "", box_style(
                    theme, row_color, fill="none", stroke_width=1.1, rounded=False,
                    extra=""), row_x, row_y, row_w, rl["h"])
            if rl["title"]:
                tv, _ = html_label(rl["title"], row_w - 24, theme["row_title_size"])
                dg.add(f"sec{sec_index+1}_row{r_idx+1}_title", tv, text_style(
                    theme, theme["row_title_size"], ink_color(row_color), bold=True),
                    row_x + 12, row_y + 5, row_w - 24, 24)
            cols_x = row_x + (rl["row_pad"] if rl["boxed"] else 0)
            cols_y = row_y + rl["top"] + rl["title_h"] + (4 if rl["title"] else 0)
            draw_columns(dg, row.get("columns") or [], cols_x, cols_y, rl["cols_w"],
                         row_color, palette, theme, rl["arrows"], base_dir,
                         f"sec{sec_index+1}_row{r_idx+1}")
            if sec.get("connect_rows") and r_idx+1 < len(row_layouts):
                dg.add(f"sec{sec_index+1}_step{r_idx+1}", "", arrow_style("#475569","south"),
                       canvas_w/2-17, row_y+rl["h"]+(row_gap-26)/2, 34, 26)
            row_y += rl["h"] + row_gap
    else:
        draw_columns(dg, direct_columns, inner_x, content_y, inner_w,
                     sec_color, palette, theme, sec.get("arrows", True), base_dir,
                     f"sec{sec_index+1}")
    return sec_h


def render(spec: dict, base_dir: Path) -> tuple[ET.ElementTree, int]:
    if __package__:
        from .structures import check_panel, render_structure
    else:
        from structures import check_panel, render_structure
    if "kind" in spec:
        if spec["kind"] not in ("graph", "timeline"):
            raise ValueError("kind must be graph or timeline, or omit for classic panels")
        return render_structure(spec, sys.modules[__name__])
    check_panel(spec,DEFAULT_THEME)
    theme = dict(DEFAULT_THEME)
    theme.update(spec.get("theme") or {})
    canvas = spec.get("canvas") or {}
    width = int(canvas.get("width", 1500))
    margin = float(canvas.get("margin", 22))
    title_bar_h = theme["title_height"] if spec.get("title") else 0
    top_gap = 22 if spec.get("title") else 0
    connect_sections = spec.get("connect_sections", True)
    section_gap = theme["section_gap"] if connect_sections else 20

    palette = load_palette_set(spec.get("palette"), PALETTE_SETS_FILE)
    dg = Diagram(width)

    # Title bar
    title = spec.get("title")
    y = margin
    if title:
        if isinstance(title, str):
            title = {"text": title}
        title_color = resolve_color(title.get("color", 0), palette, 0)
        title_fill = title_color if contrast_on_white(title_color) >= 2.4 else ink_color(title_color)
        title_val, _ = html_label(title.get("text", ""), width - 2 * margin - 30,
                                  theme["title_size"])
        bar_style = (
            "rounded=1;arcSize=14;html=1;whiteSpace=wrap;"
            f"fillColor={title_fill};gradientColor={lighten(title_fill, 0.16)};"
            "gradientDirection=south;strokeColor=none;"
            f"fontSize={theme['title_size']};{font_part(theme)}fontColor=#FFFFFF;"
            "fontStyle=1;align=center;verticalAlign=middle;spacing=4;"
        )
        dg.add("title_bar", title_val, bar_style, margin, y, width - 2 * margin, title_bar_h)
        y += title_bar_h + top_gap

    sections = spec.get("sections") or []
    if not sections:
        raise ValueError("spec needs at least one section")
    sec_colors = [resolve_color(sec.get("color"), palette, i) for i, sec in enumerate(sections)]

    for i, sec in enumerate(sections):
        sec_h = draw_section(dg, sec, i, y, width, margin, palette, theme,
                             base_dir, sec_colors[i])
        y += sec_h
        if i < len(sections) - 1:
            if connect_sections:
                arrow_h = min(28.0, section_gap - 8)
                arrow_w = 30.0
                dg.add(f"down_arrow_{i+1}", "", arrow_style(sec_colors[i + 1], "south"),
                       width / 2 - arrow_w / 2,
                       y + (section_gap - arrow_h) / 2, arrow_w, arrow_h)
            y += section_gap

    height = int(math.ceil(max(y, dg.bottom) + margin))
    return dg.to_xml(height, name=spec.get("name", "实施方案示意图")), height


def export_drawio(drawio_file: Path, formats: list[str], scale: float = 2.0) -> list[Path]:
    exe = shutil.which("drawio") or shutil.which("draw.io")
    if not exe:
        print("warning: drawio CLI not found; skipping PNG/PDF export", file=sys.stderr)
        return []
    outputs: list[Path] = []
    for fmt in formats:
        if fmt not in ("png","jpg","pdf","svg"):
            raise ValueError(f"unsupported export format: {fmt}")
        out = drawio_file.with_suffix("." + fmt)
        cmd = [exe, "-x", "-f", fmt, "-o", str(out)]
        if fmt in ("png", "jpg"):
            cmd += ["-s", str(scale)]
        if fmt == "pdf":
            cmd += ["--crop"]
        cmd.append(str(drawio_file))
        try:
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                           text=True, timeout=180)
            outputs.append(out)
        except subprocess.CalledProcessError as exc:
            print(f"warning: export {fmt} failed: {exc.stderr.splitlines()[-1] if exc.stderr else exc}",
                  file=sys.stderr)
    return outputs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("spec", help="input JSON spec")
    ap.add_argument("-o", "--output", required=True, help="output .drawio path")
    ap.add_argument("--export", default="", help="comma-separated formats: png,pdf,svg")
    ap.add_argument("--scale", type=float, default=2.0, help="PNG/JPG export scale (default 2)")
    args = ap.parse_args()

    spec_path = Path(args.spec).expanduser().resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    tree, height = render(spec, spec_path.parent)
    out = Path(args.output).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    tree.write(out, encoding="utf-8", xml_declaration=True)
    print(f"wrote {out} (height={height}px)")
    formats = [x.strip().lower() for x in args.export.split(",") if x.strip()]
    if formats:
        exported = export_drawio(out, formats, args.scale)
        for f in exported:
            print(f"exported {f}")
        if len(exported) != len(formats):
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
