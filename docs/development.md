# Developing splitstree

## Layout

| path | what | written by |
|---|---|---|
| `splitstree/_jvm.py` | finding a Java of the right version and architecture, starting it once, capturing stderr | hand |
| `splitstree/blocks.py` | `Characters`, `Distances`, `Splits`, `Trees`, `Network`, `Report`: wrappers over the Java blocks | hand |
| `splitstree/_convert.py` | bulk numpy ↔ Java array conversion; one-based ↔ zero-based | hand |
| `splitstree/_algorithm.py` | the base of every algorithm: options, running, errors, history | hand |
| `splitstree/_bootstrap.py` | the three bootstraps, which need an alignment and a pipeline | hand |
| `splitstree/algorithms.py` | one class and one function per SplitsTree algorithm | **generated** |
| `splitstree/provenance.py` | history, methods text, citations | hand |
| `splitstree/layout.py`, `plot.py` | coordinates from SplitsTree's layout routines; matplotlib drawing | hand |
| `splitstree/io.py` | `read`, `write`, format detection, all asked of SplitsTree | hand |
| `splitstree/datasets.py`, `data/` | the bundled example datasets | hand, copied from SplitsTree `examples/` |
| `splitstree/jars/` | the SplitsTree jars and `build.json` | `tools/sync_jars.py`, not in git |
| `docs/algorithms.md` | the algorithm reference | **generated** |
| `examples/tutorial.ipynb` | the tutorial notebook, with its output | **generated** by `tools/build_notebook.py` |

Three rules hold throughout:

- **Nothing is computed in Python.** The package converts, validates and presents. A
  distance, a split weight or a layout coordinate computed in numpy would be a second
  implementation, and one of the two would be wrong.
- **No one-based index reaches the user.** SplitsTree numbers taxa, splits and trees from
  one. The conversion happens once, in `_convert.py` and the block classes.
- **Bulk, never element-wise.** A matrix crosses the boundary in one call. Element-wise,
  a 1000-taxon matrix is a million JNI calls.

## Building against a new SplitsTree

```
cd ~/IdeaProjects/apps/jloda3 && mvn -q -DskipTests install
cd ~/IdeaProjects/apps/splitstree6 && mvn -q -DskipTests package
cd ~/PycharmProjects/splitstree-py
python tools/sync_jars.py ~/IdeaProjects/apps/splitstree6    # jars and build.json
python tools/generate.py                                     # algorithms.py, docs/algorithms.md
pytest
```

`sync_jars.py` copies the nine jars the computation needs (17 MB, against 76 MB for all of
SplitsTree's dependencies). It also records in `build.json` which SplitsTree it was, from
`git describe` against the release tags (`6.11.0`, or `6.11.0-2-g284f6249` for two commits
past it), plus the jloda3 commit. At start-up the package passes that to Java as
`-Dapp.version`, which is what `Version.VERSION` reads. A plain `mvn package` jar would
otherwise call itself `1.0.0-SNAPSHOT`.

`generate.py` scans the SplitsTree jar for every non-abstract `Algorithm`, instantiates each
one, and asks it for its input and output, options, defaults, legal values, tooltips and
citation. The answers are written as Python, and also as the algorithm reference. The
output is committed, so regenerating gives a reviewable diff: a renamed option shows up as
a changed signature. The generator refuses to run if the snake_case names are not one-to-one,
or if an algorithm has user defaults loaded (the GUI's "Remember Settings"), so that one
user's preferences never become the published defaults.

The weekly CI job `drift` regenerates against SplitsTree's `main` and fails when the
result differs from what is committed.

## The tests

`pytest` runs about 640 tests in about 20 s. `pytest -m "not slow"` skips the example
scripts and the notebook.

| file | guards |
|---|---|
| `test_jvm.py` | JVM discovery (architecture, version, macOS `java_home -X`), `configure` after start, stderr capture, the refusal of Apple's Python |
| `test_blocks.py` | every block round-trips bit-exactly; validation names the offending entry; no element-wise transfer (a 1000 × 1000 round trip under 0.5 s) |
| `test_io.py` | every writer for every block, read back where readable; Nexus written complete; with `SPLITSTREE_EXAMPLES` set, the whole SplitsTree `examples/` corpus |
| `test_algorithms.py` | the generated surface (87 algorithms, snake_case, options); **77 of the 87 algorithms run** on at least one canonical input; the three bootstraps are tested in `test_bootstrap.py`, and seven are never run: four that call an external program, `Mash` (no genomes input), `ILSContractor` and `LooseAndLacy` |
| `test_bootstrap.py` | the bootstraps: arguments, history, reproducibility, and **agreement with the same analysis built as a SplitsTree workflow** |
| `test_interface.py` | datasets, history and methods text, layouts and drawing, conversions, array options, error conversion |
| `test_golden.py` | **recorded answers** of 37 analyses on the bundled data |
| `test_examples.py` | every example script and the notebook run as they stand |

### When a golden answer changes

`test_golden.py` compares the results of the main analyses with
`tests/golden/answers.json`. It fails whenever SplitsTree gives a different answer: a
different split set, fit, tree or network size. That is often intended. 6.11.0 changed
NeighborNet, BioNJ, GTR and others on purpose. Then:

```
pytest tests/test_golden.py --update-golden
git diff tests/golden/answers.json        # read it: which answers changed, and how
```

Commit the new answers with a message saying which SplitsTree change caused them. Never
update the file to make a failure go away unread. It is the only record of what SplitsTree
used to compute.

### When an algorithm will not run

The smoke test in `test_algorithms.py` tries each algorithm on the canonical inputs in
`conftest.py` until one is accepted. If none is, the test fails and lists each input with
the reason it was refused. Either add an input that suits it, or list the algorithm in
`NEEDS_OTHER_INPUT` with the reason (as for `ILSContractor`, which needs at least ten rooted
gene trees).

## The notebook

`examples/tutorial.ipynb` is generated, so edit `tools/build_notebook.py`, then:

```
python tools/build_notebook.py
```

This writes the notebook and runs it, so that it is committed with its output and GitHub
shows the figures. A test fails if the notebook and its source disagree.

## Making a release

A version is `X.Y.Z.N`: `X.Y.Z` is the SplitsTree inside, which is what decides the answers,
and `N` counts the Python releases based on it. A release always contains a tagged
SplitsTree.

1. Describe the release under `## Unreleased` in `CHANGELOG.md`, commit, push, and wait until
   the tests are green on all platforms.
2. `scripts/release.sh --rc` makes a release candidate. It builds the latest SplitsTree release
   and the `main` of jloda3 from GitHub, notes both in `pyproject.toml`, regenerates the
   algorithms, runs the tests, asks, and then commits, tags and pushes. The tag starts
   `release.yml`, which builds and tests everything again, tries the wheel on Linux, macOS and
   Windows, and uploads it to TestPyPI. `--dry-run` stops before the commit.
3. Try the candidate on somebody else's machine.
4. `scripts/release.sh` makes the release: the same, and then PyPI, once the job `pypi` has
   been approved on GitHub. A version on PyPI cannot be replaced. A mistake is corrected by the
   next `N`.

To install a candidate, take the dependencies from PyPI and only splitstree from TestPyPI (the
command that TestPyPI shows looks for both there and finds only an old JPype1). Give the
version, since pip otherwise keeps a candidate that is already installed. For up to ten
minutes after the upload it may not be found.

```
pip install JPype1 numpy matplotlib
pip install -i https://test.pypi.org/simple/ --no-deps splitstree==X.Y.Z.NrcM
python -c "import splitstree as st; print(st.neighbor_net(st.hamming_distance(st.datasets.load('primates'))))"
```

Nothing is uploaded with a token. The set-up that makes this work was done once:

- pypi.org and test.pypi.org each have a *trusted publisher* for the project: owner `husonlab`,
  repository `splitstree-py`, workflow `release.yml`, environment `pypi` and `testpypi`.
- The repository has the environments `testpypi` and `pypi`, the latter with a required
  reviewer. That is the approval in step 4.

The wheel is one `py3-none-any` for every platform, because no native library of JavaFX is
ever loaded. The jars in it come under several licences: when they change, so must
`THIRD_PARTY_NOTICES.md`.

## Things that are SplitsTree's to fix

Found while building this package; worked around here, reported to SplitsTree:

- The Nexus `TREES` reader does not set `reticulated` for a network in extended Newick
  (the Newick reader does), so `lsa_tree` and others refuse a network read from a `.nex`
  file.
- `Algorithm.stampNetworkType` runs only inside the workflow. `_algorithm.py` repeats it
  so that a network computed here has the same type as in the GUI.
- An `IUsesCharacters` algorithm finds its alignment by walking up the workflow. Here the
  block's history supplies it.
- 23 algorithms have no citation, so each is missing from any methods text (listed in
  `docs/algorithms.md` as "No citation recorded").
