"""Inventory embedded local images in a draw.io document without fetching links."""
import argparse
import base64
import json
import re
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path
from urllib.parse import unquote, unquote_to_bytes


def pages(root):
    if root.tag == "mxGraphModel":
        yield 1,root
        return
    for i,page in enumerate(root.iter("diagram"),1):
        model = page.find("mxGraphModel")
        if model is None:
            raw = base64.b64decode(page.text or "")
            data = zlib.decompressobj(-15)
            xml = data.decompress(raw,64*1024*1024)
            if not data.eof:
                raise ValueError("oversize or incomplete compressed page")
            model = ET.fromstring(unquote(xml.decode()))
        yield i,model


def extract(source, directory):
    results = []
    for page, model in pages(ET.parse(source).getroot()):
        for j,cell in enumerate(model.iter("mxCell")):
            style=cell.get("style","")
            match=re.search(r"(?:^|;)image=data:image/(png|jpe?g|svg\+xml)(;base64)?,([^;]+)",style,re.I)
            if not match:
                continue
            fmt,flag,body=match.groups()
            ext={"svg+xml":"svg","jpeg":"jpg"}.get(fmt.lower(),fmt.lower())
            name=f"p{page:02d}-{j:03d}.{ext}"
            raw=unquote_to_bytes(body)
            if flag or not (ext=="svg" and raw.lstrip().startswith(b"<")):
                raw=base64.b64decode(b"".join(raw.split()),validate=True)
            if ext=="svg" and not ET.fromstring(raw).tag.endswith("svg"):
                raise ValueError(f"invalid SVG in {name}")
            results.append((dict(file=name,page=page,cell=cell.get("id")),raw))
    if not results:
        raise ValueError("no embedded PNG, JPEG or SVG in draw.io XML")
    directory.mkdir(parents=True,exist_ok=False)
    for item,raw in results:
        (directory/item["file"]).write_bytes(raw)
    (directory/"index.json").write_text(json.dumps([i for i,_ in results],indent=2),encoding="utf8")
    return len(results)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("drawing",type=Path)
    parser.add_argument("new_folder",type=Path)
    args=parser.parse_args()
    print(f"Extracted {extract(args.drawing,args.new_folder)} embedded images")
