"""Recorded answers: the main analyses on the bundled datasets, compared with what they gave.

This is the test that notices when SplitsTree changes an answer. Each case below runs one
analysis, reduces the result to a summary - counts, rounded numbers, a Newick string, a
digest of the split set - and compares it with ``golden/answers.json``.

A failure here is not necessarily a bug. SplitsTree 6.11.0 changed the answers of
NeighborNet, BioNJ, GTR and several others on purpose. What a failure means is that an
answer changed, which somebody must look at. If the change is intended:

    pytest tests/test_golden.py --update-golden

rewrites the file, and the diff of ``answers.json`` in the commit is the record of what
changed and with which SplitsTree version. Never update it to make a failure go away
without reading that diff.

Bootstraps are compared by split, never by position: SplitsTree reproduces bootstrap
*values* at a fixed seed, but not the order the splits come back in.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

import splitstree as st

ANSWERS = Path(__file__).parent / "golden" / "answers.json"
DIGITS = 6


# ------------------------------------------------------------------ summaries

def _r(x: float) -> float:
    return float(round(float(x), DIGITS))


def _digest(items) -> str:
    return hashlib.sha256("\n".join(items).encode()).hexdigest()[:16]


def summary(block) -> dict:
    """A short, stable, comparable description of a result."""
    if isinstance(block, st.Distances):
        m = block.matrix
        return {"kind": "distances", "n": len(block), "sum": _r(m.sum()), "max": _r(m.max()),
                "digest": _digest(f"{x:.{DIGITS}f}" for x in m.ravel())}
    if isinstance(block, st.Splits):
        canon = sorted(
            f"{'|'.join(sorted(s.a if len(s.a) <= len(s.b) else s.b))}:{s.weight:.{DIGITS}f}"
            for s in block)
        out = {"kind": "splits", "n": len(block), "fit": _r(block.fit),
               "total_weight": _r(block.weights().sum()), "compatibility": block.compatibility,
               "digest": _digest(canon)}
        if any(s.confidence >= 0 for s in block):
            out["confidence_digest"] = _digest(sorted(
                f"{'|'.join(sorted(s.a if len(s.a) <= len(s.b) else s.b))}:{s.confidence:.2f}"
                for s in block))
        return out
    if isinstance(block, st.Trees):
        out = {"kind": "trees", "n": len(block), "rooted": block.rooted,
               "reticulated": block.reticulated}
        if len(block) <= 3 and all(len(t) < 2000 for t in block.newick):
            out["newick"] = list(block.newick)
        else:
            out["digest"] = _digest(block.newick)
        return out
    if isinstance(block, st.Network):
        g = block._block.getGraph()
        return {"kind": "network", "nodes": block.n_nodes, "edges": block.n_edges,
                "type": block.network_type,
                "total_weight": _r(sum(float(g.getWeight(e)) for e in g.edges()))}
    if isinstance(block, str):
        # reports carry timings and the like in some versions; keep the numbers only
        import re
        numbers = [x for x in re.findall(r"-?\d+\.\d+|-?\d+", block)]
        return {"kind": "report", "numbers": numbers[:40]}
    raise TypeError(type(block).__name__)


# ---------------------------------------------------------------------- cases

def _cases():
    def chars(name):
        return st.datasets.load(name)

    def hamming(name):
        return st.hamming_distance(chars(name))

    return {
        # distances from characters
        "primates/hamming": lambda: hamming("primates"),
        "primates/p_distance": lambda: st.p_distance(chars("primates")),
        "primates/jukes_cantor": lambda: st.jukes_cantor_distance(chars("primates")),
        "primates/k2p": lambda: st.k2p_distance(chars("primates")),
        "primates/f84": lambda: st.f84_distance(chars("primates")),
        "primates/hky85": lambda: st.hky85_distance(chars("primates")),
        "primates/gtr": lambda: st.gtr_distance(chars("primates")),
        "primates/tn93": lambda: st.tn93_distance(chars("primates")),
        "primates/log_det": lambda: st.log_det(chars("primates")),
        "algae/log_det": lambda: st.log_det(chars("algae")),
        "dolphins_binary/jaccard": lambda: st.jaccard_distance(chars("dolphins_binary")),
        # splits
        "primates/neighbor_net": lambda: st.neighbor_net(hamming("primates")),
        "primates/neighbor_net_st4": lambda: st.neighbor_net(hamming("primates"),
                                                             inference_algorithm="SplitsTree4"),
        "primates/split_decomposition": lambda: st.split_decomposition(hamming("primates")),
        "primates/buneman_tree": lambda: st.buneman_tree(hamming("primates")),
        "primates/parsimony_splits": lambda: st.parsimony_splits(chars("primates")),
        "algae/neighbor_net": lambda: st.neighbor_net(hamming("algae")),
        "buttercups/neighbor_net": lambda: st.neighbor_net(hamming("buttercups")),
        "dolphins_binary/binary_to_splits": lambda: st.binary_to_splits(chars("dolphins_binary")),
        # trees
        "primates/nj": lambda: st.neighbor_joining(hamming("primates")),
        "primates/bio_nj": lambda: st.bio_nj(hamming("primates")),
        "primates/upgma": lambda: st.upgma(hamming("primates")),
        "primates/greedy_tree": lambda: st.greedy_tree(st.neighbor_net(hamming("primates"))),
        "six_trees/consensus_tree": lambda: st.consensus_tree(st.datasets.load("six_trees")),
        "six_trees/consensus_network": lambda: st.consensus_network(st.datasets.load("six_trees")),
        "six_trees/super_network": lambda: st.super_network(st.datasets.load("six_trees")),
        "six_trees/average_distances": lambda: st.average_distances(st.datasets.load("six_trees")),
        # rooted networks
        "cichlids/phylo_fusion": lambda: st.phylo_fusion(st.datasets.load("cichlids")),
        "six_trees/cluster_network": lambda: st.cluster_network(st.datasets.load("six_trees")),
        "cardona/lsa_tree": lambda: st.lsa_tree(st.datasets.load("cardona")),
        # haplotype and distance networks
        "dolphins/median_joining": lambda: st.median_joining(chars("dolphins")),
        "dolphins/min_spanning_network": lambda: st.min_spanning_network(hamming("dolphins")),
        "popart/median_joining": lambda: st.median_joining(chars("popart")),
        # reports
        "primates/delta_score": lambda: st.delta_score(hamming("primates")),
        "primates/phi_test": lambda: st.phi_test(chars("primates")),
        # bootstrap, by split
        "primates/bootstrap_tree_splits": lambda: st.bootstrap_tree_splits(
            st.neighbor_joining(hamming("primates")), replicates=100, random_seed=42),
    }


CASES = _cases()


def _load() -> dict:
    if ANSWERS.exists():
        return json.loads(ANSWERS.read_text())
    return {"splitstree": None, "answers": {}}


@pytest.fixture(scope="module")
def recorded(update_golden):
    data = _load()
    yield data
    if update_golden:
        data["splitstree"] = st.splitstree_version()
        ANSWERS.parent.mkdir(exist_ok=True)
        ANSWERS.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")


@pytest.mark.parametrize("name", sorted(CASES))
def test_answer_is_unchanged(name, recorded, update_golden):
    got = summary(CASES[name]())
    if update_golden:
        recorded["answers"][name] = got
        return
    if name not in recorded["answers"]:
        pytest.fail(f"no recorded answer for {name}; run with --update-golden to record one")
    want = recorded["answers"][name]
    assert got == want, (
        f"{name} changed since SplitsTree {recorded['splitstree']} (now "
        f"{st.splitstree_version()}).\n  was: {want}\n  now: {got}\n"
        f"If SplitsTree changed this answer on purpose, record it with --update-golden.")


def test_there_is_no_recorded_answer_without_a_case():
    stale = set(_load()["answers"]) - set(CASES)
    assert not stale, f"answers.json has cases that no longer exist: {sorted(stale)}"
