"""Shared set-up for the test suite.

Run everything with ``pytest``; ``pytest -m "not slow"`` skips the few tests that take
more than a second or two. ``pytest tests/test_golden.py --update-golden`` rewrites the
recorded answers - do that only on purpose, after reading the diff it reports.
"""

import os

import pytest

# draw into files, never to a screen: the suite must run on a headless CI machine
os.environ.setdefault("MPLBACKEND", "Agg")


def pytest_addoption(parser):
    parser.addoption("--update-golden", action="store_true", default=False,
                     help="rewrite tests/golden/answers.json from the current SplitsTree")


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: takes more than a couple of seconds")
    config.addinivalue_line("markers", "needs_plot: needs matplotlib")


@pytest.fixture(scope="session")
def update_golden(request):
    return request.config.getoption("--update-golden")


@pytest.fixture(scope="session")
def primates():
    import splitstree as st
    return st.datasets.load("primates")


@pytest.fixture(scope="session")
def canonical():
    """Inputs of every kind of block, chosen so that each algorithm taking that kind can
    run on at least one of them. The smoke test in test_algorithms.py tries each
    algorithm on the inputs of its kind in this order, until one is accepted."""
    import splitstree as st
    dna = st.datasets.load("primates")
    haplotypes_dna = st.datasets.load("dolphins")
    protein = st.datasets.load("buttercups").subset(
        list(st.datasets.load("buttercups").taxa.labels[:8]))
    binary = st.datasets.load("dolphins_binary")
    distances = st.hamming_distance(dna)
    unrooted = st.datasets.load("six_trees")
    rooted = st.datasets.load("cichlids")
    network = st.datasets.load("cardona")
    haplotypes = st.median_joining(st.datasets.load("popart"))
    return {
        # the haplotypes first: median joining on the divergent primates exhausts the heap
        "CharactersBlock": [haplotypes_dna, dna, protein, binary],
        "DistancesBlock": [distances],
        "SplitsBlock": [st.neighbor_net(distances)],
        "TreesBlock": [unrooted, rooted, network, st.neighbor_joining(distances)],
        "NetworkBlock": [haplotypes, st.min_spanning_network(distances)],
    }
