"""Trees from distances, compared, rooted and bootstrapped.

    python examples/02_trees_and_bootstrap.py
"""
from pathlib import Path

import matplotlib.pyplot as plt

import splitstree as st

out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)

chars = st.datasets.load("primates")
dist = st.k2p_distance(chars)                   # Kimura 2-parameter distances

# Three tree methods on the same distances.
nj = st.neighbor_joining(dist)
bionj = st.bio_nj(dist)
upgma = st.upgma(dist)

# Robinson-Foulds distances between them: put them in one Trees block and ask.
three = st.Trees(nj.newick + bionj.newick + upgma.newick)
print(st.robinson_foulds_distances(three))      # a report, which is a string

# Root the NJ tree on the lemur, and order it so that it reads top-down.
rooted = st.reroot_or_reorder_trees(nj, root_by="OutGroup", out_group_taxa="Lemur_catta",
                                    reorder="LadderizedUp")

# Bootstrap it. The tree remembers that it came from K2P distances on `chars`, so the
# bootstrap resamples `chars` and replays exactly that pipeline; nothing else to pass.
boot = st.bootstrap_tree(nj, replicates=200, random_seed=1)
print(boot[0])                                  # support values on the internal nodes

# The same, as splits with a confidence each: draw the well-supported ones in red.
supported = st.bootstrap_tree_splits(nj, replicates=200, random_seed=1)
strong = [i for i, s in enumerate(supported) if s.confidence >= 95 and not s.is_trivial()]
print(f"{len(strong)} non-trivial splits with at least 95% support")

fig, axes = plt.subplots(1, 3, figsize=(18, 6))
rooted.plot(ax=axes[0], title="NJ, rooted on Lemur_catta")
boot.plot(ax=axes[1], support=True, title="bootstrap support")
supported.plot(ax=axes[2], highlight=strong, title="splits with >= 95% support in red")
fig.tight_layout()
fig.savefig(out / "02_trees.png", dpi=120)
print(st.methods(boot))
