"""python -m gdautobind --root SRC --out GEN header.h...

Writes GEN/<header>.gen.h and GEN/<header>.gen.cpp for each header, touching only files whose content changed.
"""

from __future__ import annotations

import argparse
import os
import sys

from .emit import emit_header, emit_source, gen_paths
from .parser import duplicate_gen_names, parse_file
from .tokenizer import ParseError


def write_if_changed(path: str, content: str) -> bool:
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == content:
                return False
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    return True


def generate(header_path: str, root: str, out_dir: str) -> list[str]:
    header = parse_file(header_path, root)
    gen_h, gen_cpp = gen_paths(header, out_dir)
    written = []
    if write_if_changed(gen_h, emit_header(header)):
        written.append(gen_h)
    if write_if_changed(gen_cpp, emit_source(header)):
        written.append(gen_cpp)
    return written


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="gdautobind", description="Generate godot-cpp registration code.")
    ap.add_argument("--root", required=True, help="source root that #include paths are relative to")
    ap.add_argument("--out", required=True, help="directory for generated files")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("headers", nargs="+")
    args = ap.parse_args(argv)
    duplicates = duplicate_gen_names([os.path.relpath(h, args.root) for h in args.headers])
    for name, paths in duplicates:
        print(f"error: {' and '.join(paths)} would both generate {name}; rename one", file=sys.stderr)
    if duplicates:
        return 1
    try:
        for path in args.headers:
            for written in generate(path, args.root, args.out):
                if args.verbose:
                    print(f"gdautobind: wrote {written}")
    except ParseError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
