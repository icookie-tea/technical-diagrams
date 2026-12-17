"""Explicit connections on a grid, discrete schedules and strict input checks."""
import math
import re
import xml.etree.ElementTree as ET


def keys(obj, allowed):
    if not isinstance(obj, dict):
        raise ValueError(f"Expected object, got {obj!r}")
    unknown = set(obj) - set(allowed.split())
    if unknown:
        raise ValueError(f"Unsupported fields {sorted(unknown)}")


def check_panel(spec, theme):
    keys(spec, "name title canvas palette theme connect_sections sections")
    keys(spec.get("theme", {}), " ".join(theme))
    keys(spec.get("canvas", {}), "width margin")
    if isinstance(spec.get("title"), dict):
        keys(spec["title"], "text color")
    for sec in spec.get("sections", []):
        keys(sec, "label title color stroke_width dash_pattern arrows rows columns connect_rows")
        if ("rows" in sec) == ("columns" in sec) or not (sec.get("rows") or sec.get("columns")):
            raise ValueError("section needs exactly one nonempty rows or columns")
        if "connect_rows" in sec and ("rows" not in sec or type(sec["connect_rows"]) is not bool):
            raise ValueError("connect_rows needs a boolean and rows")
        for row in sec.get("rows", [sec]):
            if row is not sec:
                keys(row, "title color boxed arrows columns")
            if not row.get("columns"):
                raise ValueError("missing columns")
            for col in row["columns"]:
                keys(col, "title color items image icons weight body")
                if "body" in col and ({"items","image","icons"} & col.keys()):
                    raise ValueError("body replaces items/image/icons within one column")
                if isinstance(col.get("image"), dict):
                    keys(col["image"], "path icon height width caption")
                for icon in col.get("icons", []):
                    if isinstance(icon, dict):
                        keys(icon, "name path icon caption")
                for item in col.get("items", []):
                    if not isinstance(item, str):
                        keys(item, "text height color fill bold font_size font_color")
                        if not item.get("text"):
                            raise ValueError("missing item text")


def index(v):
    if type(v) is not int or v < 0:
        raise ValueError(f"Expected nonnegative integer, got {v!r}")
    return v


def render_structure(s, api):
    schedule = s["kind"] == "timeline"
    keys(s, "name kind title palette theme " + ("periods tasks" if schedule else "nodes edges bands"))
    t = dict(font_family="Microsoft YaHei", size=21, node_width=236, gap_x=102,
             gap_y=78, fill=0.90, rounded=True, stroke=2, edge_color="#45576A")
    keys(s.get("theme", {}), " ".join(t))
    t.update(s.get("theme", {}))
    pal = api.load_palette_set(s.get("palette"))
    color = lambda v: api.resolve_color(v, pal)
    fs, w, gx, gy = (t[k] for k in ("size", "node_width", "gap_x", "gap_y"))
    if min(fs, w, gx, gy) <= 0 or not 0 <= t["fill"] <= 1:
        raise ValueError("invalid size or fill")
    font = api.font_part(t)
    pad = 22
    if schedule:
        periods = s["periods"]
        if not periods or len(set(periods)) != len(periods) or not s["tasks"]:
            raise ValueError("unique periods and tasks required")
        tick = max(100, round(fs * 5))
        width = 2*pad + w + len(periods)*tick
    else:
        nodes, edges = s["nodes"], s["edges"]
        ids, slots, labels = {}, set(), {}
        layout = {}
        for n in nodes:
            keys(n, "id text row col color shape")
            i = n["id"]
            pos = index(n["row"]), index(n["col"])
            if not re.fullmatch(r"[A-Za-z][a-zA-Z0-9_-]*", i) or i in ids or pos in slots:
                raise ValueError(f"duplicate or invalid id/position {i} {pos}")
            if n.get("shape","box") not in ("box","decision","terminal","store","ellipse"):
                raise ValueError("unknown shape")
            if not n["text"].strip():
                raise ValueError("empty node")
            ids[i], labels[i] = pos, []
            slots.add(pos)
        if not nodes:
            raise ValueError("nodes required")
        bands = {}
        for b in s.get("bands", []):
            keys(b, "row text color")
            r = index(b["row"])
            if r in bands or not any(p[0]==r for p in slots):
                raise ValueError("duplicate or empty band")
            bands[r] = b
        for e in edges:
            keys(e, "source target label color dashed route via")
            a, b = e["source"], e["target"]
            if a not in ids or b not in ids or a==b:
                raise ValueError(f"invalid edge {a} -> {b}")
            if e.get("route") in ("left","right") and ids[a][0]==ids[b][0]:
                raise ValueError("same row: use top or bottom instead of left/right")
            if e.get("route") in ("top","bottom") and ids[a][1]==ids[b][1]:
                raise ValueError("same column: use left or right instead of top/bottom")
            labels[a].append(e.get("label","").strip())
            if e.get("route","auto") not in ("auto","left","right","top","bottom","vertical","horizontal"):
                raise ValueError("unknown route")
        for n in nodes:
            out = labels[n["id"]]
            if n.get("shape")=="decision" and (len(set(out))<2 or "" in out or len(set(out))!=len(out)):
                raise ValueError("decision needs at least two distinct labeled outcomes")
        cols = max(c for r,c in slots)+1
        side = 100 if any(e.get("route") in ("left","right") for e in edges) else 0
        width = 2*(pad+side)+cols*w+(cols-1)*gx
    dg = api.Diagram(width)

    def put(cid, text, x,y,b,h, c, style="",size=fs, bold=False, factor=1):
        val, lines = api.html_label(text,b*factor-18,size)
        if lines*size*1.4 > h*factor-6:
            raise ValueError(f"more space needed for {cid}: {text}")
        dg.add(cid,val, f"html=1;whiteSpace=wrap;align=center;verticalAlign=middle;{font}"
               f"fontSize={size};fontColor={c};fontStyle={int(bold)};spacing=3;"+style,x,y,b,h)

    plain="strokeColor=none;fillColor=none;"
    y=pad
    if s.get("title"):
        h=round(2.4*fs)
        put("_title",s["title"],pad,y,width-2*pad,h,api.ink_color(color(0)),plain,round(fs*1.23),True)
        y+=h+12
    if schedule:
        rh=round(fs*3.2)
        for j,p in enumerate(periods):
            put(f"_p{j}",p,pad+w+j*tick,y,tick,rh,api.ink_color(color(0)),plain,bold=True)
        y+=rh
        for j,task in enumerate(s["tasks"]):
            keys(task,"text start end color milestone")
            a,b=index(task["start"]),index(task["end"])
            milestone=task.get("milestone",False)
            if not a<=b<len(periods) or (milestone and a!=b):
                raise ValueError("invalid interval or milestone")
            c=color(task.get("color",j))
            put(f"_t{j}",task["text"],pad,y,w,rh,"#203047",plain)
            for k in range(len(periods)):
                dg.add(f"_grid{j}_{k}","", "fillColor=#F7F9FB;strokeColor=#D6DFE7;",pad+w+k*tick,y,tick,rh)
            x=pad+w+a*tick
            style=f"strokeColor={c};fillColor={api.lighten(c,.44)};strokeWidth=2;"
            if milestone:
                dg.add(f"_bar{j}","",style+"shape=rhombus;",x+tick/2-fs,y+rh/2-fs,2*fs,2*fs)
            else:
                dg.add(f"_bar{j}","",style+"rounded=1;",x+4,y+rh*.24,(b-a+1)*tick-8,rh*.52)
            y+=rh
        return dg.to_xml(y+pad,s.get("name","Timeline")), y+pad

    shapes={"box":"", "terminal":"rounded=1;arcSize=50;", "decision":"shape=rhombus;rounded=0;",
            "store":"shape=cylinder;boundedLbl=1;", "ellipse":"shape=ellipse;"}
    coords={}
    y+=gy if any(e.get("route")=="top" for e in edges) else 0
    for r in sorted(set(r for r,c in slots)):
        row=[n for n in nodes if n["row"]==r]
        band=bands.get(r)
        if band:
            bc=color(band.get("color",r))
            top=y
            y+=round(fs*2.3)
        for n in row:
            shape=n.get("shape","box")
            factor={"decision":.58,"ellipse":.76,"store":.75}.get(shape,1)
            lines=api.html_label(n["text"],w*factor-18,fs)[1]
            h=math.ceil(max(fs*3.1,(lines*fs*1.45+20)/factor))
            if shape=="decision":
                h=max(h,round(w*.53))
            layout[n["id"]]=(factor,h)
        rh=max(layout[n["id"]][1] for n in row)
        if band:
            dg.add(f"_frame{r}","",f"fillColor=none;strokeColor={bc};strokeWidth=2;dashed=1;dashPattern=8 5;",
                   pad+side-12,top,width-2*(pad+side)+24,y-top+rh+14)
            put(f"_band{r}",band["text"],pad+side,top,width-2*(pad+side),y-top,api.ink_color(bc),plain+"align=left;spacingLeft=5;",bold=True)
        for n in row:
            i=n["id"]
            x=pad+side+n["col"]*(w+gx)
            c=color(n.get("color",band.get("color",r) if band else 0))
            factor,h=layout[n["id"]]
            yy=y+(rh-h)/2
            coords[i]=(x+w/2,yy+h/2)
            style=(f"rounded={int(t['rounded'])};strokeWidth={t['stroke']};strokeColor={c};"
                   f"fillColor={api.lighten(c,t['fill'])};"+shapes[n.get("shape","box")])
            put(i,n["text"],x,yy,w,h,"#172638",style,factor=factor)
        y+=rh+(14 if band else 0)+gy
    bottom=y-gy
    height=bottom+pad+(gy if any(e.get("route")=="bottom" for e in edges) else 0)
    tree=dg.to_xml(height,s.get("name","Diagram"))
    root=tree.find(".//root")
    for j,e in enumerate(edges):
        a,b=e["source"],e["target"]
        x,y=coords[a]; u,v=coords[b]
        route=e.get("route","auto")
        pts=[]
        if route in ("left","right"):
            sx=tx=int(route=="right"); sy=ty=.5
            xx=width-pad if sx else pad
            pts=[(xx,y),(xx,v)]
        elif route in ("top","bottom"):
            sy=ty=int(route=="bottom"); sx=tx=.5
            if sy:
                yy=bottom+gy*.65
            else:
                yy=pad+(round(2.4*fs)+12 if s.get("title") else 0)+gy*.32
            pts=[(x,yy),(u,yy)]
        elif route=="vertical" or (route=="auto" and y!=v):
            sy=int(v>y); ty=1-sy; sx=tx=.5
        else:
            sx=int(u>x); tx=1-sx; sy=ty=.5
        if "via" in e:
            pts=e["via"]
        c=color(e["color"]) if "color" in e else t["edge_color"]
        style=(f"edgeStyle=orthogonalEdgeStyle;rounded=1;jettySize=auto;html=0;{font}"
               f"exitX={sx};exitY={sy};entryX={tx};entryY={ty};strokeColor={c};strokeWidth=2;"
               f"endArrow=block;endFill=1;dashed={int(e.get('dashed',False))};"
               f"labelBackgroundColor=#FFFFFF;fontSize={fs};fontColor=#243445;")
        cell=ET.SubElement(root,"mxCell",id=f"_e{j}",parent="1",edge="1",source=a,target=b,
                           value=e.get("label",""),style=style)
        g=ET.SubElement(cell,"mxGeometry",relative="1",**{"as":"geometry"})
        if pts:
            arr=ET.SubElement(g,"Array",**{"as":"points"})
            for xx,yy in pts:
                if not (0<=xx<=width and 0<=yy<=height):
                    raise ValueError("waypoint outside canvas")
                ET.SubElement(arr,"mxPoint",x=str(xx),y=str(yy))
    return tree,height
