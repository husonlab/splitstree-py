"""The interface a user meets: datasets, history and methods text, drawing, conversions.

Each test states a property the documentation promises. Where a number is asserted it is
one SplitsTree itself established (a split count, a node count), not one this package
computed, because this package computes nothing.
"""

import re
import warnings

import numpy as np
import pytest

import splitstree as st


# ------------------------------------------------------------------------ datasets

def test_every_bundled_dataset_loads_as_what_it_says():
    expected = {"primates": st.Characters, "algae": st.Characters, "buttercups": st.Characters,
                "dolphins": st.Characters, "dolphins_binary": st.Characters,
                "popart": st.Characters, "six_trees": st.Trees, "cichlids": st.Trees,
                "cardona": st.Trees}
    assert sorted(expected) == st.datasets.names()
    for name, kind in expected.items():
        block = st.datasets.load(name)
        assert isinstance(block, kind), name
        assert st.datasets.path(name).is_file()


def test_dataset_descriptions_agree_with_the_files():
    """A description is documentation; it must not say 31 taxa when the file has 37."""
    for name in st.datasets.names():
        info = st.datasets.info(name)
        block = info.load()
        numbers = [int(x) for x in re.findall(r"(\d+) (?:taxa|haplotypes)", info.holds)]
        if numbers:
            assert numbers[0] == len(block.taxa), f"{name}: says {numbers[0]}, has {len(block.taxa)}"
        sites = re.findall(r"x (\d+) sites", info.holds)
        if sites:
            assert int(sites[0]) == block.nchar, name


def test_an_unknown_dataset_lists_the_known_ones():
    with pytest.raises(KeyError, match="primates"):
        st.datasets.load("nonesuch")


# ------------------------------------------------------------- history and methods

def test_history_records_file_algorithm_and_options(primates):
    splits = st.NeighborNet(inference_algorithm="SplitsTree4")(st.hamming_distance(primates))
    steps = splits.history()
    assert steps[0].path and steps[0].path.endswith("primates.nex")
    assert [type(s.algorithm).__name__ for s in steps[1:]] == ["HammingDistance", "NeighborNet"]
    assert steps[-1].algorithm.options == {"inference_algorithm": "SplitsTree4"}


def test_methods_text_is_sentences_and_references(primates):
    d = st.hamming_distance(primates)
    text = st.methods(st.neighbor_net(d), st.neighbor_joining(d))
    assert text.startswith("Methods:\nAnalysis was performed using SplitsTree ")
    assert "The original input consisted of 12 taxa and 12 DNA sequences of length 898." in text
    # the shared step is described once
    assert text.count("The Hamming Distance method") == 1
    assert "The Neighbor Net method (Bryant & Moulton 2004, Bryant & Huson 2023)" in text
    assert "References:\n" in text
    refs = st.citations(st.neighbor_net(d))
    assert "Bryant & Moulton 2004" in refs and "Huson and Bryant 2024" in refs


def test_methods_names_options_that_differ_from_the_default(primates):
    tree = st.bootstrap_tree(st.neighbor_joining(st.hamming_distance(primates)),
                             replicates=20, random_seed=3)
    assert "Replicates=20" in st.methods(tree) and "RandomSeed=3" in st.methods(tree)


def test_a_report_is_a_string_with_a_history(primates):
    r = st.delta_score(st.hamming_distance(primates))
    assert isinstance(r, str) and isinstance(r, st.Report)
    assert "Delta score" in r
    assert type(r.history()[-1].algorithm).__name__ == "DeltaScore"


def test_a_block_built_in_python_starts_its_own_history():
    d = st.Distances(np.array([[0, 1, 2], [1, 0, 2], [2, 2, 0]], float), list("abc"))
    assert len(d.history()) == 1 and d.history()[0].is_origin
    sub = st.hamming_distance(st.datasets.load("primates")).subset(["Pan", "Gorilla", "Pongo"])
    assert sub.history()[0].is_origin and "derived from" in sub.history()[0].path


# -------------------------------------------------------- what SplitsTree adds on top

def test_network_type_is_stamped_as_the_workflow_does(primates):
    """Direct compute() skips the workflow's stampNetworkType; apply() must not."""
    haplotypes = st.median_joining(st.datasets.load("popart"))
    assert haplotypes.network_type == "HaplotypeNetwork"
    assert st.min_spanning_network(st.hamming_distance(primates)).network_type == "DistanceNetwork"


def test_the_sequences_behind_distances_reach_the_algorithms_that_use_them():
    pytest.importorskip("networkx")
    chars = st.datasets.load("dolphins")
    d = st.hamming_distance(chars)
    with_history = st.min_spanning_network(d).to_networkx()
    without = st.min_spanning_network(st.Distances(d.matrix, d.taxa.labels)).to_networkx()
    assert all("sites" in a for *_, a in with_history.edges(data=True))
    assert not any("sites" in a for *_, a in without.edges(data=True))


def test_an_experimental_algorithm_warns_once():
    from splitstree import _algorithm
    experimental = [c for c in vars(st.algorithms).values()
                    if isinstance(c, type) and issubclass(c, _algorithm.Algorithm)
                    and "**Experimental**" in (c.__doc__ or "")]
    if not experimental:
        pytest.skip("no algorithm is marked experimental in this SplitsTree")
    cls = experimental[0]
    _algorithm._warned.discard(cls.__name__)
    java = cls()._new_java()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        _algorithm._warn_if_experimental(cls(), java)
        _algorithm._warn_if_experimental(cls(), java)
    assert len(caught) == 1 and "experimental" in str(caught[0].message)


def test_an_input_problem_java_reports_is_a_splitstree_error():
    """SplitsTree reports bad input with an IOException; the user gets its message."""
    with pytest.raises(st.SplitsTreeError, match="AntiConsensusNetwork: .*incomplete taxa") as info:
        st.anti_consensus_network(st.datasets.load("cichlids"))
    assert type(info.value.__cause__).__name__.endswith("IOException")


def test_trees_from_newick_get_the_flags_the_newick_reader_sets():
    """LSATree checks isReticulated, ClusterNetwork isPartial: a block built from strings
    must set them the way NewickReader does, or those algorithms refuse it."""
    net = st.Trees(["((t1,((t2,(t3,(t4)Y#H1)g)e,(((Y#H1,t5)h,t6)f)X#H2)c)a,((X#H2,t7)d,t8)b)r;"])
    assert net.reticulated and net.rooted and not net.partial
    assert len(st.lsa_tree(net)) == 1
    partial = st.Trees(["((a,b),c);", "((a,b),d);"])
    assert partial.partial and not partial.reticulated
    assert not st.Trees(["((a,b),c);"], rooted=False).rooted


# ------------------------------------------------------------------ array options

def test_vector_and_matrix_options_reach_java():
    chars = st.datasets.load("primates")
    skew = [0.4, 0.1, 0.1, 0.4]
    assert list(st.GTRDistance(base_frequencies=skew)._new_java().getOptionBaseFrequencies()) == skew
    # F81 uses the base frequencies directly
    assert not np.allclose(st.f81_distance(chars).matrix,
                           st.f81_distance(chars, base_frequencies=skew).matrix)
    # GTR's exact distance is computed from the observed pair frequencies, so its model
    # parameters only matter for the maximum-likelihood distance
    ml = st.gtr_distance(chars, use_ml_distances=True).matrix
    default_rates = np.full((4, 4), 1.0) - 4 * np.eye(4)
    assert np.allclose(ml, st.gtr_distance(chars, use_ml_distances=True,
                                           rate_matrix=default_rates).matrix)
    other_rates = np.array([[-3, 1, 1.5, 0.5], [1, -2.5, 0.5, 1], [1.5, 0.5, -3, 1],
                            [0.5, 1, 1, -2.5]])
    assert not np.allclose(ml, st.gtr_distance(chars, use_ml_distances=True,
                                               rate_matrix=other_rates).matrix)


def test_array_options_are_shape_checked():
    with pytest.raises(ValueError, match="must be a square matrix"):
        st.GTRDistance(rate_matrix=[[1, 2, 3]])._new_java()
    with pytest.raises(ValueError, match="must be one-dimensional"):
        st.GTRDistance(base_frequencies=[[0.25, 0.25], [0.25, 0.25]])._new_java()


def test_a_string_list_option_takes_one_label_or_several():
    trees = st.neighbor_joining(st.hamming_distance(st.datasets.load("primates")))
    one = st.reroot_or_reorder_trees(trees, root_by="OutGroup", out_group_taxa="Lemur_catta")
    many = st.reroot_or_reorder_trees(trees, root_by="OutGroup", out_group_taxa=["Lemur_catta"])
    assert one.newick == many.newick


# ---------------------------------------------------------------------- version

def test_the_version_is_the_release_and_java_agrees():
    from splitstree._jvm import build_info
    version = st.splitstree_version()
    assert re.match(r"\d+\.\d+\.\d+", version), version
    recorded = build_info().get("version")
    if recorded:
        assert version == recorded


# ------------------------------------------------------------------- discovery

def test_list_algorithms_covers_the_catalogue_and_filters():
    everything = st.list_algorithms()
    assert len(everything) == len([n for n in st.algorithms.__all__ if n[0].isupper()])
    nets = st.list_algorithms("distances", "splits")
    assert {a.function for a in nets} >= {"neighbor_net", "split_decomposition"}
    assert all(callable(getattr(st, a.function)) for a in everything)
    with pytest.raises(ValueError, match="unknown kind"):
        st.list_algorithms("alignments")


# ------------------------------------------------------------------ conversions

def test_distances_round_trip_through_pandas(primates):
    pytest.importorskip("pandas")
    d = st.hamming_distance(primates)
    frame = d.to_pandas()
    assert list(frame.index) == list(d.taxa.labels)
    back = st.Distances.from_pandas(frame)
    assert np.array_equal(back.matrix, d.matrix)
    assert d.distance("Pan", "Homo_sapiens") == frame.loc["Pan", "Homo_sapiens"]


def test_characters_round_trip_through_a_dict(primates):
    again = st.Characters.from_dict(primates.to_dict(), datatype="DNA")
    assert again.sequences == primates.sequences
    sub = primates.subset(["Pan", "Gorilla"])
    assert sub.taxa.labels == ("Pan", "Gorilla") and sub.nchar == primates.nchar


def test_characters_from_any_biopython_like_records(primates):
    class Record:
        def __init__(self, id, seq):
            self.id, self.seq = id, seq
    records = [Record(t, s) for t, s in primates.to_dict().items()]
    assert st.Characters.from_biopython(records).sequences == primates.sequences


def test_splits_as_a_matrix_and_a_table(primates):
    splits = st.neighbor_net(st.hamming_distance(primates))
    m = splits.to_matrix()
    assert m.shape == (len(splits), 12) and set(np.unique(m)) <= {0, 1}
    assert len(splits.nontrivial()) == len(splits) - sum(x.is_trivial() for x in splits)
    pd = pytest.importorskip("pandas")
    table = splits.to_pandas()
    assert isinstance(table, pd.DataFrame) and len(table) == len(splits)


def test_graphs_go_to_networkx():
    nx = pytest.importorskip("networkx")
    chars = st.datasets.load("primates")
    splits = st.neighbor_net(st.hamming_distance(chars))
    g = splits.to_networkx()
    assert isinstance(g, nx.Graph)
    assert sum(1 for _, t in g.nodes(data="taxa") if t) == 12
    tree = st.datasets.load("cardona").to_networkx()
    assert isinstance(tree, nx.DiGraph) and any(r for *_, r in tree.edges(data="reticulate"))
    net = st.median_joining(st.datasets.load("popart")).to_networkx()
    assert nx.is_connected(net)


# ------------------------------------------------------------------ layout, plot

def test_split_network_layouts_place_every_taxon(primates):
    splits = st.neighbor_net(st.hamming_distance(primates))
    outline = splits.layout("outline")
    network = splits.layout("splits")
    for lay in (outline, network):
        assert set(lay.leaf_points()) == set(primates.taxa.labels)
        assert np.isfinite(lay.points).all()
        assert lay.edge_split.min() >= 0 and lay.edge_split.max() < len(splits)
    assert outline.loops and network.n_edges > outline.n_edges
    # the two methods agree on where the taxa go (measured on 2026-08-17 in Java)
    a, b = outline.leaf_points(), network.leaf_points()
    assert all(np.allclose(a[t], b[t]) for t in a)


def test_tree_layouts_and_reticulations():
    pytest.importorskip("networkx")
    net = st.datasets.load("cardona")
    for layout in ("rectangular", "circular", "radial", "triangular"):
        lay = net.layout(0, layout=layout, scaling="early_branching")
        assert lay.n_nodes == net.to_networkx().number_of_nodes()
        assert np.isfinite(lay.points).all()
    assert net.layout(0).edge_reticulate.sum() == 4


def test_a_layout_does_not_change_the_block(primates):
    splits = st.neighbor_net(st.hamming_distance(primates))
    before = [(x.a, x.weight) for x in splits]
    splits.layout()
    assert [(x.a, x.weight) for x in splits] == before


@pytest.mark.needs_plot
def test_everything_drawable_draws(tmp_path, primates):
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt
    d = st.hamming_distance(primates)
    for name, draw in [
        ("outline", lambda: st.neighbor_net(d).plot()),
        ("splits", lambda: st.neighbor_net(d).plot(method="splits", highlight=[0, 1])),
        ("tree", lambda: st.neighbor_joining(d).plot(support=True)),
        ("radial", lambda: st.neighbor_joining(d).plot(layout="radial")),
        ("network", lambda: st.datasets.load("cardona").plot(scaling="early_branching")),
        ("haplotypes", lambda: st.median_joining(st.datasets.load("dolphins")).plot()),
    ]:
        ax = draw()
        path = tmp_path / f"{name}.png"
        ax.figure.savefig(path)
        assert path.stat().st_size > 5000, name
        plt.close(ax.figure)


def test_plot_says_what_to_install_when_matplotlib_is_missing(monkeypatch, primates):
    import builtins
    real = builtins.__import__

    def no_matplotlib(name, *a, **kw):
        if name.startswith("matplotlib"):
            raise ImportError(name)
        return real(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", no_matplotlib)
    with pytest.raises(ImportError, match=r'pip install "splitstree\[plot\]"'):
        st.neighbor_net(st.hamming_distance(primates)).plot()


@pytest.mark.needs_plot
def test_tree_labels_sit_beside_their_leaves():
    """The offset is measured along x: y counts leaves, x is branch length (a K2P tree
    is about 0.6 wide and 12 high, and a y-sized offset put labels a fifth of the width
    away)."""
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt
    tree = st.neighbor_joining(st.k2p_distance(st.datasets.load("primates")))
    lay = tree.layout()
    leaf_x = {t: p[0] for t, p in lay.leaf_points().items()}
    width = np.ptp(lay.points[:, 0])
    ax = tree.plot()
    placed = {t.get_text(): t.get_position()[0] for t in ax.texts}
    for taxon, x in leaf_x.items():
        assert 0 < placed[taxon] - x < 0.05 * width, taxon
    plt.close(ax.figure)


def test_display_labels_replace_taxon_labels():
    pytest.importorskip("matplotlib")
    import matplotlib.pyplot as plt
    splits = st.neighbor_net(st.hamming_distance(st.datasets.load("primates")))
    ax = splits.plot(labels={"Homo_sapiens": "human"})
    texts = {t.get_text() for t in ax.texts}
    assert "human" in texts and "Homo_sapiens" not in texts and "Pan" in texts
    plt.close(ax.figure)
    assert len(st.datasets.species_names()) == 99
