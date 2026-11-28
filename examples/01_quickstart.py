"""Quick start: from an alignment to a split network, a tree and a methods paragraph.

    python examples/01_quickstart.py

Reads the bundled primates alignment; to use your own file, pass its path:

    python examples/01_quickstart.py my-alignment.fasta
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt

import splitstree as st

out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)

# 1. Read. The format (FASTA, Nexus, Phylip, ...) and the kind of data are detected.
chars = st.read(sys.argv[1]) if len(sys.argv) > 1 else st.datasets.load("primates")
print(chars)                                    # Characters(12 taxa x 898 sites, DNA)

# 2. Distances, as a labelled numpy matrix.
dist = st.hamming_distance(chars)
print(dist.matrix.shape, dist.distance("Homo_sapiens", "Pan"))

# 3. A split network and a tree from the same distances.
splits = st.neighbor_net(dist)
tree = st.neighbor_joining(dist)
print(splits)                                   # Splits(35 splits, 12 taxa, fit=..., circular)
print(tree[0])                                  # the tree as Newick

# 4. Draw them. Splits draw as SplitsTree's outline by default.
fig, (left, right) = plt.subplots(1, 2, figsize=(13, 6))
splits.plot(ax=left, title="Neighbor-Net")
tree.plot(ax=right, title="Neighbor joining")
fig.tight_layout()
fig.savefig(out / "01_quickstart.png", dpi=120)

# 5. Write the results, in any format SplitsTree writes.
st.write(splits, out / "primates-splits.nex")
st.write(tree, out / "primates-nj.tre")

# 6. What to put in the paper: every step, its options, and the references.
print(st.methods(splits, tree))
print(f"figure and files in {out}")
