#!/usr/bin/env python3
"""Copy the SplitsTree jars out of a SplitsTree6 build into splitstree/jars/.

The jars are build artefacts, so they are not in this repository. Build SplitsTree
first (jloda3 then splitstree6), then run this before building a wheel:

    python tools/sync_jars.py ~/IdeaProjects/apps/splitstree6

Only seven jars are needed - the computational path never starts a JavaFX toolkit,
so javafx-controls, -fxml, -web and -media are all left out, and with them most of
the size. See ai/plans/2026-08-17_splitstree-py.md in the splitstree6 repository.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

# (glob, required?) - the glob is against target/ or target/dependency/
WANTED = [
    ("SplitsTree-*.jar", True),
    ("jloda-core-*.jar", True),
    ("jloda-fx-*.jar", True),          # the workflow engine and AService live here
    ("jloda-phylogeny-*.jar", True),
    ("ojalgo-*.jar", True),            # PhyloFusion's NNLS/LP edge-weight fitting
    ("javafx-base-*-*.jar", True),     # properties, i.e. the option system
    ("javafx-graphics-*-*.jar", True), # javafx.concurrent and javafx.geometry.Point2D
    # jloda.fx.window.NotificationManager extends a JavaFX control, and readers call it on
    # their warning paths - NexmlReader does. Without this, reading certain files dies with
    # NoClassDefFoundError: javafx/scene/control/Label. Found by the examples-corpus sweep.
    ("javafx-controls-*-*.jar", True),
    # AutumnAlgorithm uses commons-collections4 LRUMap. Found by the catalogue smoke
    # test, which is the only thing that had ever constructed every algorithm.
    ("commons-collections4-*.jar", True),
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("splitstree6", type=Path, help="a built SplitsTree6 checkout")
    ap.add_argument("--into", type=Path, default=Path(__file__).resolve().parent.parent / "splitstree" / "jars")
    args = ap.parse_args()

    target = args.splitstree6 / "target"
    if not target.is_dir():
        print(f"error: {target} does not exist - build SplitsTree first:\n"
              f"    cd {args.splitstree6} && mvn -o package", file=sys.stderr)
        return 1

    args.into.mkdir(parents=True, exist_ok=True)
    for old in args.into.glob("*.jar"):
        old.unlink()

    total = 0
    for pattern, required in WANTED:
        hits = sorted(target.glob(pattern)) + sorted((target / "dependency").glob(pattern))
        # javafx-*-*.jar deliberately skips the unclassified artifacts, which are
        # ~300-byte stubs; the classes live only in the classified ones.
        if not hits:
            if required:
                print(f"error: nothing matched {pattern} in {target} or {target}/dependency",
                      file=sys.stderr)
                return 1
            continue
        for jar in hits:
            shutil.copy2(jar, args.into / jar.name)
            total += jar.stat().st_size
            print(f"  {jar.name}")

    print(f"\n{len(list(args.into.glob('*.jar')))} jars, {total / 1e6:.1f} MB -> {args.into}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
