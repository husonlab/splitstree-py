"""Finding algorithms, reading their options and defaults, and keeping a record.

    python examples/07_options_and_discovery.py
"""
import splitstree as st

# What turns distances into splits?
print(st.list_algorithms("distances", "splits"))

# Every option is a keyword argument; help() shows each with its default and meaning.
help(st.NeighborNet)

# The function form runs once; the class form carries options for reuse.
chars = st.datasets.load("primates")
dist = st.hamming_distance(chars)
quick = st.neighbor_net(dist)
classic = st.NeighborNet(inference_algorithm="SplitsTree4")
print(classic, classic(dist))
print(classic.citation)

# A wrong option name or value says what is allowed.
try:
    st.neighbor_net(dist, inference_algorithm="Fastest")
except ValueError as ex:
    print(ex)

# Every result knows how it was made.
for step in quick.history():
    print(step)
print(st.citations(quick))
