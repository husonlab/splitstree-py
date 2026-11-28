"""Haplotype networks: median joining and minimum spanning networks, and the
mutations on their edges.

    python examples/04_haplotype_networks.py
"""
from pathlib import Path

import matplotlib.pyplot as plt

import splitstree as st

out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)

chars = st.datasets.load("dolphins")
mj = st.median_joining(chars)                   # adds median vectors where needed
msn = st.min_spanning_network(st.hamming_distance(chars))
print(mj, mj.network_type)
print(msn, msn.network_type)

# As a networkx graph: each edge carries the alignment positions that differ across it.
g = mj.to_networkx()
for u, v, data in list(g.edges(data=True))[:5]:
    print(g.nodes[u]["taxa"] or "median", "--", g.nodes[v]["taxa"] or "median",
          "sites", data.get("sites"))
medians = [n for n, t in g.nodes(data="taxa") if not t]
print(f"{len(medians)} median vectors")

fig, (left, right) = plt.subplots(1, 2, figsize=(14, 7))
mj.plot(ax=left, title="median joining")
msn.plot(ax=right, title="minimum spanning network")
fig.tight_layout()
fig.savefig(out / "04_haplotype_networks.png", dpi=120)
