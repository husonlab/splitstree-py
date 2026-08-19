"""The generated algorithm surface.

Data-driven over every generated class, so a new algorithm is covered the day it is
generated rather than when someone remembers to write a test.
"""

import inspect

import numpy as np
import pytest

import splitstree as st
from splitstree._algorithm import Algorithm

ALL = [getattr(st.algorithms, n) for n in st.algorithms.__all__
       if inspect.isclass(getattr(st.algorithms, n))]


@pytest.fixture(scope="module")
def data():
    taxa = st.Taxa(list("abcde"))
    m = np.array([[0, 2, 5, 6, 6], [2, 0, 5, 6, 6], [5, 5, 0, 3, 3],
                  [6, 6, 3, 0, 2], [6, 6, 3, 2, 0]], dtype=float)
    dist = st.Distances(m, taxa)
    return {
        "DistancesBlock": dist,
        "SplitsBlock": st.neighbor_net(dist),
        "TreesBlock": st.Trees(["((a,b),(c,(d,e)));", "((a,c),(b,(d,e)));"], taxa=taxa),
        "CharactersBlock": st.Characters(
            ["ACGTACGTAC", "ACGTACGTAA", "TCGTACGTAC", "TCGAACGTAC", "TCGAACGTAA"], taxa,
            datatype="DNA"),
    }


# --------------------------------------------------------------- the surface

def test_the_expected_number_of_algorithms_is_generated():
    assert len(ALL) == 86, f"generated {len(ALL)}; regenerate and update this number deliberately"


def test_every_algorithm_has_both_a_class_and_a_function():
    for cls in ALL:
        from tools.generate import snake  # noqa: PLC0415
        assert hasattr(st, snake(cls.__name__)), f"no function for {cls.__name__}"


@pytest.mark.parametrize("cls", ALL, ids=lambda c: c.__name__)
def test_algorithm_metadata_is_complete(cls):
    assert issubclass(cls, Algorithm)
    assert cls._java_class and cls._from_block and cls._to_block
    assert cls.__doc__ and len(cls.__doc__) > 20
    sig = inspect.signature(cls.__init__)
    for name in cls._option_names:
        assert name in sig.parameters, f"{cls.__name__}: {name} missing from __init__"
        assert name == name.lower(), f"{cls.__name__}: {name} is not snake_case"


@pytest.mark.parametrize("cls", ALL, ids=lambda c: c.__name__)
def test_algorithm_instantiates_and_builds_its_java_object(cls):
    """Catches a renamed or retyped option: _new_java looks every one up by name."""
    cls()._new_java()


@pytest.mark.parametrize("cls", ALL, ids=lambda c: c.__name__)
def test_options_round_trip_python_to_java_and_back(cls):
    """Set each option to its own current value and read it back."""
    from splitstree6.options import Option
    alg = cls()
    java = alg._new_java()
    by_name = {str(o.getName()): o for o in Option.getAllOptions(java)}
    for py_name, java_name in cls._option_names.items():
        current = by_name[java_name].getProperty().getValue()
        if current is None:
            continue
        reapplied = cls(**{py_name: str(current) if by_name[java_name].getLegalValues()
                           else current})._new_java()
        again = {str(o.getName()): o for o in Option.getAllOptions(reapplied)}
        assert str(again[java_name].getProperty().getValue()) == str(current)


def test_an_unknown_option_is_rejected_by_name():
    """Python's own signature check catches this first, because the generated __init__
    names every option explicitly - which is a better message than the base class's."""
    with pytest.raises(TypeError, match="unexpected keyword argument 'bogus'"):
        st.NeighborNet(bogus=1)
    # the base class still guards the path that bypasses the generated signature
    with pytest.raises(TypeError, match="no option"):
        st.NeighborNet.__mro__[1](bogus=1)


def test_a_bad_enum_value_lists_the_legal_ones():
    with pytest.raises(ValueError, match=r"is not one of \['GradientProjection'"):
        st.NeighborNet(inference_algorithm="Nonsense")._new_java()


def test_wrong_input_type_is_refused_before_computing(data):
    with pytest.raises(TypeError, match="takes distances, not trees"):
        st.neighbor_net(data["TreesBlock"])


# ------------------------------------------------------------------- running

def test_algorithms_run_and_agree_with_java(data):
    """The five-taxon fixture, whose answers the Java probes established."""
    splits = st.neighbor_net(data["DistancesBlock"])
    assert len(splits) == 7 and round(splits.fit, 1) == 100.0
    assert st.neighbor_joining(data["DistancesBlock"]).newick[0].startswith("(")


def test_options_change_the_answer_or_at_least_are_honoured(data):
    d = data["DistancesBlock"]
    for algorithm in ("GradientProjection", "ActiveSet", "APGD", "SplitsTree4"):
        out = st.neighbor_net(d, inference_algorithm=algorithm)
        assert len(out) == 7, f"{algorithm} gave {len(out)} splits"


def test_reports_return_text(data):
    text = st.shapley_values(data["SplitsBlock"])
    assert isinstance(text, str) and "Shapley" in text


def test_chaining_blocks_between_algorithms(data):
    """distances -> splits -> tree, each output feeding the next."""
    splits = st.neighbor_net(data["DistancesBlock"])
    tree = st.greedy_tree(splits)
    assert len(tree) == 1 and set(tree.taxa.labels) == set("abcde")


# Algorithms that cannot run standalone, with the reason. Every one was found by the
# smoke test below rather than by reading, and each is a SplitsTree-side constraint
# rather than a gap in this package. Reported to Daniel 2026-08-18.
NEEDS_WORKFLOW = {
    # The bootstraps need the original alignment AND the chain of algorithms between it and
    # their input, so each replicate can be pushed through the same pipeline. That is more
    # than an extra data block, so IUsesCharacters does not cover them; see 50_todo.md in
    # splitstree6.
    "BootstrapSplits": "needs the workflow: resamples the alignment and replays the pipeline",
    "BootstrapTreeSplits": "needs the workflow: resamples the alignment and replays the pipeline",
    "BootstrapTree": "needs the workflow: resamples the alignment and replays the pipeline",
    # MedianJoining, MinSpanningNetwork and MinSpanningTree used to be here too. They now
    # take the characters explicitly (IUsesCharacters) and run standalone.
}

NEEDS_EXTERNAL_PROGRAM = {
    "ExternalProgram", "ExternalDistance2Network", "ExternalTrees2Trees", "ALTSExternal",
}

NEEDS_OTHER_INPUT = {
    "ILSContractor": "requires rooted trees; the fixture is unrooted",
}


@pytest.mark.parametrize("cls", ALL, ids=lambda c: c.__name__)
def test_every_algorithm_runs_or_says_why_not(cls, data):
    """A smoke test of the whole catalogue on canonical input.

    Not every algorithm applies to a five-taxon fixture, so isApplicable returning false
    is an acceptable outcome. So is an algorithm that needs an external program, or a
    kind of input this fixture does not provide. What is NOT acceptable is an unexplained
    Java exception - that is either a SplitsTree defect or a gap in this package, and
    either way it should be looked at rather than absorbed.
    """
    name = cls.__name__
    if name in NEEDS_WORKFLOW:
        pytest.xfail(f"cannot run standalone: {NEEDS_WORKFLOW[name]}")
    if name in NEEDS_EXTERNAL_PROGRAM:
        pytest.skip("needs an external executable to be configured")
    if name in NEEDS_OTHER_INPUT:
        pytest.skip(NEEDS_OTHER_INPUT[name])

    block = data.get(cls._from_block)
    if block is None:
        pytest.skip(f"no canonical input for {cls._from_block}")
    try:
        out = cls().apply(block)
    except st.SplitsTreeError as ex:
        pytest.skip(f"not applicable: {ex}")
    assert out is not None


def test_autumn_does_not_leave_the_jvm_alive():
    """ProgressMover used to run a non-daemon thread in a while(true) that swallowed the
    interrupt from shutdownNow(), so any process that ran Autumn never exited. Fixed
    2026-08-18; this asserts the thread is gone rather than that the answer is right."""
    st.start()
    from java.lang import Thread as JThread
    trees = st.Trees(["((a,b),(c,(d,e)));", "((a,c),(b,(d,e)));"])
    st.AutumnAlgorithm().apply(trees)
    lingering = [str(t.getName()) for t in JThread.getAllStackTraces().keySet()
                 if not t.isDaemon() and str(t.getName()) != "main"]
    assert not lingering, f"non-daemon threads left running: {lingering}"
