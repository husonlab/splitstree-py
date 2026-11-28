"""Split networks: Neighbor-Net and split decomposition, outline and full network,
and two statistics that say how tree-like the data are.

    python examples/03_split_networks.py
"""
from pathlib import Path

import matplotlib.pyplot as plt

import splitstree as st

out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)

chars = st.datasets.load("algae")
dist = st.log_det(chars)                        # LogDet copes with unequal base composition

nnet = st.neighbor_net(dist)
sd = st.split_decomposition(dist)
print(nnet, sd, sep="\n")

# A split is a bipartition of the taxon labels, with a weight.
heaviest = max(nnet.nontrivial(), key=lambda s: s.weight)
print("heaviest non-trivial split:", heaviest)

# How far from a tree? Delta score and Q-residual (Holland et al. 2002) on the distances,
# and the PHI test for recombination (Bruen et al. 2006) on the alignment.
print(st.delta_score(dist))
print(st.phi_test(chars))

# The outline (one polygon per box chain) and the full split network (parallel edges).
fig, axes = plt.subplots(1, 3, figsize=(18, 6))
nnet.plot(ax=axes[0], title="Neighbor-Net, outline")
nnet.plot(ax=axes[1], method="splits", highlight=[nnet.index(heaviest)],
          title="Neighbor-Net, splits (heaviest in red)")
sd.plot(ax=axes[2], method="splits", title="split decomposition")
fig.tight_layout()
fig.savefig(out / "03_split_networks.png", dpi=120)

# The splits as a table, for anything else you want to do with them.
print(nnet.to_pandas().sort_values("weight", ascending=False).head())
