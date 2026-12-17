"""Small editable illustrations and recursive layouts inside classic cards."""
import math

if __package__:
    from .structures import keys
else:
    from structures import keys


def weight(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError("weight and dimensions must be positive numbers")
    return value


def units(node):
    """Give composite drawings more space than short lists without guessing text meaning."""
    if isinstance(node, str):
        return 1
    if "weight" in node:
        return weight(node["weight"])
    if node.get("type") == "row":
        return sum(units(x) for x in node["children"])
    if node.get("type") == "stack":
        return max((units(x) for x in node["children"]), default=1)
    return .32 if node.get("type") == "operator" else 1


def widths(columns, usable):
    rich = any("body" in c or "weight" in c for c in columns)
    if not rich:
        return [usable / len(columns)] * len(columns)
    ws = [weight(c["weight"]) if "weight" in c else
          min(2.6, 1 + .52 * max(0, units(c.get("body", {}))-1)) for c in columns]
    return [usable*v/sum(ws) for v in ws]


def count(n):
    if type(n) is not int or not 1 <= n <= 32:
        raise ValueError("grid dimensions must be integers in 1..32")
    return n


def tiles(api, dg, cid, kind, node, x, y, w, h, c):
    """All synthetic tiles stand for concepts, never observations."""
    if node.get("mode") != "schematic":
        raise ValueError(f"{kind}: explicitly declare mode=schematic for illustrative patterns")
    nx = count(node.get("cols", 6 if kind == "strip" else 4))
    ny = 1 if kind == "strip" else count(node.get("rows", 4))
    side = min(w/nx, h/ny)
    if kind == "cube":
        side = min(w/(nx+1.25), h/(ny+1.25))
    if side < 4:
        raise ValueError("grid too dense for this card")
    depth = 1.25*side if kind == "cube" else 0
    left = x+(w-side*nx-depth)/2
    top = y+(h-side*ny+depth)/2
    if depth:
        # Native cube faces + individually editable front tiles.
        style = (f"shape=cube;flipH=1;fixedSize=1;size={depth:.3f};fillColor={api.lighten(c,.57)};"
                 f"strokeColor={api.darken(c,.20)};strokeWidth=1;")
        dg.add(cid+"_shell", "", style, left, top-depth, nx*side+depth, ny*side+depth)
    for r in range(ny):
        for j in range(nx):
            d = ((j-(nx-1)*.54)/nx)**2 + ((r-(ny-1)*.46)/ny)**2
            level = .87-.81*math.exp(-10*d)
            if kind == "cube":
                level = .65-.5*(r+j)/max(1,ny+nx-2)
            style = (f"rounded=0;fillColor={api.lighten(c, level)};strokeWidth=0.85;"
                     f"strokeColor={api.lighten(c,.19)};")
            dg.add(f"{cid}_{r}_{j}", "", style, left+j*side, top+r*side, side, side)


def layout(api, node, w, theme, base, cid="body", dg=None, x=0, y=0, color="#306778"):
    """Measure first. Paint the same layout after the row height is known."""
    if isinstance(node, str):
        node = {"type":"text", "text":node}
    if not isinstance(node, dict) or w < 16:
        raise ValueError(f"{cid}: invalid or too narrow inset ({w:.1f})")
    kind = node.get("type")
    fields = {
        "row":"children gap", "stack":"children gap", "text":"text boxed bold",
        "operator":"text", "image":"path height", "icon":"name height",
        "matrix":"mode rows cols height", "strip":"mode cols height",
        "cube":"mode rows cols height",
    }
    if kind not in fields:
        raise ValueError(f"{cid}: unknown inset type {kind!r}")
    keys(node, "type weight color caption caption_position frame "+fields[kind])
    if "weight" in node:
        weight(node["weight"])
    c = node.get("color",color)
    api.hex_to_rgb(c)
    pad = 7 if node.get("frame") else 0
    inner = w-2*pad
    if inner < 16:
        raise ValueError(f"{cid}: increase card width")
    fs = theme["item_size"]
    caption = node.get("caption","")
    placement = node.get("caption_position", "bottom" if kind=="icon" else "top")
    if placement not in ("top","bottom"):
        raise ValueError("caption_position must be top or bottom")
    cap, n = api.html_label(caption, inner-4, fs)
    cap_h = math.ceil(n*fs*1.45+5) if caption else 0
    children = []
    if kind in ("row","stack"):
        kids = node["children"]
        if not isinstance(kids,list) or not kids:
            raise ValueError(f"{cid}: empty children")
        gap = node.get("gap",7)
        if gap < 0:
            raise ValueError("negative gap")
        horizontal = kind=="row"
        ratios = [units(a) for a in kids]
        free = inner-gap*(len(kids)-1)
        for j,a in enumerate(kids):
            cw = free*ratios[j]/sum(ratios) if horizontal else inner
            name = f"{cid}_{j}"
            ch = layout(api,a,cw,theme,base,name,color=c)
            children.append((a,name,cw,ch))
        heights = [a[3] for a in children]
        h = max(heights) if horizontal else sum(heights)+gap*(len(kids)-1)
    elif kind in ("text","operator"):
        if not node["text"].strip():
            raise ValueError("empty text")
        size = round(fs*1.45) if kind=="operator" else fs
        boxed = node.get("boxed", kind=="text")
        value,n = api.html_label(node["text"],inner-(12 if boxed else 0),size)
        h = math.ceil(n*size*1.45+(11 if boxed else 4))
    else:
        h = weight(node.get("height", 64 if kind=="icon" else 94))
    total = 2*pad+cap_h+h
    if dg is None:
        return total
    if pad:
        dg.add(cid+"_frame","",api.box_style(theme,c,stroke_width=1.1),x,y,w,total)
    x,y=x+pad,y+pad
    if caption:
        cy = y if placement=="top" else y+h
        dg.add(cid+"_caption",cap,api.text_style(theme,fs,api.ink_color(c),True),x,cy,inner,cap_h)
        if placement=="top":
            y+=cap_h
    if children:
        for child,name,cw,ch in children:
            layout(api,child,cw,theme,base,name,dg,x,y+((h-ch)/2 if horizontal else 0),c)
            if horizontal:
                x+=cw+gap
            else:
                y+=ch+gap
    elif kind in ("text","operator"):
        style = (api.box_style(theme,c,rounded=False,stroke_width=1.1,font_size=size,
                               bold=node.get("bold",False)) if boxed else
                 api.text_style(theme,size,"#1D3041",kind=="operator" or node.get("bold",False)))
        dg.add(cid,value,style,x,y,inner,h)
    elif kind in ("icon","image"):
        ref=node["name" if kind=="icon" else "path"]
        if kind=="image" and not str(ref).lower().endswith((".png",".jpg",".jpeg",".svg")):
            raise ValueError("inset image needs a local PNG, JPEG or SVG")
        if kind=="image":
            from pathlib import Path
            ref = str((base / Path(ref).expanduser()).resolve())
        uri=api.image_data_uri(ref,api.ink_color(c),base)
        width=min(inner,h) if kind=="icon" else inner
        dg.add(cid,"",api.image_style(uri),x+(inner-width)/2,y,width,h)
    else:
        tiles(api,dg,cid,kind,node,x,y,inner,h,c)
    return total
