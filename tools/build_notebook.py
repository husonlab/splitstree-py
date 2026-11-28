#!/usr/bin/env python3
"""Write examples/tutorial.ipynb, and run it so that it is saved with its output.

The notebook is generated rather than edited by hand so that its content can be reviewed
as ordinary Python, and so that rebuilding it after a SplitsTree update is one command:

    python tools/build_notebook.py              # write and execute
    python tools/build_notebook.py --no-run     # write only

Needs nbformat, nbclient and ipykernel (all in the "dev" extra).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import nbformat as nbf

OUT = Path(__file__).resolve().parent.parent / "examples" / "tutorial.ipynb"

md = nbf.v4.new_markdown_cell
code = nbf.v4.new_code_cell

CELLS = [
    md("""# SplitsTree from Python — a tutorial

This notebook walks through the main things the `splitstree` package does: reading data,
computing distances, split networks, trees with bootstrap support, haplotype networks and
rooted networks, and writing a methods paragraph for what you did. It ends by reproducing
the buttercups network of Bryant & Huson (2023).

**New to notebooks?** A notebook is a list of *cells*. Click a grey code cell and press
**Shift+Enter** to run it; its output appears underneath. Run the cells from the top, in
order: later cells use what earlier ones computed. *Kernel → Restart* starts over.
To open this file yourself:

```
pip install "splitstree[notebook]"
jupyter lab examples/tutorial.ipynb
```

Everything here runs on data bundled with the package, so nothing needs downloading."""),

    md("## 1. Setting up\n\n"
       "`import splitstree` is instant; the Java virtual machine that runs the SplitsTree "
       "algorithms starts on first use, once per session. To give it more memory or cores, "
       "call `st.configure(heap=\"8G\", threads=8)` *before* anything else — after the JVM "
       "has started, it cannot be changed (restart the kernel instead)."),
    code("""import splitstree as st

print("splitstree package", st.__version__)
print("SplitsTree", st.splitstree_version())
print("running on", st.jvm())"""),

    md("## 2. Data\n\n"
       "`st.read()` reads any of SplitsTree's formats — FASTA, Nexus, Phylip, Newick, ... — "
       "and works out what the file holds. The bundled datasets are the quickest way to try "
       "things:"),
    code("print(st.datasets.info())"),
    code("""chars = st.datasets.load("primates")       # or: chars = st.read("my-alignment.fasta")
chars"""),
    code("""chars.taxa.labels[:5], chars.sequences[0][:60]"""),

    md("## 3. Distances\n\n"
       "Each distance method is a function; its options are keyword arguments. The result "
       "is a labelled matrix, which shows as a table."),
    code("""dist = st.k2p_distance(chars)       # Kimura 2-parameter
dist.subset(["Homo_sapiens", "Pan", "Gorilla", "Pongo", "Hylobates"])"""),
    code("""dist.matrix.shape, round(dist.distance("Homo_sapiens", "Pan"), 4)"""),

    md("## 4. A split network\n\n"
       "Neighbor-Net turns distances into a set of weighted *splits* — bipartitions of the "
       "taxa — and the split network draws them. Each split is given by its taxon *labels*. "
       "`.plot()` draws the network with exactly the geometry SplitsTree computes."),
    code("""splits = st.neighbor_net(dist)
print(splits)
heaviest = max(splits.nontrivial(), key=lambda s: s.weight)
heaviest"""),
    code("""splits.plot(highlight=[splits.index(heaviest)], figsize=(7, 6),
            title="Neighbor-Net of the primates (heaviest split in red)");"""),
    md("How tree-like are the data? The delta score is 0 for distances that fit a tree "
       "exactly. Reports like this one come back as text."),
    code("print(st.delta_score(dist))"),

    md("## 5. Trees, and bootstrap support\n\n"
       "Because every result remembers how it was computed, `bootstrap_tree` knows to "
       "resample `chars` and to recompute K2P distances and a neighbor-joining tree for "
       "each replicate — nothing more needs saying."),
    code("""tree = st.neighbor_joining(dist)
tree = st.reroot_or_reorder_trees(tree, root_by="OutGroup", out_group_taxa="Lemur_catta",
                                  reorder="LadderizedUp")
boot = st.bootstrap_tree(tree, replicates=200, random_seed=1)
boot.plot(support=True, title="neighbor joining, 200 bootstrap replicates");"""),
    code("""for step in boot.history():
    print(step)"""),

    md("## 6. A haplotype network\n\n"
       "Median joining on the dusky dolphin haplotypes. Converted to a `networkx` graph, "
       "each edge carries the alignment positions that differ across it."),
    code("""dolphins = st.datasets.load("dolphins")
mj = st.median_joining(dolphins)
mj.plot(figsize=(7, 7), title="median joining, dusky dolphins");"""),
    code("""g = mj.to_networkx()
[(g.nodes[u]["taxa"] or "median", g.nodes[v]["taxa"] or "median", d["sites"])
 for u, v, d in list(g.edges(data=True))[:6]]"""),

    md("## 7. A rooted network from gene trees\n\n"
       "PhyloFusion combines rooted gene trees into a rooted network with few "
       "reticulations. Here, two gene trees of Lake Tanganyika cichlids whose disagreement "
       "Koblmüller et al. (2007) explain by hybridization."),
    code("""gene_trees = st.datasets.load("cichlids")
network = st.phylo_fusion(gene_trees)
network.plot(scaling="early_branching", figsize=(8, 9),
             title="PhyloFusion network (reticulate edges in orange)");"""),
    code("print(network[0][:300], '...')       # extended Newick"),

    md("## 8. What to write in the paper\n\n"
       "`st.methods()` describes how any results were computed — each method, the options "
       "that differ from their defaults, and the references — in the words SplitsTree uses "
       "for its own methods text."),
    code("print(st.methods(splits, boot))"),

    md("## 9. Reproducing a published figure: the buttercups\n\n"
       "Bryant & Huson (2023, *Frontiers in Bioinformatics*) illustrate the new "
       "Neighbor-Net with cytochrome c of 100 buttercups (Ranunculaceae). The analysis, as "
       "saved in SplitsTree's `examples/publications/BryantHuson2023`, is protein "
       "maximum-likelihood distances under the JTT model, then Neighbor-Net, drawn as a "
       "split network with species names for labels."),
    code("""buttercups = st.datasets.load("buttercups")
bdist = st.protein_ml_distance(buttercups, model="JTT")
bsplits = st.neighbor_net(bdist)
bsplits"""),
    code("""bsplits.plot(method="splits", labels=st.datasets.species_names(), fontsize=5,
             figsize=(11, 11), title="Ranunculaceae, cytochrome c: Neighbor-Net");"""),
    md("The file saved with SplitsTree 6.3.23 in 2024 holds **266** splits at a fit of "
       "99.8%. Since SplitsTree 6.11.0, Neighbor-Net's active-set method computes the "
       "least-squares optimum exactly rather than stopping close to it, so the same "
       "analysis now gives the number of splits shown above. The drawing is the same "
       "network; the extra splits are small ones. This is why `st.methods()` names the "
       "SplitsTree version."),

    md("## Where next\n\n"
       "* `st.list_algorithms()` — all 87 algorithms, and `st.list_algorithms(\"trees\")` "
       "for those taking trees.\n"
       "* `help(st.NeighborNet)` — any algorithm's options, defaults and citation.\n"
       "* `st.write(block, \"file.nex\")` — save anything, in any format SplitsTree writes "
       "(`st.output_formats(block)`).\n"
       "* The scripts in `examples/` cover each topic in more depth."),
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-run", action="store_true", help="write the notebook without running it")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()

    nb = nbf.v4.new_notebook()
    nb.cells = CELLS
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3",
                                 "language": "python"}
    nb.metadata["language_info"] = {"name": "python"}
    if not args.no_run:
        from nbclient import NotebookClient
        NotebookClient(nb, timeout=600, kernel_name="python3",
                       resources={"metadata": {"path": str(args.out.parent)}}).execute()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    nbf.write(nb, args.out)
    print(f"wrote {args.out}" + ("" if args.no_run else ", with output"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
