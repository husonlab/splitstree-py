# splitstree

The [SplitsTree](https://github.com/husonlab/splitstree6) algorithms — phylogenetic trees and
networks — from Python.

> **Status: early.** This is the JVM bootstrap only. No algorithm surface exists yet; the data
> blocks and the generated algorithm API are the next steps. See
> `ai/plans/2026-08-17_splitstree-py.md` in the splitstree6 repository for the plan.

## How it works

SplitsTree is written in Java. This package does not reimplement any of it: it starts a JVM in
this process with [JPype](https://jpype.readthedocs.io) and calls the algorithms directly. They
are plain Java, they need no graphical toolkit, and the answers are bit-identical to the ones the
SplitsTree application gives.

Seven jars, 13 MB, bundled in the wheel. Because nothing ever starts a JavaFX toolkit, the
platform-specific parts of those jars are never loaded, so one `py3-none-any` wheel serves every
platform.

## Requirements

- Python 3.9+
- **A Java 17+ runtime whose architecture matches your Python interpreter.** The JVM is loaded
  into the Python process, so an x86_64 JVM cannot be used from an arm64 Python, or the reverse.
  If none is found, the error says exactly where it looked and what to install.

```
conda install -c conda-forge openjdk        # the easiest route
```

## Use

```python
import splitstree as st

st.configure(heap="4G", threads=8)     # optional; must precede the first call
st.start()

print(st.jvm())                        # which JVM was chosen
print(st.splitstree_version())         # which SplitsTree the jars came from
```

A process gets one JVM, once — JPype cannot restart it — so `configure()` raises rather than
silently doing nothing if called too late.

Java's `stderr` carries progress chatter from the algorithms. `st.configure(quiet=True)` silences
it. It is off by default because it would also swallow stack traces that Java prints rather than
throws; exceptions are unaffected either way, since JPype turns a thrown Java exception into a
Python one.

## Developing

The jars are build artefacts and are not in this repository. Build SplitsTree, then:

```
python tools/sync_jars.py ~/IdeaProjects/apps/splitstree6
pip install -e ".[dev]"
pytest
```

`$SPLITSTREE_JARS` points at a jar directory if you would rather not copy them in.

## Licence

GPL v3, the same as SplitsTree, whose jars this package distributes.
