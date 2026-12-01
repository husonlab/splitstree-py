"""Round-trip and validation tests for the block layer.

Every block type is tested in both directions, plus the empty, one-taxon and
invalid cases, which is where a conversion layer actually breaks.
"""

import time

import numpy as np
import pytest

import splitstree as st


# ---------------------------------------------------------------------- taxa

def test_taxa_round_trip():
    labels = ["Human", "Chimp", "Gorilla"]
    assert list(st.Taxa(labels).labels) == labels


def test_taxa_is_zero_based():
    t = st.Taxa(["a", "b", "c"])
    assert t[0] == "a" and t[-1] == "c" and t.index("b") == 1


def test_taxa_empty():
    assert len(st.Taxa([])) == 0 and len(st.Taxa()) == 0


def test_taxa_one():
    assert list(st.Taxa(["only"]).labels) == ["only"]


def test_taxa_rejects_duplicates():
    with pytest.raises(ValueError, match="duplicate"):
        st.Taxa(["a", "b", "a"])


def test_taxa_rejects_blank():
    with pytest.raises(ValueError, match="blank"):
        st.Taxa(["a", "  "])


# ----------------------------------------------------------------- distances

def symmetric(n, seed=0):
    a = np.random.default_rng(seed).random((n, n))
    a = (a + a.T) / 2
    np.fill_diagonal(a, 0.0)
    return a


def test_distances_round_trip_is_exact():
    a = symmetric(25)
    back = st.Distances(a, [f"t{i}" for i in range(25)]).matrix
    assert np.array_equal(a, back)          # bit-exact, not merely close


def test_distances_matrix_is_read_only():
    """It is a snapshot; writing to it would silently not reach Java."""
    d = st.Distances(symmetric(4))
    with pytest.raises(ValueError):
        d.matrix[0, 1] = 99.0


def test_distances_invents_labels_when_none_given():
    assert list(st.Distances(symmetric(3)).taxa.labels) == ["t1", "t2", "t3"]


def test_distances_one_taxon():
    d = st.Distances(np.zeros((1, 1)), ["solo"])
    assert len(d) == 1 and d.matrix.shape == (1, 1)


def test_distances_empty():
    d = st.Distances(np.zeros((0, 0)), [])
    assert len(d) == 0


@pytest.mark.parametrize("bad,message", [
    (np.zeros((3, 4)), "square"),
    (np.array([[0.0, np.nan], [np.nan, 0.0]]), "non-finite"),
    (np.array([[0.0, -1.0], [-1.0, 0.0]]), "negative"),
    (np.array([[5.0, 1.0], [1.0, 0.0]]), "non-zero diagonal"),
    (np.array([[0.0, 1.0], [2.0, 0.0]]), "not symmetric"),
])
def test_distances_validation_says_what_and_where(bad, message):
    with pytest.raises(ValueError, match=message):
        st.Distances(bad)


def test_distances_asymmetry_can_be_accepted_deliberately():
    a = np.array([[0.0, 1.0], [2.0, 0.0]])
    assert st.Distances(a, check=False).matrix[1, 0] == 2.0


def test_distances_label_count_must_match():
    with pytest.raises(ValueError, match="3 taxa but 2 labels"):
        st.Distances(symmetric(3), ["a", "b"])


def test_large_matrix_stays_on_the_bulk_path():
    """A 1000x1000 round trip. Bulk is ~45 ms; element-wise would be ~0.8 s, so
    this threshold is a regression guard against someone writing a loop."""
    a = symmetric(1000, seed=7)
    t0 = time.perf_counter()
    back = st.Distances(a, check=False).matrix
    elapsed = time.perf_counter() - t0
    assert np.array_equal(a, back)
    assert elapsed < 0.5, f"1000x1000 round trip took {elapsed:.2f}s - is it element-wise?"


# ---------------------------------------------------------------- characters

def test_characters_round_trip_lowercases():
    """SplitsTree stores sequences lowercase: CharactersBlock.set does that, and the
    bulk path matches it deliberately."""
    c = st.Characters(["ACGT", "ACGA"], ["a", "b"])
    assert c.sequences == ["acgt", "acga"]
    assert c.nchar == 4 and len(c) == 2


def test_characters_datatype():
    assert st.Characters(["ACGT"], ["a"], datatype="DNA").datatype == "DNA"


def test_characters_rejects_ragged_and_says_which_rows():
    with pytest.raises(ValueError, match="ragged"):
        st.Characters(["ACGT", "ACG"], ["a", "b"])


def test_characters_empty():
    assert len(st.Characters([], [])) == 0


# -------------------------------------------------------------------- splits

@pytest.fixture(scope="module")
def nnet_splits():
    """Neighbor-net on the five-taxon fixture whose answer is known independently."""
    from jloda.util.progress import ProgressSilent
    from splitstree6.algorithms.distances.distances2splits import NeighborNet
    from splitstree6.data import SplitsBlock

    taxa = st.Taxa(["a", "b", "c", "d", "e"])
    m = np.array([[0, 2, 5, 6, 6], [2, 0, 5, 6, 6], [5, 5, 0, 3, 3],
                  [6, 6, 3, 0, 2], [6, 6, 3, 2, 0]], dtype=float)
    dist = st.Distances(m, taxa)
    out = SplitsBlock()
    NeighborNet().compute(ProgressSilent(), taxa._block, dist._block, out)
    return st.Splits(_block=out, _taxa=taxa)


def test_splits_count_and_fit(nnet_splits):
    assert len(nnet_splits) == 7
    assert round(nnet_splits.fit, 1) == 100.0


def test_splits_are_label_sets_not_numbers(nnet_splits):
    """The BitSet the Java side uses is one-based and not iterable from Python."""
    for s in nnet_splits:
        assert s.a and s.b
        assert s.a.isdisjoint(s.b)
        assert s.a | s.b == set(nnet_splits.taxa.labels)
        assert all(isinstance(x, str) for x in s.a)


def test_splits_include_the_expected_trivial_ones(nnet_splits):
    trivial = {next(iter(s.a if len(s.a) == 1 else s.b)) for s in nnet_splits if s.is_trivial()}
    assert trivial == set("abcde")


def test_cycle_is_labels(nnet_splits):
    cycle = nnet_splits.cycle
    assert sorted(cycle) == sorted(nnet_splits.taxa.labels)
    assert cycle == ("a", "b", "e", "d", "c")       # matches the Java probe's 1 2 5 4 3


def test_splits_weights_as_array(nnet_splits):
    w = nnet_splits.weights()
    assert w.shape == (7,) and (w > 0).all()


# --------------------------------------------------------------------- trees

def test_trees_round_trip():
    t = st.Trees(["((a,b),c);", "(a,(b,c));"])
    assert len(t) == 2
    assert sorted(t.taxa.labels) == ["a", "b", "c"]
    assert all(s.endswith(";") for s in t.newick)


def test_trees_accepts_missing_semicolon():
    assert len(st.Trees(["((a,b),c)"])) == 1


def test_trees_rejects_nonsense():
    with pytest.raises(ValueError, match="could not parse tree 0"):
        st.Trees(["((((("])


def test_trees_empty():
    assert len(st.Trees([])) == 0


def test_trees_flags():
    t = st.Trees(["((a,b),c);"], rooted=True)
    assert t.rooted is True and t.reticulated is False


# ------------------------------------------------------------------- network

def test_network_from_phylofusion():
    from jloda.util.progress import ProgressSilent
    from splitstree6.algorithms.trees.trees2trees import PhyloFusion
    from splitstree6.data import TreesBlock

    trees = st.Trees(["((a,b),(c,d));", "((a,c),(b,d));"])
    out = TreesBlock()
    pf = PhyloFusion()
    pf.setOptionOnlyOneNetwork(True)
    pf.compute(ProgressSilent(), trees.taxa._block, trees._block, out)
    result = st.Trees(_block=out, _taxa=trees.taxa)
    assert len(result) >= 1
    assert result.reticulated is True
    assert "#H" in result.newick[0]         # reticulations in extended Newick

    # The number, not just the shape: two trees conflicting this way need exactly two
    # reticulations. Before Trees registered taxon ids on the nodes this came out as 0,
    # with PhyloFusion reporting "Leaf with no taxon" - a wrong answer, not an error.
    network = out.getTree(1)
    hybridization = sum(int(v.getInDegree()) - 1 for v in network.nodes() if v.getInDegree() > 1)
    assert hybridization == 2


# ------------------------------------------------- one string where a list is expected

@pytest.mark.parametrize("make", [
    lambda x: st.Taxa(x).labels,
    lambda x: st.Distances([[0.0]], x).taxa.labels,
    lambda x: st.Distances([[0, 1, 2], [1, 0, 3], [2, 3, 0]], ["a", "b", "ab"]).subset(x).taxa.labels,
    lambda x: st.Characters(["acgt", "aggt", "acct"], ["a", "b", "ab"]).subset(x).taxa.labels,
    lambda x: st.Characters(["acgt"], x).taxa.labels,
], ids=["Taxa", "Distances", "Distances.subset", "Characters.subset", "Characters"])
def test_one_label_is_a_list_of_one_not_its_letters(make):
    """The letters of "ab" are taxa too, so reading it as a list gave a and b, silently. In R
    there is no other way to write one label: a vector of length one becomes a string."""
    assert make("ab") == make(["ab"]) == ("ab",)


def test_letters_are_not_labels():
    with pytest.raises(ValueError, match="2 taxa but 1 label"):
        st.Distances([[0, 1], [1, 0]], "ab")


def test_a_label_that_is_not_there_is_named():
    d = st.Distances([[0, 1], [1, 0]], ["a", "b"])
    for ask in (lambda: d.subset("ab"), lambda: d.distance("a", "ab"), lambda: d.taxa.index("ab"),
                lambda: st.Characters(["ac", "ag"], ["a", "b"]).subset(["a", "ab"])):
        with pytest.raises(ValueError, match="no taxon is called 'ab'"):
            ask()


def test_one_sequence_is_not_one_sequence_per_letter():
    c = st.Characters("acgt", "x")
    assert (c.sequences, c.taxa.labels) == (["acgt"], ("x",))


def test_one_tree_is_a_list_of_one():
    one = st.Trees("((a,b),c);")
    assert one.newick == st.Trees(["((a,b),c);"]).newick and len(one) == 1
    assert one.taxa.labels == ("a", "b", "c")


@pytest.mark.parametrize("several", ["(a,b);(a,c);", "(a,b);\n(a,c);\n", "('a;',b);[;](a,c);"])
def test_several_trees_in_one_string_are_refused(several):
    """Newick ends at the first semicolon: the trees after it were left out silently."""
    for given in (several, [several], ["(a,b);", several]):
        with pytest.raises(ValueError, match="more than one tree"):
            st.Trees(given)


@pytest.mark.parametrize("newick,labels", [
    ("(a,b)", ("a", "b")), ("(a,b) ; \n", ("a", "b")), ("(a,b);;", ("a", "b")),
    ("('a;x',b);", ("a;x", "b")), ("[one; two](a,b);", ("a", "b")), ("(a,b);[end; of it]", ("a", "b")),
])
def test_a_semicolon_elsewhere_does_not_make_it_several(newick, labels):
    assert st.Trees(newick).taxa.labels == st.Trees([newick]).taxa.labels == labels
