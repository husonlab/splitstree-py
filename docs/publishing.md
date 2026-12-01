# Making splitstree public

A proposal, written 2026-11-28. The decisions marked **(decide)** are Daniel's.

## Where things stand

| | state |
|---|---|
| repository | `husonlab/splitstree-py` exists and is **private** |
| PyPI name `splitstree` | **free**, on PyPI and TestPyPI (checked 2026-11-28; first checked 2026-08-17) |
| wheel | builds as one `py3-none-any` wheel, about 17 MB, jars and datasets inside |
| one wheel for every platform? | measured: on the first CI run (2026-11-28) the Linux-built jars, JavaFX included, passed the suite on Linux and on macOS arm64, and on Windows all but three tests that assumed POSIX paths (527 and 524 passed; Python 3.13). Locally, an x86_64 Mac Python 3.12 with arm64 JavaFX jars passes it too |
| tests | about 640; the full suite has passed locally on arm64 Python 3.10 and 3.12 (Java 23) and x86_64 Python 3.12 (Java 22); CI runs Linux, macOS and Windows with Python 3.10, 3.13 and 3.14 (Java 21), and Linux with Python 3.12 (Java 17) |
| docs | README, user guide, algorithm reference, eight examples, a tutorial notebook |
| SplitsTree inside | 6.11.1 (the tag, `3f175958`), with jloda3 `217e1f03` in 6.11.1.0rc1; `pyproject.toml` names both |

## The recommendation, in short

1. **PyPI first**, as `splitstree`, built and uploaded by GitHub Actions with *trusted
   publishing* (no API token is stored anywhere), from a tag, after the tests pass on all
   three platforms. TestPyPI one release ahead.
2. **conda-forge second**, because conda solves the one thing pip cannot: Java. A
   conda-forge recipe declares `openjdk >=17` as a dependency, so
   `conda install -c conda-forge splitstree` gives a working installation in one command.
   Bioconda is the alternative home; it is where bioinformaticians look, but it builds on
   conda-forge anyway, and conda-forge has JPype already.
3. **Version numbers that name the SplitsTree inside**: `6.11.1.0`, then `6.11.1.1` for a
   Python-side fix, then `6.12.0.0` with the next SplitsTree. **(decide)** — see below.
4. **A DOI per release** through Zenodo's GitHub integration, and `CITATION.cff` so GitHub
   offers "Cite this repository".
5. Later, a short paper. JOSS (*Journal of Open Source Software*) reviews exactly this kind
   of package, and an application note in *Bioinformatics* is the other usual route.

## Why PyPI, and how

`pip install splitstree` is what a Python user expects to type. The wheel bundles the jars,
so nothing is downloaded at run time and nothing needs compiling. One wheel serves every
platform because no JavaFX native library is ever loaded (measured, see above).

Trusted publishing means PyPI is told once: "releases of `splitstree` come from workflow
`release.yml` in `husonlab/splitstree-py`". After that, a tag publishes, and there is no
token to leak or renew. The workflow (`.github/workflows/release.yml`, written but not yet
enabled):

1. builds jloda3 and splitstree6 **at the tags named in the release**. Never at `main`: a
   release must be rebuildable from its tag;
2. syncs the jars, regenerates `algorithms.py` and **fails if it differs from what is
   committed**, because a release must not publish an API nobody has reviewed;
3. runs the full suite on Linux, macOS and Windows;
4. builds the wheel and sdist, checks them with `twine check`, installs the wheel into a
   clean environment and runs a computation with it;
5. uploads to TestPyPI, and then, for a tag without `rc`, to PyPI.

To enable it (Daniel, on the web):

- make the repository public (or keep it private: trusted publishing works either way, but
  a package whose source cannot be read is a hard sell, and GPL users are entitled to it);
- on pypi.org and test.pypi.org: *Your projects → Publishing → Add a pending publisher*:
  owner `husonlab`, repository `splitstree-py`, workflow `release.yml`, environment `pypi`
  (respectively `testpypi`). A *pending* publisher reserves the name before the first upload;
- in the repository settings, create the environments `pypi` and `testpypi`, and for `pypi`
  require a reviewer, so that publishing needs one click from a person.

## Why conda as well

Java is the one requirement pip cannot satisfy, and the most likely way for an installation
to fail. The JVM must exist, be version 17 or later, and match the architecture of Python.
The package's error message for this is good, but a user who meets it has still failed to
install. With conda the JVM is a dependency like any other.

A conda-forge recipe for a `noarch: python` package is about thirty lines. It is submitted
once as a pull request to `conda-forge/staged-recipes`; after that, a bot opens a pull
request on the feedstock for every new PyPI release. The recipe would take the sdist from
PyPI, so PyPI comes first.

An alternative for pip users: the `jdk4py` package on PyPI ships a whole JDK (Java 25) as
wheels for all five platforms. If JPype can start that JDK, `pip install "splitstree[java]"`
would need nothing else. **Not yet tested**; it is one install and one call to
`st.configure(jvm_path=jdk4py.JAVA_HOME)`. If it works, it should be the recommended pip
route.

## Version numbers (decide)

Two schemes are reasonable:

- **Mirror SplitsTree**: `6.11.1.N`, where `6.11.1` is the SplitsTree release inside and
  `N` counts Python-side releases on top of it. Anyone reproducing an analysis sees at once
  which SplitsTree computed it, which is the question that matters for results: 6.11.0
  changed the answers of NeighborNet, BioNJ and GTR. The cost is that a change to the
  Python interface has no version number of its own.
- **Independent**: `0.1.0`, `0.2.0`, ... with the SplitsTree version reported by
  `st.splitstree_version()` and in the methods text. More conventional for a Python package,
  but two version numbers to keep apart.

The recommendation is to **mirror SplitsTree**. This package has no answers of its own,
only SplitsTree's. Under either scheme, a release contains a **tagged** SplitsTree, never a
build between tags like `6.11.0-3-gdb87ade2`. The release workflow refuses any
other.

## Before the first release

Things to do, roughly in order:

- [x] **Third-party notices in the wheel.** The wheel redistributes jars under other
  licences: OpenJFX (GPL v2 with the Classpath Exception), ojAlgo (MIT), Apache
  Commons Collections (Apache 2.0, with a NOTICE file that must be kept), and jloda (GPL v3).
  Only commons-collections ships its licence inside its jar. `THIRD_PARTY_NOTICES.md` lists
  them and is included in the wheel as a licence file. **Review it**: the OpenJFX and ojAlgo
  licences are as those projects publish them, not as read from the jars.
- [x] **Build the jars from a tagged SplitsTree**, and from a jloda3 commit that is pushed:
  `scripts/release.sh` builds both from GitHub and pins the tag of SplitsTree and the commit
  of jloda3 in `pyproject.toml`, which `release.yml` uses (6.11.1.0rc1: `v6.11.1`, `217e1f03`).
- [ ] **Make the repository public**, and let `tests.yml` run once on all three platforms.
  This also answers open question Q3 of SplitsTree (one wheel or five) for Linux and Windows.
- [ ] **Strip the native libraries from the bundled `javafx-graphics` jar** (plan §8). The
  measurements say they are never loaded. Removing them makes that a guarantee rather
  than an observation, saves 4.9 MB, and means a future code path that *does* need them
  fails on every platform rather than working on one.
- [ ] **Test on somebody else's machine.** CI runners have a clean, known Java. Users do
  not. A colleague with a Windows laptop: `pip install` from TestPyPI, three lines from the
  quick start, paste the output. Their goodwill is worth more than a runner minute, so ask
  once there is something to install. Not with the command that TestPyPI shows, which looks
  for the dependencies there too and finds only an old JPype1. Take them from PyPI, and only
  splitstree from TestPyPI:
  ```
  pip install JPype1 numpy matplotlib
  pip install -i https://test.pypi.org/simple/ --no-deps splitstree
  ```
- [ ] **Decide the version scheme**, and set `version` in `pyproject.toml` and
  `__version__` (today `0.0.1.dev0`).
- [ ] Classifiers: `Development Status :: 4 - Beta`, the supported Python versions, and
  `Operating System :: OS Independent`.

## After it is out

- Announce it on the SplitsTree website and in the manual (a "From Python" chapter: the
  quick start and a link to the notebook).
- Keep the notebook and examples running in CI. They are the documentation most people
  will read.
- Let the weekly `drift` job tell you when a SplitsTree change alters the Python surface.
  Release a new `6.x.y.0` with each SplitsTree release, after updating the golden answers
  deliberately.
- Documentation site: the Markdown in `docs/` reads well on GitHub as it is. A site
  (GitHub Pages with MkDocs, or Read the Docs) can come when there are users asking for one.
