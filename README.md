# splitstree

Phylogenetic trees and networks from Python: the algorithms of the
[SplitsTree App](https://github.com/husonlab/splitstree6), with SplitsTree's own answers.

```python
import splitstree as st

chars = st.read("alignment.fasta")             # FASTA, Nexus, Phylip, ... detected
dist = st.hamming_distance(chars)
splits = st.neighbor_net(dist)                  # a split network
splits.plot()                                   # drawn as SplitsTree draws it

tree = st.neighbor_joining(dist)
boot = st.bootstrap_tree(tree, replicates=100)  # knows to resample `chars`
boot.plot(support=True)

print(st.methods(splits, boot))                 # methods paragraph and references
st.write(splits, "network.nex")
```

All **87 SplitsTree algorithms** are here: distances from characters (Hamming, Jukes-Cantor,
K2P, F81, HKY85, GTR, TN93, LogDet, protein ML, ...); split networks (Neighbor-Net, split
decomposition, consensus and super networks, parsimony splits); trees (neighbor joining,
BioNJ, UPGMA, consensus trees, bootstrap); rooted networks (PhyloFusion, Autumn, cluster
networks); haplotype networks (median joining, minimum spanning networks); and the
statistics (delta score, PHI test, Tajima's D, Shapley values, phylogenetic diversity).
Nothing is reimplemented: the package runs SplitsTree's Java code in-process, so the
results are those of the SplitsTree App. The test suite checks this directly for the
bootstrap, against the same analysis built as a SplitsTree workflow.

## Install

```
pip install splitstree                      # the algorithms
pip install "splitstree[all]"               # plus drawing, pandas, networkx and Biopython
```

You also need **Java 17 or later**, of the same architecture as your Python (on an Apple
silicon Mac: an arm64 JDK for an arm64 Python). The easiest way to get one:

```
conda install -c conda-forge openjdk        # or: apt install openjdk-17-jre
brew install --cask temurin@21              # on macOS
winget install Microsoft.OpenJDK.21         # on Windows
```

On Windows, open a new PowerShell window afterwards: one that was already open does not find
the new Java.

The package finds it through `JAVA_HOME`, the `java` on your `PATH`, or (on macOS) every JDK
that `/usr/libexec/java_home` knows about. If it finds none, the error lists everything it
looked at and why each one was rejected.
See [troubleshooting](https://husonlab.github.io/splitstree-py/guide.html#troubleshooting).

On macOS, do not use Apple's own `/usr/bin/python3`: a JVM crashes it. The package says so
rather than crashing. Python from python.org, Homebrew or conda all work.

## The interface

**Data** is one of five classes, each carrying its taxa:

| class | holds | made from |
|---|---|---|
| `Characters` | an alignment | a file, a list of strings, a dict, a Biopython alignment |
| `Distances` | a distance matrix (`.matrix` is numpy) | a file, any square array, a pandas DataFrame |
| `Splits` | weighted bipartitions of the taxa, by label | an algorithm, a file |
| `Trees` | trees and rooted networks, as Newick | a file, Newick strings |
| `Network` | a graph, such as a haplotype network | an algorithm, a file |

**Algorithms** are functions, `st.neighbor_net(dist)`, with every option a keyword argument
(`st.neighbor_net(dist, inference_algorithm="SplitsTree4")`). Each also exists as a class of
its Java name, `st.NeighborNet(...)`, which carries options for reuse and has `.citation`.
`st.list_algorithms("distances")` shows what applies to what; `help(st.NeighborNet)` shows
the options with their defaults. The
[algorithm reference](https://husonlab.github.io/splitstree-py/algorithms.html) lists them all.

**Drawing**: `.plot()` on splits, trees and networks draws with matplotlib, using the
coordinates SplitsTree computes (outline or full split network; rectangular, circular or
radial trees; reticulate edges). `.layout()` gives the coordinates themselves.

**History**: every result remembers how it was made. `st.methods(...)` writes the methods
paragraph SplitsTree would, with the options that differ from their defaults and the full
references. The bootstraps use the same record to replay the analysis on each replicate.

**Interop**: `to_pandas()`, `to_networkx()`, `to_dict()`, `to_biopython()`, `to_matrix()`,
and the matching constructors. Files: `st.read()` and `st.write()` with every format
SplitsTree reads and writes (`st.input_formats()`, `st.output_formats(block)`), the format
detected or taken from the file suffix.

## Learn it

- [`examples/tutorial.ipynb`](https://github.com/husonlab/splitstree-py/blob/main/examples/tutorial.ipynb),
  a Jupyter notebook that runs through everything and reproduces the buttercups Neighbor-Net
  of Bryant & Huson (2023). To open it:

  ```
  pip install "splitstree[notebook]"
  jupyter lab examples/tutorial.ipynb
  ```

  then press Shift+Enter in each cell. GitHub also shows it, with its output, without
  installing anything.
- [`examples/`](https://github.com/husonlab/splitstree-py/tree/main/examples),
  eight short scripts, one per topic: a quick start, trees and bootstrap, split networks,
  haplotype networks, rooted networks, consensus, options and discovery, and getting data
  in and out.
- [The user guide](https://husonlab.github.io/splitstree-py/guide.html): concepts, the JVM,
  files, drawing, reproducibility and troubleshooting.
- `st.datasets` holds nine small bundled datasets, so every example runs as it stands.

## Citing

Cite the SplitsTree App and the methods you used. `st.methods(result)` lists the methods
and their papers:

> D.H. Huson and D. Bryant. The SplitsTree App: interactive analysis and visualization
> using phylogenetic trees and networks. *Nature Methods* 21(10):1773–1774, 2024.

## Version

`st.splitstree_version()` is the SplitsTree release whose jars are bundled, for example
`6.11.0`, and is what the methods text names. `st.__version__` is this package's version.

## Developing

The jars are build artefacts of SplitsTree and are not kept in git. Build
[jloda3](https://github.com/husonlab/jloda3) and
[splitstree6](https://github.com/husonlab/splitstree6), then:

```
python tools/sync_jars.py ~/IdeaProjects/apps/splitstree6   # jars + build.json
python tools/generate.py                                    # algorithms.py + docs/algorithms.md
pip install -e ".[dev]"
pytest                                                      # ~640 tests, about 20 s
```

[docs/development.md](https://github.com/husonlab/splitstree-py/blob/main/docs/development.md)
covers how the package is built, what each test file guards, and how to accept a changed
answer (`pytest --update-golden`).
[docs/publishing.md](https://github.com/husonlab/splitstree-py/blob/main/docs/publishing.md)
covers how the package is released.

## Licence

GPL v3 or later, the same as SplitsTree, whose jars this package distributes.
