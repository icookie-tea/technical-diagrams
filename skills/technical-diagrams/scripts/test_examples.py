"""Run from any directory with python3 scripts/test_examples.py."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from render_plan import render, ROOT

EXAMPLES = ROOT / "assets" / "examples"


def example(name):
    return json.loads((EXAMPLES / (name + ".json")).read_text(encoding="utf8"))


def check(tree, width=155):
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "diagram.drawio"
        tree.write(f, encoding="utf-8")
        return subprocess.run([sys.executable, str(ROOT/"scripts"/"check_plan.py"), str(f),
                               "--strict", "--width-mm", str(width)], capture_output=True, text=True)


class DiagramTest(unittest.TestCase):
    def test_icon_catalog(self):
        from render_plan import list_icons, image_data_uri
        import base64
        catalog=(ROOT/"references/icons.md").read_text(encoding="utf8")
        for icon in list_icons():
            with self.subTest(icon=icon):
                self.assertIn(f"`{icon}`", catalog)
                raw=base64.b64decode(image_data_uri(icon,"#204050",EXAMPLES).split(",",1)[1])
                self.assertNotIn(b"{{color}}",raw)
                tag=ET.fromstring(raw)
                if icon.startswith("tabler-"):
                    self.assertEqual(tag.get("viewBox"),"0 0 24 24")
                    self.assertEqual(tag.get("stroke"),"#204050")
                    self.assertIn((ROOT/"assets/TABLER-LICENSE.txt").read_bytes(),raw)
                else:
                    self.assertEqual(tag.get("viewBox"),"0 0 64 64")

    def test_optional_icons(self):
        import os
        from unittest.mock import patch
        import icon_store
        from render_plan import image_data_uri
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,{"TECHNICAL_DIAGRAMS_ICON_DIR":folder}), patch.object(icon_store,"urlopen") as download:
            tmp=Path(folder)
            # Reuse a bundled file as a fixture for the cache path.
            source=ROOT/"assets/icons/tabler-cloud-rain.svg"
            (tmp/"cloud-rain.svg").write_bytes(source.read_bytes())
            key="tabler-cloud-rain"
            with patch.object(icon_store,"ASSETS",tmp):
                icon_store.fetch(key, tmp)
                cached=icon_store.path_for(key)
                self.assertEqual(cached.read_bytes(),source.read_bytes())
                icon_store.fetch(key)
                cached.write_bytes(b"damaged")
                with self.assertRaises(ValueError):
                    icon_store.local(key)
                icon_store.fetch(key,tmp)
                self.assertEqual(icon_store.local(key),source.read_bytes())
            for key in ("lucide-waves","tabler-lifebuoy"):
                with self.assertRaises(FileNotFoundError):
                    image_data_uri(key,"#556677",tmp)
                name=key.split("-",1)[1]
                (tmp/(name+".svg")).write_bytes(b"<svg/>")
                with self.assertRaises(ValueError):
                    icon_store.fetch(key,tmp)
                self.assertFalse(icon_store.path_for(key).exists())
            with self.assertRaises(ValueError):
                icon_store.fetch("lucide-../../escape")
            download.assert_not_called()

    def test_icon_index(self):
        import icon_store
        for provider,spec in icon_store.index().items():
            self.assertTrue((ROOT/"assets"/(provider.upper()+"-LICENSE.txt")).is_file())
            for key,digest in spec["hashes"].items():
                self.assertRegex(key,r"^[a-z0-9-]+$")
                self.assertRegex(digest,r"^[a-f0-9]{64}$")

    def test_gallery(self):
        pages = ET.parse(ROOT / "assets/gallery.drawio").findall("diagram")
        self.assertEqual(len(pages),len({p.get("id") for p in pages}))
        self.assertTrue(all(p.find("mxGraphModel/root") is not None for p in pages))
        self.assertTrue({p.stem for p in EXAMPLES.glob("*.json")} <= {p.get("id") for p in pages})

    def test_examples(self):
        for path in sorted(EXAMPLES.glob("*.json")):
            with self.subTest(path=path.name):
                spec = example(path.stem)
                tree, _ = render(spec, EXAMPLES)
                result = check(tree)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                if spec.get("kind") == "graph":
                    links = tree.findall('.//mxCell[@edge="1"]')
                    self.assertEqual([(e.get("source"),e.get("target"),e.get("value")) for e in links],
                                     [(e["source"],e["target"],e.get("label","")) for e in spec["edges"]])
                    self.assertTrue(all(tree.find(f'.//mxCell[@id="{n["id"]}"]') is not None
                                        for n in spec["nodes"]))
                if spec.get("kind") == "timeline":
                    bars = [n for n in tree.iter("mxCell") if n.get("id").startswith("_bar")]
                    self.assertEqual(len(bars), len(spec["tasks"]))
                    self.assertIn("rhombus", bars[-1].get("style"))

    def test_inset_geometry(self):
        spec = example("features")
        tree, _ = render(spec, EXAMPLES)
        tiles = [c for c in tree.iter("mxCell") if "_body_0_" in c.get("id") and
                 c.get("id").split("_")[-1].isdigit()]
        self.assertEqual(len(tiles), 25)
        self.assertTrue(all(c.get("vertex")=="1" for c in tiles))
        self.assertEqual(sum("shape=cube;" in c.get("style","") for c in tree.iter("mxCell")),1)
        widths=[float(c.find("mxGeometry").get("width")) for c in tree.iter("mxCell")
                if c.get("id").endswith("_bg")]
        self.assertGreater(widths[1], 2*widths[0])
        self.assertTrue(all("shape=image" not in c.get("style","") for c in tree.iter("mxCell")))

    def test_invalid_insets(self):
        for changes in ({"mode":"measurement"}, {"cols":0}, {"rows":40},
                        {"values":[1,2]}, {"type":"unknown"}, {"caption_position":"up"}):
            spec=example("features")
            spec["sections"][0]["columns"][1]["body"]["children"][0].update(changes)
            with self.assertRaises(ValueError):
                render(spec, EXAMPLES)
        spec=example("coupling")
        spec["sections"][0]["columns"][1]["items"]=["hidden"]
        with self.assertRaises(ValueError):
            render(spec, EXAMPLES)

    def test_image_roundtrip(self):
        import base64
        import zlib
        from urllib.parse import quote
        from extract_insets import extract
        tree,_=render(example("media"), EXAMPLES)
        page=tree.find("diagram")
        raw=quote(ET.tostring(page[0],encoding="unicode")).encode()
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp)/"media.drawio"
            tree.write(f,encoding="utf-8")
            self.assertEqual(extract(f,Path(tmp)/"a"),4)
            page.remove(page[0])
            page.text=base64.b64encode(zlib.compress(raw)[2:-4]).decode()
            tree.write(f,encoding="utf-8")
            self.assertEqual(extract(f,Path(tmp)/"b"),4)
            for p in (Path(tmp)/"a").iterdir():
                self.assertEqual(p.read_bytes(),(Path(tmp)/"b"/p.name).read_bytes())
            with self.assertRaises(FileExistsError):
                extract(f,Path(tmp)/"b")

    def test_classic_print_and_conflict(self):
        spec = json.loads((ROOT/"assets"/"example-plan.json").read_text(encoding="utf8"))
        tree, _ = render(spec, EXAMPLES)
        self.assertIn("text below", check(tree).stdout)
        spec["sections"][1]["columns"] = [{"title":"must not disappear"}]
        with self.assertRaises(ValueError):
            render(spec, EXAMPLES)

    def test_invalid_plans(self):
        for name, field, value in [
            ("review","edges",[]), ("review","edges",[{"source":"a","target":"missing"}]),
            ("layers","edge",[]), ("timeline","tasks",[{"text":"x","start":3,"end":1}])
        ]:
            with self.subTest(name=name, field=field):
                with self.assertRaises(ValueError):
                    render(dict(example(name), **{field:value}), EXAMPLES)

    def test_crossing_and_broken_edge(self):
        spec = example("review")
        spec["edges"].append({"source":"a","target":"c"})
        tree, _ = render(spec, EXAMPLES)
        self.assertIn("crosses b",check(tree).stdout)
        tree.find('.//mxCell[@edge="1"]').set("target","not_a_node")
        self.assertIn("broken connector",check(tree).stdout)


if __name__ == "__main__":
    unittest.main()
