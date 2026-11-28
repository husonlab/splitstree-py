"""Bootstrapping, which is the one place this package cannot just call compute().

The three bootstraps resample the original alignment and replay the pipeline that
produced their input. Both come from the input's history when it has one, and must be
passed when it does not. The test that matters is the last one: the same bootstrap built as a SplitsTree workflow, the way the application does it,
must give the same answer as the Python call.
"""

import pytest

import splitstree as st


@pytest.fixture(scope="module")
def data():
    taxa = st.Taxa(list("abcde"))
    chars = st.Characters(
        ["ACGTACGTACGGTTACGTAC", "ACGTACGTAAGGTTACGTAA", "TCGTACGTACGGTAACGTAC",
         "TCGAACGTACGGTAACCTAC", "TCGAACGTAAGCTAACCTAA"], taxa, datatype="DNA")
    distances = st.hamming_distance(chars)
    return {
        "characters": chars,
        "pipeline": [st.HammingDistance(), st.NeighborJoining()],
        "trees": st.neighbor_joining(distances),
        "splits": st.neighbor_net(distances),
        "splits_pipeline": [st.HammingDistance(), st.NeighborNet()],
    }


# ------------------------------------------------------------------- they run

def test_bootstrap_tree_annotates_the_tree(data):
    out = st.bootstrap_tree(data["trees"], characters=data["characters"],
                            pipeline=data["pipeline"], replicates=50, random_seed=42)
    assert isinstance(out, st.Trees) and len(out) == 1
    # tree names are not on the Python wrapper yet, so ask the Java block
    assert str(out._block.getTree(1).getName()).endswith("-bootstrapped")
    # support values ride on the internal nodes, so the newick is not the input newick
    assert out.newick[0] != data["trees"].newick[0]


def test_bootstrap_splits_gives_every_split_a_confidence(data):
    out = st.bootstrap_splits(data["splits"], characters=data["characters"],
                              pipeline=data["splits_pipeline"], replicates=50, random_seed=42)
    assert isinstance(out, st.Splits) and len(out) > 0
    assert all(0.0 <= s.confidence <= 100.0 for s in out)


def test_bootstrap_tree_splits_turns_a_tree_into_supported_splits(data):
    out = st.bootstrap_tree_splits(data["trees"], characters=data["characters"],
                                   pipeline=data["pipeline"], replicates=50, random_seed=42)
    assert isinstance(out, st.Splits) and len(out) > 0
    assert max(s.confidence for s in out) == 100.0


def test_the_class_form_takes_the_same_arguments(data):
    out = st.BootstrapTree(replicates=50, random_seed=42).apply(
        data["trees"], characters=data["characters"], pipeline=data["pipeline"])
    assert len(out) == 1


# ------------------------------------------------------- the arguments are checked

def test_a_tree_with_no_history_needs_both_and_says_why(data):
    """Built from Newick, the tree carries no record of an alignment to resample."""
    bare = st.Trees(data["trees"].newick)
    with pytest.raises(TypeError, match="needs characters= and pipeline=.*resamples"):
        st.bootstrap_tree(bare, replicates=10)
    with pytest.raises(TypeError, match="needs characters= and pipeline="):
        st.bootstrap_tree(bare, pipeline=data["pipeline"])


def test_characters_that_are_not_in_the_history_are_refused(data):
    other = st.Characters(data["characters"].sequences, list("abcde"), datatype="DNA")
    with pytest.raises(TypeError, match="leading back to the characters given"):
        st.bootstrap_tree(data["trees"], characters=other, replicates=10)


def test_pipeline_is_required_when_given_characters_have_no_route(data):
    bare = st.Trees(data["trees"].newick)
    with pytest.raises(TypeError, match="needs characters= and pipeline="):
        st.bootstrap_tree(bare, characters=data["characters"])


# ---------------------------------------------------- the history supplies both

def test_the_history_gives_the_same_answer_as_naming_both(data):
    """Inferred from how data["trees"] was computed, and stated by hand: the same tree."""
    inferred = st.bootstrap_tree(data["trees"], replicates=50, random_seed=42)
    stated = st.bootstrap_tree(data["trees"], characters=data["characters"],
                               pipeline=data["pipeline"], replicates=50, random_seed=42)
    assert inferred.newick == stated.newick


def test_the_history_finds_the_pipeline_for_given_characters(data):
    out = st.bootstrap_tree(data["trees"], characters=data["characters"],
                            replicates=50, random_seed=42)
    stated = st.bootstrap_tree(data["trees"], characters=data["characters"],
                               pipeline=data["pipeline"], replicates=50, random_seed=42)
    assert out.newick == stated.newick


def test_the_history_carries_the_options_of_each_step():
    """A pipeline step with a non-default option must be replayed with that option."""
    chars = st.datasets.load("primates")
    splits = st.NeighborNet(inference_algorithm="SplitsTree4")(st.jukes_cantor_distance(chars))
    out = st.bootstrap_splits(splits, replicates=20, random_seed=7)
    stated = st.bootstrap_splits(
        splits, characters=chars, replicates=20, random_seed=7,
        pipeline=[st.JukesCantorDistance(), st.NeighborNet(inference_algorithm="SplitsTree4")])
    by_split = lambda run: {frozenset(x.a): x.confidence for x in run}  # noqa: E731
    assert by_split(out) == by_split(stated)
    assert "InferenceAlgorithm=SplitsTree4" in st.methods(out)


def test_a_pipeline_of_classes_rather_than_instances_is_caught(data):
    with pytest.raises(TypeError, match=r"write NeighborJoining\(\) rather than NeighborJoining"):
        st.bootstrap_tree(data["trees"], characters=data["characters"],
                          pipeline=[st.HammingDistance(), st.NeighborJoining])


def test_a_pipeline_that_does_not_start_at_the_alignment_is_refused(data):
    with pytest.raises(st.SplitsTreeError, match="must start at CharactersBlock"):
        st.bootstrap_tree(data["trees"], characters=data["characters"],
                          pipeline=[st.NeighborJoining()])


def test_a_pipeline_ending_in_the_wrong_block_is_refused(data):
    with pytest.raises(st.SplitsTreeError, match="must end in TreesBlock"):
        st.bootstrap_tree(data["trees"], characters=data["characters"],
                          pipeline=[st.HammingDistance()])


def test_a_pipeline_that_does_not_compose_is_refused(data):
    with pytest.raises(st.SplitsTreeError, match="does not compose"):
        st.bootstrap_tree(data["trees"], characters=data["characters"],
                          pipeline=[st.HammingDistance(), st.NeighborJoining(), st.NeighborJoining()])


def test_the_wrong_input_block_is_refused_before_computing(data):
    with pytest.raises(TypeError, match="takes trees, not splits"):
        st.bootstrap_tree(data["splits"], characters=data["characters"],
                          pipeline=data["pipeline"])


# ------------------------------------------------------------------ reproducibility

def test_the_same_seed_gives_the_same_support(data):
    runs = [st.bootstrap_tree_splits(data["trees"], characters=data["characters"],
                                     pipeline=data["pipeline"], replicates=50, random_seed=42)
            for _ in range(3)]
    # by split, not by position: the ORDER splits come back in is not reproducible, which
    # is a property of SplitsTree's bootstrap rather than of this binding
    support = [{frozenset(s.a): s.confidence for s in run} for run in runs]
    assert support[0] == support[1] == support[2]


# ------------------------------------------------------- against the workflow route

def test_python_agrees_with_the_same_bootstrap_built_as_a_workflow(data):
    """The check that would catch a wrong pipeline being assembled underneath.

    Builds the analysis as a SplitsTree workflow - the application's own route, which
    finds the alignment and the pipeline by walking back through the workflow - and
    requires the Python call, which is told both, to produce the same annotated tree.
    """
    st.start()
    from splitstree6.algorithms.characters.characters2distances import HammingDistance
    from splitstree6.algorithms.distances.distances2trees import NeighborJoining
    from splitstree6.algorithms.trees.trees2trees import BootstrapTree
    from splitstree6.data import DistancesBlock, TreesBlock
    from splitstree6.workflow import Workflow

    workflow = Workflow(None)
    workflow.setupInputAndWorkingNodes(data["characters"].taxa._block, data["characters"]._block)
    distances_node = workflow.newDataNode(DistancesBlock())
    workflow.newAlgorithmNode(HammingDistance(), workflow.getWorkingTaxaNode(),
                              workflow.getWorkingDataNode(), distances_node)
    trees_node = workflow.newDataNode(TreesBlock())
    workflow.newAlgorithmNode(NeighborJoining(), workflow.getWorkingTaxaNode(),
                              distances_node, trees_node)
    boot_node = workflow.newDataNode(TreesBlock())
    java_boot = BootstrapTree()
    java_boot.setOptionReplicates(50)
    java_boot.setOptionRandomSeed(42)
    workflow.newAlgorithmNode(java_boot, workflow.getWorkingTaxaNode(), trees_node, boot_node)
    workflow.getInputTaxaFilterNode().restart()

    via_workflow = str(boot_node.getDataBlock().getTree(1).toBracketString(True))
    via_python = st.bootstrap_tree(data["trees"], characters=data["characters"],
                                   pipeline=data["pipeline"], replicates=50,
                                   random_seed=42).newick[0]
    assert via_python.rstrip(";") == via_workflow
    # and when the pipeline comes from the history rather than from the caller
    via_history = st.bootstrap_tree(data["trees"], replicates=50, random_seed=42).newick[0]
    assert via_history.rstrip(";") == via_workflow
