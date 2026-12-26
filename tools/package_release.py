"""Build the installable Skill and the Python CLI from a strict list of own files."""
import argparse
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

BASE = Path(__file__).resolve().parents[1]
RUNTIME = (
    "scripts/evidence.py", "scripts/motion.py", "scripts/reel.py",
    "assets/index.html", "assets/app.js", "assets/style.css",
    "requirements.txt", "LICENSE",
)
SKILL = RUNTIME + (
    "SKILL.md", "agents/openai.yaml",
    "references/production.md", "references/publishing.md", "references/sources.md",
    "README.md", "docs/screenshots/overview.jpg", "docs/screenshots/timeline.jpg",
    "docs/screenshots/motion.jpg",
)

# Materialize our own templates and modules for the duration of the command.
# Only the explicitly listed files are read. Inputs are always relative to the caller.
BOOT = '''import runpy
import sys
import tempfile
import zipfile
from pathlib import Path

def main():
    sys.dont_write_bytecode = True
    with tempfile.TemporaryDirectory(prefix="event-reel-") as work:
        root = Path(work)
        with zipfile.ZipFile(sys.argv[0]) as z:
            for rel in {files!r}:
                path = root / rel
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(z.read(rel))
        sys.path.insert(0, str(root / "scripts"))
        runpy.run_path(str(root / "scripts/reel.py"), run_name="__main__")

if __name__ == "__main__":
    main()
'''

def write_part(z, name, content):
    part = ZipInfo(name, (2026, 1, 1, 0, 0, 0))
    part.create_system = 3
    part.external_attr = 0o100644 << 16
    z.writestr(part, content, compress_type=ZIP_DEFLATED, compresslevel=9)

def build(out):
    sources = {}
    for name in SKILL:
        original = BASE / name
        if original.resolve() != original or not original.is_file():
            raise SystemExit("Missing or linked release file: " + name)
        data = original.read_bytes()
        sources[name] = data if name.endswith(".jpg") else data.replace(b"\r\n", b"\n")
    out.mkdir(exist_ok=False, parents=True)
    skill = out / "event-reel-skill.zip"
    cli = out / "event-reel.pyz"
    with ZipFile(skill, "x") as z:
        for rel in SKILL:
            write_part(z, "event-reel/" + rel, sources[rel])
    with ZipFile(cli, "x") as z:
        write_part(z, "__main__.py", BOOT.format(files=RUNTIME).encode("utf-8"))
        for rel in RUNTIME:
            write_part(z, rel, sources[rel])
    sums = []
    for path in (skill, cli):
        with ZipFile(path) as z:
            if z.testzip() is not None:
                raise SystemExit("Archive integrity check failed")
        sums.append(sha256(path.read_bytes()).hexdigest() + "  " + path.name)
    (out / "SHA256SUMS.txt").write_bytes(("\n".join(sums) + "\n").encode("ascii"))
    print("\n".join(sums))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="New output directory")
    build(parser.parse_args().out.resolve())
