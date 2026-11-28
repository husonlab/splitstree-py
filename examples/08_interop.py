"""Getting data in and out: numpy, pandas, Biopython, networkx and files.

    python examples/08_interop.py
"""
from pathlib import Path

import numpy as np

import splitstree as st

out = Path(__file__).parent / "output"
out.mkdir(exist_ok=True)

# A distance matrix from numpy (or pandas: st.Distances.from_pandas(frame)).
labels = ["A", "B", "C", "D", "E"]
m = np.array([[0, 3, 7, 8, 9],
              [3, 0, 6, 7, 8],
              [7, 6, 0, 5, 6],
              [8, 7, 5, 0, 3],
              [9, 8, 6, 3, 0]], dtype=float)
dist = st.Distances(m, labels)
splits = st.neighbor_net(dist)
print(splits, splits.cycle)
for s in splits.nontrivial():
    print(" ", s)

# Sequences from a dict (or a Biopython alignment: st.Characters.from_biopython(aln)).
chars = st.Characters.from_dict({
    "a": "ACGTACGTAC", "b": "ACGTACGTAA", "c": "TCGTACGTAC",
    "d": "TCGAACGTAC", "e": "TCGAACGTAA"}, datatype="DNA")
print(st.p_distance(chars).matrix.round(2))

# Trees from Newick strings, and out to networkx.
trees = st.Trees(["((a,b),(c,(d,e)));", "((a,c),(b,(d,e)));"])
g = trees.to_networkx(0)
print(g.number_of_nodes(), "nodes;", sorted(t for _, ts in g.nodes(data="taxa") for t in ts))

# pandas, if installed.
try:
    print(st.hamming_distance(chars).to_pandas())
except ImportError as ex:
    print(ex)

# Files: what can be read and written, and in which formats.
print("reads:", ", ".join(st.input_formats()))
print("writes splits as:", ", ".join(st.output_formats(splits)))
for fmt, suffix in [("Nexus", "nex"), ("Newick", "tre")]:
    path = st.write(st.neighbor_joining(dist), out / f"tree.{suffix}", format=fmt)
    print("wrote", path.name, "->", st.read(path))
