"""Rebuild optional icon hashes from pinned, local npm tarballs without extracting them."""
import base64
import hashlib
import json
from pathlib import Path
import re
import sys
import tarfile

ASSETS = Path(__file__).resolve().parents[1] / "skills/technical-diagrams/assets"
PINS = {
    "tabler": ("@tabler/icons@3.59.0", "icons/outline", "NKtHK6GgS2Q6ZwG7PuWyW4omrB57EgxfU202OM6SH6HYff176egrf9k990Q9Ccz7FODPfEMMaA+iPqN6jNiM+w=="),
    "lucide": ("lucide-static@1.94.0", "icons", "g/BZwgqPboPZwtf7CUJgHCK//zBBzVB4xbFRSBEgY6vad5fFY+YkgIWvRtsxQHnW8QM1WlAkrL/wD48xk8QmuQ==")
}


def build(source, path):
    package, folder, expected = PINS[source]
    if hashlib.sha512(path.read_bytes()).digest() != base64.b64decode(expected):
        raise ValueError(f"wrong npm archive for {package}")
    icons = {}
    with tarfile.open(path) as archive:
        license_data = archive.extractfile("package/LICENSE").read()
        for item in archive:
            if not item.isfile() or str(Path(item.name).parent) != "package/" + folder:
                continue
            name = Path(item.name).stem
            if item.name.endswith(".svg") and re.fullmatch("[a-z0-9-]+", name):
                icons[name] = hashlib.sha256(archive.extractfile(item).read()).hexdigest()
    if not icons:
        raise ValueError("no matching icons")
    print(source, len(icons))
    (ASSETS / (source.upper()+"-LICENSE.txt")).write_bytes(license_data)
    return dict(package=package, folder=folder, hashes=dict(sorted(icons.items())))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: build_icon_index.py tabler.tgz lucide.tgz")
    sources = {k:build(k,Path(p)) for k,p in zip(PINS,sys.argv[1:])}
    (ASSETS / "icon-index.json").write_text(json.dumps(sources, indent=2)+"\n",encoding="utf-8")
