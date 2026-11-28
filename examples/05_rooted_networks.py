"""Rooted phylogenetic networks: combining gene trees with PhyloFusion, and reading
extended Newick.

    python examples/05_rooted_networks.py
"""
from pathlib import Path

import matplotlib.pyplot as plt

import splitstree as st

out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)

# Two gene trees of Lake Tanganyika cichlids that disagree (Koblmueller et al. 2007).
gene_trees = st.datasets.load("cichlids")
print(gene_trees)

# PhyloFusion: a rooted network that displays both trees with few reticulations.
network = st.phylo_fusion(gene_trees)
print(network, "reticulated:", network.reticulated)
print(network[0])                               # extended Newick, with #H reticulation nodes

# The tree that underlies a network: its LSA tree.
backbone = st.lsa_tree(network)

# A network written by hand in extended Newick (Cardona et al. 2008, Figure 2).
cardona = st.Trees(["((t1,((t2,(t3,(t4)Y#H1)g)e,(((Y#H1,t5)h,t6)f)X#H2)c)a,((X#H2,t7)d,t8)b)r;"])

fig, axes = plt.subplots(1, 3, figsize=(20, 8))
network.plot(ax=axes[0], scaling="early_branching", title="PhyloFusion network")
backbone.plot(ax=axes[1], scaling="early_branching", title="its LSA tree")
cardona.plot(ax=axes[2], scaling="early_branching", title="Cardona et al. 2008, Fig. 2")
fig.tight_layout()
fig.savefig(out / "05_rooted_networks.png", dpi=120)
print(st.methods(network))
