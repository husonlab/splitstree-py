"""Summarising many trees: consensus trees, consensus networks and super networks.

    python examples/06_consensus.py
"""
from pathlib import Path

import matplotlib.pyplot as plt

import splitstree as st

out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)

trees = st.datasets.load("six_trees")
print(trees)

majority = st.consensus_tree(trees, consensus="Majority")
strict = st.consensus_tree(trees, consensus="Strict")
# every split in at least 30% of the trees, drawn as a network (Holland & Moulton 2003)
network = st.consensus_network(trees, threshold_percent=30)
print(network)

fig, axes = plt.subplots(1, 3, figsize=(18, 6))
majority.plot(ax=axes[0], title="majority consensus")
strict.plot(ax=axes[1], title="strict consensus")
network.plot(ax=axes[2], method="splits", title="consensus network, 30%")
fig.tight_layout()
fig.savefig(out / "06_consensus.png", dpi=120)
