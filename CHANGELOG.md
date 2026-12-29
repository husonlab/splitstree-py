# Changelog

## 6.12.0.0 (2026-12-29)

Against SplitsTree 6.12.0. Needs Python 3.10 or later.

### Carried over from SplitsTree 6.12.0

No algorithm or option was added, removed or renamed. From its release notes, what matters
here:

- **`phylo_fusion` gives other networks.** It was corrected: for trees that are not fully
  resolved the network did not always contain all input trees; with many missing taxa it
  could fail with an error; and for trees that are not fully resolved and differ in their
  taxa it could add reticulations that the trees do not call for. Three or more trees are
  now combined in another order, and the search starts with the taxa that most trees have.
  Only for two fully resolved trees on the same taxa is the network unchanged. It is also
  faster (10 trees on 100 taxa: 1 second instead of 104).
- **`autumn_algorithm` returns a network for some pairs of trees that are not fully
  resolved, for which it returned none** (the number of reticulations came out one too
  small). With the default options, a network that it did return is unchanged; with
  `reroot_to_minimize`, another rooting can be chosen for such trees. With
  `tree_child_only`, SplitsTree now warns when none of the networks is tree-child and the
  result is therefore empty.
- PhyloFusion's warning "Network might not contain tree" is gone: it could not detect a
  missing tree.

From jloda: in a Nexus file, characters 127 to 255 in a comment, such as accented letters,
are kept; they were dropped and split the line.

### Golden answers

- `cichlids/phylo_fusion` is recorded anew: the network of the cichlid gene trees has 4
  reticulations instead of 6, on the same 37 taxa. The other 35 answers are unchanged.

## 6.11.1.2 (2026-12-02)

Against SplitsTree 6.11.1. Needs Python 3.10 or later.

### Fixed

- On Linux without Pango, GLib and fontconfig, as in minimal containers and on some clusters,
  the first file read or written failed with `UnsatisfiedLinkError: no javafx_font_pango`
  (jloda's program properties asked JavaFX for a font, and could not do without one).

## 6.11.1.1 (2026-12-02)

Against SplitsTree 6.11.1. Needs Python 3.10 or later.

### Fixed

- In a conda environment that is not activated, as in a Jupyter kernel or in R, the Java of that
  environment was not found.

### Changed

- `THIRD_PARTY_NOTICES.md` now has the texts of the licences of the bundled jars, not only
  their names.

## 6.11.1.0 (2026-12-01)

Against SplitsTree 6.11.1. Needs Python 3.10 or later.

### Carried over from SplitsTree 6.11.1
No algorithm or option was added, removed or renamed. From its release notes, what matters
here:
- Reading a FASTA or Phylip file no longer depends on the files read before it: after one
  with `?`, the N of later DNA and RNA files was no longer missing.
- Phylip files with `?` (not interleaved), and Phylip and MSF files in mixed case, got wrong
  symbols, and **LogDet gave 1 for every pair of taxa**.
- The taxa filter keeps the diploid flag.
- `ShaveFilter` with `target="None"` no longer fails on a tree.

### Carried over from SplitsTree 6.11.0
- Regenerated against 6.11.0: new `ShaveFilter`; F84 gains `ts_tv_ratio`; GTR gains
  `base_frequencies` and `set_base_frequencies`; NeighborNet's `inference_algorithm` is
  now `ActiveSet` or `SplitsTree4` (GradientProjection and APGD were removed); ten
  corrected citations, and PhyloFusion's key is now Zhang et al 2026. Many default answers changed in 6.11.0 on purpose (see its release
  notes); the golden answers record the new ones.
- `write()` asks for a complete Nexus file the way 6.11.0 expects. The prepend-taxa flag is
  now set by SplitsTree on every write, and the old workaround stopped working.
- `splitstree_version()` reports the SplitsTree release (`6.11.0`), recorded by
  `tools/sync_jars.py`, rather than the Maven version `1.0.0-SNAPSHOT`. Java is told the
  same, so `Version.VERSION` agrees.

### New
- Drawing: `.plot()` and `.layout()` on splits (outline and split network), trees and
  rooted networks (rectangular, circular, radial, triangular), and networks, with
  SplitsTree's own coordinates.
- History: every result records how it was made; `st.methods()` writes SplitsTree's
  methods text with references; `st.citations()`, `st.history()`.
- The bootstraps find their alignment and pipeline in the input's history.
- `st.datasets`: nine bundled example datasets.
- `st.list_algorithms()`, with filtering by input and output.
- Conversions: pandas, networkx (with the mutated sites on haplotype-network edges), dicts,
  Biopython; `subset()`; `Splits.to_matrix()`.
- Options that hold vectors and matrices (base frequencies, rate matrices, outgroups).
- The algorithm reference `docs/algorithms.md`, generated with the code; the user guide;
  eight examples; a tutorial notebook.

### Fixed
- On macOS, JVM discovery offered only the newest JDK, whatever its architecture
  (`java_home -a` does not filter); it now considers every installed JDK.
- An input problem SplitsTree reports (an `IOException`) is now a `SplitsTreeError` with
  SplitsTree's message, not a raw Java exception.
- `Trees` built from Newick now set `rooted`, `reticulated` and `partial` as the Newick
  reader does, so `lsa_tree` and `cluster_network` accept them.
- Networks get the type the workflow would give them (`stampNetworkType`), and
  `min_spanning_network` gets the sequences behind its distances, as in the GUI.
- `Characters(...)`, `from_dict` and `from_biopython` without `datatype=` gave an `Unknown`
  type. K2P, Jukes-Cantor, HKY85, LogDet, protein ML and others refused it, and on data with
  N or ambiguity codes **Hamming and P distances were silently different** from those of the
  same data read from a file, because N counted as a state. The type, symbols and missing
  character are now inferred as SplitsTree's readers do.
- `Characters(..., datatype=...)` set the type but not the missing character: Tajima's D,
  median joining and the estimate of invariable sites took the N of DNA or RNA for a state.
  `datatype="Unknown"` left out the symbols, so LogDet and the base frequencies refused it.
- `Characters.subset()` kept the type only. The missing and gap characters, the symbols, the
  site weights and labels and the diploid flag were lost, and where these mattered **the
  distances were silently different**. It now uses SplitsTree's own taxa filter.
- The search for Java took the place of the `java` on the `PATH` for the place of the JVM. With
  macOS's `/usr/bin/java` it searched all of `/usr` and could choose a JVM of the wrong
  architecture (`JVM DLL not found`); a `java` outside the `bin` of its JDK, as in Oracle's
  `javapath` on Windows or the shims of jenv, was rejected. `java` is now asked where it
  lives. Output of `java` that cannot be decoded no longer stops the search, and on Windows
  for ARM an x64 Python is no longer taken for an ARM one.
- One string where a list is expected was read letter by letter: with taxa a, b and ab,
  **`subset("ab")` gave a and b**. It is now a list of one, in `subset()`, `Taxa`, `Trees`,
  `Characters`, `Distances` and `configure(extra_classpath=...)`; for letters write
  `list("ab")`. A taxon that does not exist is named in the error.
- `Trees` took only the first of several trees in one string. It now refuses such a string.
- In R (through reticulate), Ctrl-C ended the whole session. A program that handles Ctrl-C
  itself, as R does, now keeps doing so.
- Apple's `/usr/bin/python3` is refused with an explanation instead of crashing in the JVM.
- Names: `k2p_distance` (was `k2_p_distance`), `use_ml_distances` (was `use_ml__distances`).

### Tests
- About 640 tests: 80 of the 87 algorithms are run (not the four that call an external
  program, `Mash`, `ILSContractor` or `LooseAndLacy`); 37 recorded answers;
  the examples and the notebook run; CI on Linux, macOS and Windows.
