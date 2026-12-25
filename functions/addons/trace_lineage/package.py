"""Create an isolated Azure Functions deployment ZIP with no unrelated repo files.

Usage:
  python functions/addons/trace_lineage/package.py --out /tmp/trace-lineage-addon.zip
The archive contains only function code, host.json, requirements and core module.
No credentials or original case outputs are bundled.
"""
from __future__ import annotations
import argparse
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
DEPLOY_FILES = (
    "function_app.py",
    "host.json",
    "requirements.txt",
    "trace_lineage/__init__.py",
    "trace_lineage/lineage.py",
    "trace_lineage/adapter.py",
)

def package(output):
    dest=Path(output).resolve()
    if dest.parent == ROOT or ROOT in dest.parents:
        raise ValueError("Write deployment archive outside the source tree")
    if not all((ROOT / part).is_file() for part in DEPLOY_FILES):
        raise ValueError("Missing required HAIME add-on deployment sources")
    dest.parent.mkdir(parents=True,exist_ok=True)
    with ZipFile(dest, "w", compression=ZIP_DEFLATED) as z:
        for rel in DEPLOY_FILES:
            z.write(ROOT / rel, arcname=rel)
    return dest

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True)
    args=parser.parse_args()
    print(package(args.out))

if __name__=="__main__":
    main()
