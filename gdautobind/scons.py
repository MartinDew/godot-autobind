"""SCons integration: GDAutobind(env, "src", "gen") -> list of generated .gen.cpp nodes.

Use from an SConstruct with:
    SConscript("path/to/gdautobind/scons.py", exports="env")
    sources += env.GDAutobind("src", "gen")
"""

import os
import sys

from SCons.Scanner import ScannerBase
from SCons.Errors import UserError
from SCons.Script import Dir, Glob, Import

_HERE = Dir(".").srcnode().abspath
_PACKAGE = os.path.join(_HERE, "gdautobind")

# Annotated headers include their own .gen.h, so scanning them would make the output depend on itself.
_NO_SCAN = ScannerBase(lambda node, env, path: [], name="gdautobind-noscan")


def _annotated_headers(src_dir):
    headers = []
    for dirpath, _, files in os.walk(src_dir):
        for name in sorted(files):
            if not name.endswith((".h", ".hpp")) or name.endswith(".gen.h"):
                continue
            path = os.path.join(dirpath, name)
            with open(path, encoding="utf-8") as f:
                if "GDAUTOCLASS" in f.read():
                    headers.append(path)
    return sorted(headers)


def GDAutobind(env, src_dir, gen_dir):
    src_abs = env.Dir(src_dir).srcnode().abspath
    gen_abs = env.Dir(gen_dir).abspath
    generator_files = Glob(os.path.join(_PACKAGE, "*.py"))
    env.AppendUnique(CPPPATH=[env.Dir(gen_dir), env.Dir(src_dir), env.Dir(os.path.join(_HERE, "include"))])
    sources = []
    headers = _annotated_headers(src_abs)
    by_stem = {}
    for header in headers:
        by_stem.setdefault(os.path.splitext(os.path.basename(header))[0], []).append(os.path.relpath(header, src_abs))
    for stem, paths in sorted(by_stem.items()):
        if len(paths) > 1:
            raise UserError("gdautobind: {} would all generate {}.gen.h; rename one".format(", ".join(paths), stem))
    for header in headers:
        stem = os.path.splitext(os.path.basename(header))[0]
        targets = [os.path.join(gen_abs, stem + ".gen.h"), os.path.join(gen_abs, stem + ".gen.cpp")]
        action = '"{py}" -m gdautobind --root "{root}" --out "{out}" "$SOURCE"'.format(
            py=sys.executable, root=src_abs, out=gen_abs
        )
        nodes = env.Command(
            targets,
            [header] + generator_files,
            action,
            ENV=dict(env["ENV"], PYTHONPATH=_HERE),
            source_scanner=_NO_SCAN,
        )
        env.Depends(nodes, generator_files)
        sources.append(nodes[1])
    return sources


Import("env")
env.AddMethod(GDAutobind)
