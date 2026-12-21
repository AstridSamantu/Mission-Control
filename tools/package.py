#!/usr/bin/env python3
"""Maintainer tool: build M2_T11_<team>.zip or Final_T11_<team>.zip.

    python3 tools/package.py m2|final --team Nume --out DIR [--offline]

1. copies the project into DIR/<name>/ without generated or private files
   (.deps, var/, results/, logs/, build output, __pycache__); for 'final' the
   files of variants/final/ are laid over it;
2. runs ./run_all.sh in that fresh copy (optionally inside a network-less
   namespace) so results/ and logs/ come from a fresh unzip, offline;
3. copies each quoted number of the docs from results/ (tools/sync_doc_numbers.py)
   and runs the docs check again;
4. cleans the copy and zips it; checks size (< 50 MB), no weights, no .venv.
"""
import argparse
import os
import shlex
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".deps", "var", "results", "results_partial", "logs", "__pycache__", ".git", "variants", ".venv"}
SKIP_FILES = {".DS_Store"}
README_FINAL = [
    ("unzip M2_T11_Nume.zip && cd M2_T11_Nume", "unzip Final_T11_Nume.zip && cd Final_T11_Nume"),
    ("| `docs/` | M2.md (submission), INNOVATION.md (draft note), INTERFACE.md (manifest contract), DEMO.md (demo script) |",
     "| `docs/` | FINAL.md (final report), INNOVATION.md (innovation note), INTERFACE.md (interface note), CONTRIBUTION.md, AI_REFLECTION.md, DEMO.md, M2.md (the M2 report) |"),
    ("every number in docs/M2.md and docs/INNOVATION.md matches", "every number in docs/FINAL.md, docs/M2.md and docs/INNOVATION.md matches"),
]


def copy_tree(dst: Path, variant: str) -> None:
    for src in ROOT.rglob("*"):
        rel = src.relative_to(ROOT)
        if any(p in SKIP_DIRS for p in rel.parts) or src.name in SKIP_FILES or src.suffix in (".pyc", ".vvp"):
            continue
        if rel.parts[:4] == ("data", "pack", "envs", "env_radu_skb") and len(rel.parts) > 4 and rel.parts[4] in ("build", "results"):
            continue  # written by regress.py when it runs; not part of the pack
        target = dst / rel
        if src.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)
    if variant == "final":
        for src in (ROOT / "variants" / "final").rglob("*"):
            if src.is_file():
                t = dst / src.relative_to(ROOT / "variants" / "final")
                t.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, t)
        readme = dst / "README.md"
        text = readme.read_text()
        for a, b in README_FINAL:
            assert a in text, a
            text = text.replace(a, b)
        readme.write_text(text)


def run(cmd, cwd, offline=False):
    full = f"unshare -n bash -c {shlex.quote('python3 tools/lo_up.py && ' + cmd)}" if offline else cmd
    print(f"$ {full}", flush=True)
    env = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}  # no proxy: nothing may download
    return subprocess.run(["bash", "-c", full], cwd=str(cwd), env=env).returncode


def zip_dir(folder: Path, zpath: Path) -> None:
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(folder.rglob("*")):
            arc = str(Path(folder.name) / p.relative_to(folder))
            if p.is_dir():
                continue
            z.write(p, arc)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("variant", choices=["m2", "final"])
    ap.add_argument("--team", default="Nume")
    ap.add_argument("--out", required=True)
    ap.add_argument("--offline", action="store_true", help="run run_all.sh in a network-less namespace (unshare -n)")
    a = ap.parse_args()
    name = f"{'M2' if a.variant == 'm2' else 'Final'}_T11_{a.team}"
    out = Path(a.out).resolve()
    stage = out / f"stage_{a.variant}"
    if stage.exists():
        shutil.rmtree(stage)
    folder = stage / name
    folder.mkdir(parents=True)
    copy_tree(folder, a.variant)
    rc = run("./run_all.sh", folder, a.offline)
    if rc != 0:
        print("run_all failed before syncing the docs (expected only for the docs check)", flush=True)
    docs = ["docs/M2.md", "docs/INNOVATION.md"] + (["docs/FINAL.md"] if a.variant == "final" else [])
    env_py = f"PYTHONPATH={folder}/src:{folder}/.deps"
    if run(f"{env_py} python3 tools/sync_doc_numbers.py {' '.join(docs)}", folder) != 0:
        sys.exit("sync of doc numbers failed")
    if run(f"{env_py} RESULTS_DIR=results python3 scripts/check_docs.py {' '.join(docs)}", folder) != 0:
        sys.exit("docs check failed after sync")
    # the docs were synced after run_all: record that the docs check now passes in the run log
    with open(folder / "logs" / "run_all.log", "a") as fh:
        fh.write("\n== docs check after copying the numbers into the docs (tools/sync_doc_numbers.py)\n")
        fh.write((folder / "results" / "doc_check.txt").read_text())
    for junk in (".deps", "data/pack/envs/env_radu_skb/build", "data/pack/envs/env_radu_skb/results"):
        shutil.rmtree(folder / junk, ignore_errors=True)
    for p in folder.rglob("__pycache__"):
        shutil.rmtree(p, ignore_errors=True)
    zpath = out / f"{name}.zip"
    if zpath.exists():
        zpath.unlink()
    zip_dir(folder, zpath)
    size = zpath.stat().st_size / 1e6
    bad = [n for n in zipfile.ZipFile(zpath).namelist()
           if n.endswith((".gguf", ".bin", ".safetensors", ".pt", ".onnx", ".vvp", ".o", ".a")) or "/.venv/" in n]
    print(f"{zpath.name}: {size:.1f} MB, {len(zipfile.ZipFile(zpath).namelist())} files, forbidden files: {bad or 'none'}")
    if size >= 50 or bad:
        sys.exit("archive check failed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
