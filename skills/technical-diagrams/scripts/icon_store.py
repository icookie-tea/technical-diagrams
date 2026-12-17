"""Search locally. Only the fetch command may access the network."""
import argparse
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import tempfile
from urllib.request import urlopen
from xml.sax.saxutils import escape

ASSETS = Path(__file__).resolve().parent.parent / "assets"


@lru_cache(maxsize=1)
def index():
    return json.loads((ASSETS / "icon-index.json").read_text(encoding="utf8"))


def cache_dir():
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home()/".cache")
    return Path(os.environ.get("TECHNICAL_DIAGRAMS_ICON_DIR") or base/"technical-diagrams"/"icons").expanduser()


def identify(key):
    provider, _, name = key.partition("-")
    source = index().get(provider)
    if not source or name not in source["hashes"]:
        raise ValueError(f"Unknown icon {key!r}. Use icon_store.py search KEYWORD")
    return provider, name, source


def verify(key, raw):
    _, name, source = identify(key)
    if hashlib.sha256(raw).hexdigest() != source["hashes"][name]:
        raise ValueError(f"SHA-256 mismatch for {key}. Rejecting data.")
    return raw


def path_for(key):
    _, _, source = identify(key)
    version = source["package"].rsplit("@",1)[1]
    return cache_dir()/version/(key+".svg")


def local(key):
    path = path_for(key)
    if not path.is_file():
        raise FileNotFoundError(f"Not cached: {key}. Run python3 scripts/icon_store.py fetch {key}")
    return verify(key,path.read_bytes())


def embed(key, raw, color):
    provider, _, source = identify(key)
    notice = (ASSETS / (provider.upper()+"-LICENSE.txt")).read_text(encoding="utf8")
    text = verify(key,raw).decode("utf-8")
    text = text.replace('stroke="currentColor"', f'stroke="{color or "#243445"}"')
    text = text.replace('stroke-width="2"', 'stroke-width="1.25"')
    credit = escape(source["package"]+" / "+key+"; adjusted stroke.\n"+notice)
    return text.replace("</svg>",f"<metadata>{credit}</metadata>\n</svg>").encode("utf-8")


def fetch(key, folder=None):
    _, name, source = identify(key)
    bundled = ASSETS/"icons"/(key+".svg")
    if bundled.is_file():
        verify(key,bundled.read_bytes())
        return bundled
    path = path_for(key)
    if path.is_file():
        try:
            local(key)
            return path
        except ValueError:
            pass  # explicit fetch can repair a damaged cache entry
    if folder is None:
        url = f"https://cdn.jsdelivr.net/npm/{source['package']}/{source['folder']}/{name}.svg"
        with urlopen(url,timeout=25) as response:
            raw = response.read(256*1024)
    else:
        raw = (folder/(name+".svg")).read_bytes()
    verify(key,raw)
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        temp=Path(f.name)
        f.write(raw)
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    return path


def search(term):
    builtins = {p.stem for p in (ASSETS/"icons").glob("*.svg")}
    keys = {f"{k}-{name}" for k,s in index().items() for name in s["hashes"]}
    for key in sorted(keys | builtins):
        if term.casefold() in key:
            where = "bundled" if key in builtins else "cached" if path_for(key).is_file() else "optional"
            print(f"{where:9} {key}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True,dest="command")
    commands.add_parser("search").add_argument("keyword")
    add = commands.add_parser("fetch")
    add.add_argument("names",nargs="+")
    add.add_argument("--from-dir",type=Path,help="Offline import from a local directory containing upstream SVGs")
    args = parser.parse_args()
    if args.command == "search":
        search(args.keyword)
    else:
        try:
            for key in args.names:
                print(key,fetch(key,args.from_dir))
        except (OSError,ValueError) as error:
            parser.exit(1,f"Icon import failed: {error}\n")
