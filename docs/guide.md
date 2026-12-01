# User guide

- [How it works](#how-it-works)
- [Data](#data)
- [Algorithms and options](#algorithms-and-options)
- [History, methods text and citations](#history-methods-text-and-citations)
- [Bootstrapping](#bootstrapping)
- [Drawing](#drawing)
- [Files](#files)
- [Getting data in and out](#getting-data-in-and-out)
- [The Java virtual machine](#the-java-virtual-machine)
- [Errors](#errors)
- [Troubleshooting](#troubleshooting)

## How it works

SplitsTree is written in Java. This package does not reimplement it: it starts a Java
virtual machine inside the Python process, through [JPype](https://jpype.readthedocs.io),
and calls SplitsTree's algorithms directly. The algorithms need no graphical toolkit, so
nothing opens a window. Data crosses between Python and Java in bulk (a 1000 × 1000
distance matrix takes milliseconds), and the answers are the ones the SplitsTree App gives.

The JVM starts on the first call that needs it, about a fifth of a second, once per process.

## Data

Five classes hold data, each carrying its taxa, so that an algorithm needs only one
argument:

```python
chars = st.Characters(["ACGTT", "ACGTA", "TCGTA"], ["a", "b", "c"], datatype="DNA")
dist = st.Distances(np.array(...), ["a", "b", "c"])   # validated: square, symmetric, ...
trees = st.Trees(["((a,b),c);", "((a,c),b);"])
```

`Splits` and `Network` are made by algorithms or read from files.

Without `datatype=`, SplitsTree infers the type, the symbols and the missing character
from the sequences, exactly as when it reads a FASTA file. Presence/absence data
in 0 and 1 comes out as `Unknown`, there as here, and several algorithms then refuse it
(Jaccard, Dice, gene content and gene sharing, the two restriction-site distances,
`binary_to_splits`): give `datatype="Standard"` for such data.

A given `datatype=` replaces the inferred type and brings its own symbols. In DNA and RNA
whose only other letter is N, N is the missing character, given or inferred; in a protein it
is asparagine. `Standard` has the symbols 0 and 1: LogDet, Jaccard and Dice refuse data with
further states, and `base_freq_distance` counts only those two.

| | what you get |
|---|---|
| `block.taxa` | the taxa, a sequence of labels; `taxa[0]` is the first |
| `chars.sequences`, `chars.nchar`, `chars.datatype` | the alignment |
| `dist.matrix` | a read-only `(n, n)` numpy array; `dist.distance("a", "b")` |
| `splits[i]` | a `Split`: `.a` and `.b` are frozensets of labels, `.weight`, `.confidence` |
| `splits.cycle`, `splits.fit`, `splits.compatibility` | the circular ordering and the fit |
| `trees[i]` | tree `i` as Newick; `.rooted`, `.reticulated`, `.partial` |
| `network.n_nodes`, `.n_edges`, `.network_type` | a network's size and kind |

**Indices are zero-based** and taxa are identified by their **labels**. SplitsTree numbers
everything from one, as Nexus does, but that numbering never reaches Python.

`dist.subset(labels)` and `chars.subset(labels)` keep only some taxa. The sequences keep
everything else: type, symbols, missing and gap character, site weights and labels.

## Algorithms and options

Each SplitsTree algorithm is a function with a snake_case name and a class with its Java
name:

```python
splits = st.neighbor_net(dist)                                # function: run once
nnet = st.NeighborNet(inference_algorithm="SplitsTree4")      # class: carries options
splits = nnet(dist)
nnet.citation
```

Every option is a keyword argument. An option you leave out takes SplitsTree's default,
which `help()` shows for each, along with what the option means and which values it
takes. A wrong option name, or a value that is not one of the choices, raises an error
listing the valid ones. Options that hold a vector or a matrix (GTR's rate matrix, base
frequencies, an outgroup) take a Python list or a numpy array.

To find an algorithm:

```python
st.list_algorithms()                       # all of them
st.list_algorithms("trees")                # those taking trees
st.list_algorithms("distances", "splits")  # distances -> splits
```

The [algorithm reference](algorithms.md) lists every algorithm with its options, defaults
and citation.

**Reports.** Twelve algorithms compute a statistic rather than data: delta score, PHI test,
Tajima's D, Shapley values, phylogenetic diversity, Robinson-Foulds distances, and others.
They return the text SplitsTree shows, as a `str`.

## History, methods text and citations

Every result remembers the step that produced it: the file it was read from, or the
algorithm (with its options) and the block it was applied to.

```python
for step in splits.history():
    print(step)
# Step(read 'primates.nex')
# Step(HammingDistance() on Characters(12 taxa x 898 sites, DNA))
# Step(NeighborNet() on Distances(12 taxa))
```

From that, `st.methods(...)` writes a methods paragraph in the words SplitsTree uses for
its own: one sentence per step, naming each option that differs from its default, with
citation keys and then the full references. Pass all the results you report; shared steps
are described once.

```python
print(st.methods(splits, tree))
st.citations(splits)                       # {"Bryant & Moulton 2004": "D. Bryant ...", ...}
```

A block you build in Python, or a subset, starts a new history.

## Bootstrapping

A bootstrap resamples the *original alignment* and recomputes the whole chain of
algorithms for each replicate, so it needs more than its input. If the input was computed
from an alignment in this session, its history supplies both:

```python
tree = st.neighbor_joining(st.k2p_distance(chars))
boot = st.bootstrap_tree(tree, replicates=1000, random_seed=1)
```

Each replicate takes the same steps (K2P distances, then neighbor joining) with the same
options. For a tree that was read from a file, say what produced it:

```python
boot = st.bootstrap_tree(tree, characters=chars,
                         pipeline=[st.K2PDistance(), st.NeighborJoining()], replicates=1000)
```

A stated pipeline must be the one that really produced the tree. Nothing can check that,
which is why the history, when there is one, is the better source.

There are three bootstraps. `bootstrap_tree` puts support values on a tree's nodes.
`bootstrap_tree_splits` gives the tree's splits, each with a confidence.
`bootstrap_splits` puts confidences on a split network. At a given `random_seed` the
support values are reproducible. The **order** of the splits is not, so compare them by
split, not by position.

## Drawing

`.plot()` on splits, trees and networks draws with matplotlib (`pip install
"splitstree[plot]"`) and returns the matplotlib axes. The geometry is SplitsTree's: the
coordinates come from the same layout routines the SplitsTree App uses.

```python
splits.plot()                              # outline, SplitsTree's default
splits.plot(method="splits")               # the full split network, parallel edges per split
splits.plot(highlight=[3, 7])              # some splits in colour
tree.plot(layout="radial")                 # rectangular, circular, radial, triangular
tree.plot(scaling="early_branching")       # a cladogram; default is to scale
boot.plot(support=True)                    # support values on internal nodes
network.plot()                             # haplotype and distance networks
x.plot(labels={"QXE46331.1": "Ranunculus japonicus"})   # show other names
x.plot(ax=my_axes, title="...")            # draw into your own figure
```

What SplitsTree's views add on top of the geometry is not here: curved edges, label
placement that avoids overlaps, and interactive editing. For a figure to publish, the
SplitsTree App is still the tool. Write the result with `st.write(splits, "x.nex")` and
open it there.

`.layout()` returns the coordinates themselves, as numpy arrays: node `points`, `edges`,
the `taxa` at each node, the split each edge represents, and the outline's loops. Use it to
draw with something else.

## Files

```python
block = st.read("data.fasta")                  # kind of data and format are detected
st.read("data.txt", format="Phylip")           # or name the format
st.read_characters("data.nex")                 # fail unless it holds an alignment
st.write(splits, "out.nex")                    # format from the suffix, else Nexus
st.write(tree, "out.tre", format="Newick")
st.input_formats(), st.output_formats(splits)
st.detect("mystery.dat")                       # ('CharactersBlock', 'FastA')
```

Nexus is written as a complete file (`#nexus`, a TAXA block and the data), which
SplitsTree and other programs read back. `prepend_taxa=False` gives the bare block.

`st.datasets` holds nine small example datasets: `st.datasets.info()` describes them,
`st.datasets.load(name)` reads one, and `st.datasets.path(name)` gives its file.

## Getting data in and out

| | in | out |
|---|---|---|
| numpy | `Distances(array, labels)` | `dist.matrix`, `splits.to_matrix()`, `splits.weights()` |
| pandas | `Distances.from_pandas(df)` | `dist.to_pandas()`, `splits.to_pandas()` |
| dict | `Characters.from_dict({...})` | `chars.to_dict()` |
| Biopython | `Characters.from_biopython(alignment)` | `chars.to_biopython()` |
| networkx | | `splits.to_networkx()`, `trees.to_networkx(i)`, `network.to_networkx()` |
| Newick | `Trees([...])` | `trees.newick`, `trees[i]` |

A haplotype network converted to networkx has the sequence of each node as `states` and
the one-based alignment positions that differ across each edge as `sites`.

## The Java virtual machine

```python
st.configure(heap="8G", threads=8)        # before the first call
st.start()                                # optional: start now rather than on first use
st.jvm()                                  # which JVM was chosen
```

A process gets **one JVM, once**: it cannot be restarted or given more memory later. So
`configure()` raises an error if the JVM is already running. In a notebook, call it in
the first cell, or restart the kernel.

`configure()` options: `heap` (the JVM's `-Xmx`), `threads` (cores SplitsTree may use),
`jvm_path` (a Java home to use, skipping the search), `jars` (a directory of SplitsTree
jars to use instead of the bundled ones), `extra_classpath`, and `quiet`.

The algorithms print progress messages to Java's error stream. With `quiet` (the default)
these are kept rather than printed, and `st.java_messages()` returns them.
`configure(quiet=False)` lets them through.

## Errors

- `st.SplitsTreeError` is the base of everything this package raises on purpose. When
  SplitsTree rejects an input ("too few trees", "some input trees have incomplete taxa",
  "not applicable to this input"), the message is SplitsTree's and the Java exception is
  kept as `__cause__`.
- `ValueError` means bad data or an option value outside its choices. `TypeError` means the
  wrong kind of block (`neighbor_net` given trees) or an unknown option.
- `st.JvmNotFoundError` means no usable Java. Its message lists every place searched and
  why each candidate was rejected.

## Troubleshooting

**"No usable Java runtime found."** Install a JDK 17 or later of the same architecture as
your Python (`python -c "import platform; print(platform.machine())"`), and point
`JAVA_HOME` at it, or pass `st.configure(jvm_path=...)`. On an Apple silicon Mac, an x86_64
Python (Rosetta) needs an x86_64 JDK, and an arm64 Python an arm64 one.

**"This is Apple's own Python."** `/usr/bin/python3` on macOS is Apple's Python. Starting a
JVM in it crashes the process outright: measured with OpenJDK 23 on Apple silicon, a SIGBUS
in the JVM's JIT. Use Python from python.org, Homebrew or conda.
`SPLITSTREE_ALLOW_APPLE_PYTHON=1` lets you try anyway.

**"The JVM is already running" from `configure()`.** It must be called before anything
else in the process. Restart the Python session or notebook kernel.

**In R, through reticulate.** Positions count from zero there too: `s[[0]]` is the first
split. Where a list is expected, one name or one Newick string may be given as it is, any
other single value as a list (`s$plot(highlight = list(0L))`). Ctrl-C brings the prompt back
once the call that is running has returned. `parallel::mclapply` cannot be used: it forks R,
and a JVM does not survive that (it hangs, or returns `NULL`). Use a cluster
(`parallel::makeCluster`, `parLapply`) in which each worker imports splitstree.

**Out of memory.** Some methods grow fast with the data. Median joining on divergent
sequences is one: twelve primate mtDNA sequences exhaust the default heap. Give the JVM
more memory with `st.configure(heap="16G")`, or use a method that scales better.

**Warnings on stderr about JavaFX.** On some machines Java reports that it cannot load
JavaFX's native libraries. They are not needed (nothing here draws with JavaFX), and the
computation is unaffected. With `quiet` on, you will not see them.
