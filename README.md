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

Eight jars, 16 MB, bundled in the wheel, and one `py3-none-any` wheel serves every platform. The
jars carry JavaFX native libraries for one platform only, but nothing here starts a graphics
toolkit, so when those libraries cannot be loaded the failure is caught and the computation is
unaffected. That has been tested the hard way: with x86_64 JavaFX jars under an arm64 JVM, every
native fails to load with `UnsatisfiedLinkError` and PhyloFusion still returns the same network,
with the same hybridization number, as the Java application does.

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

Java's `stderr` carries progress chatter from the algorithms, and on a machine whose JavaFX
natives do not match the JVM it also carries a wall of harmless `UnsatisfiedLinkError` noise. A
library should not print any of that, so it is **captured rather than printed** by default -
nothing is lost, and `st.java_messages()` returns it. That is the equivalent of opening the
message window in the SplitsTree application, where this output is not shown either unless you go
looking for it.

```python
st.java_messages()          # everything Java has written to stderr
st.configure(quiet=False)   # or just let it print, as the tools do
```

Exceptions are unaffected either way: JPype turns a thrown Java exception into a Python one, it
does not read stderr. What capture does affect is a stack trace that Java *prints* rather than
throws — that now shows up in `java_messages()`. Making more of those propagate properly is a
SplitsTree-side improvement for later.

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
