"""Tests for the JVM bootstrap.

Split deliberately into tests that need no JVM (fast, always runnable) and ones
that start it. Because a process gets one JVM once, the starting tests cannot be
isolated from each other - they share the JVM, and that is a fact about JPype
rather than a shortcoming of the tests.
"""

import os
import platform
import subprocess
import sys
from pathlib import Path

import pytest

import splitstree as st
from splitstree import _jvm


# ---------------------------------------------------------------- no JVM needed

@pytest.mark.parametrize("given,expected", [
    ("arm64", "arm64"), ("aarch64", "arm64"), ("AARCH64", "arm64"),
    ("x86_64", "x86_64"), ("amd64", "x86_64"), ("AMD64", "x86_64"), ("x64", "x86_64"),
    ("i386", "x86"), ("x86", "x86"),
    ("riscv64", "riscv64"),                 # unknown names pass through, lowercased
])
def test_arch_names_are_normalised(given, expected):
    """Python and Java spell architectures differently; comparing them raw
    would reject a perfectly good JVM."""
    assert _jvm._canonical_arch(given) == expected


def test_interpreter_arch_agrees_with_platform():
    assert _jvm.interpreter_arch() == _jvm._canonical_arch(platform.machine())


def test_probe_rejects_a_directory_that_is_not_a_java_home(tmp_path):
    jvm, why = _jvm._probe(tmp_path)
    assert jvm is None and "no bin" in why


def test_probe_rejects_a_missing_directory(tmp_path):
    jvm, why = _jvm._probe(tmp_path / "nope")
    assert jvm is None and why == "no such directory"


def test_jars_error_names_every_place_it_looked(monkeypatch, tmp_path):
    monkeypatch.setitem(_jvm._config, "jars", tmp_path)      # empty
    monkeypatch.setenv("SPLITSTREE_JARS", str(tmp_path))
    monkeypatch.setattr(_jvm, "__file__", str(tmp_path / "_jvm.py"))
    with pytest.raises(st.JarsNotFoundError) as e:
        _jvm.find_jars()
    text = str(e.value)
    assert "configure(jars=" in text and "SPLITSTREE_JARS" in text and "sync_jars" in text


def test_no_jvm_error_says_where_it_looked_and_how_to_fix(monkeypatch):
    """The most important error message in the package."""
    monkeypatch.setattr(_jvm, "_candidates", lambda: [
        ("splitstree.configure(jvm_path=...)", None),
        ("$JAVA_HOME", Path("/definitely/not/a/jdk")),
    ])
    with pytest.raises(st.JvmNotFoundError) as e:
        _jvm.find_jvm()
    text = str(e.value)
    assert "No usable Java runtime found" in text
    assert _jvm.interpreter_arch() in text            # says what it needs
    assert "/definitely/not/a/jdk" in text            # says what it tried
    assert "rejected:" in text                        # says why
    assert "JAVA_HOME" in text                        # says how to fix


# -------------------------------------------------------------------- needs a JVM

def test_start_is_idempotent_and_finds_a_jvm():
    st.start()
    st.start()
    assert st.is_started()
    chosen = st.jvm()
    assert chosen.version >= _jvm.MINIMUM_JAVA_VERSION
    assert chosen.arch == _jvm.interpreter_arch()
    assert chosen.library.is_file()


def test_configure_after_start_raises_rather_than_being_ignored():
    st.start()
    with pytest.raises(st.AlreadyStartedError):
        st.configure(heap="16G")


def test_splitstree_version_is_readable():
    assert isinstance(st.splitstree_version(), str)


def test_the_algorithms_are_reachable_and_give_the_known_answer():
    """The five-taxon fixture from the spike, whose answer is known independently."""
    st.start()
    from java.util import Arrays
    from jloda.util.progress import ProgressSilent
    from splitstree6.algorithms.distances.distances2splits import NeighborNet
    from splitstree6.data import DistancesBlock, SplitsBlock, TaxaBlock
    import numpy as np

    taxa = TaxaBlock()
    taxa.addTaxaByNames(Arrays.asList(["a", "b", "c", "d", "e"]))
    d = np.array([[0, 2, 5, 6, 6], [2, 0, 5, 6, 6], [5, 5, 0, 3, 3],
                  [6, 6, 3, 0, 2], [6, 6, 3, 2, 0]], dtype=np.float64)
    dist = DistancesBlock()
    dist.setNtax(5)
    dist.set(d)

    splits = SplitsBlock()
    NeighborNet().compute(ProgressSilent(), taxa, dist, splits)
    assert int(splits.getNsplits()) == 7
    assert round(float(splits.getFit()), 1) == 100.0


# ------------------------------------------------------- quiet and capture

def test_quiet_is_on_by_default():
    """Decided 2026-08-18: a library should not print progress chatter, and Java users
    do not see this output either unless they open the message window."""
    from splitstree import _jvm
    assert _jvm._config["quiet"] is True


def test_java_stderr_is_captured_not_discarded(capfd):
    """The Python equivalent of opening the message window."""
    st.start()
    st.clear_java_messages()
    from java.lang import System as JSystem
    JSystem.err.println("a message from Java")

    out, err = capfd.readouterr()
    assert "a message from Java" not in err          # not on the console
    assert "a message from Java" in st.java_messages()  # but not lost either


def test_java_messages_can_be_cleared():
    st.start()
    from java.lang import System as JSystem
    JSystem.err.println("transient")
    assert st.java_messages(clear=True)
    assert st.java_messages() == ""


def test_algorithm_chatter_is_captured():
    """The real case: NeighborNet writes three lines unless progress is silent."""
    import numpy as np
    from jloda.util.progress import ProgressPercentage
    from splitstree6.algorithms.distances.distances2splits import NeighborNet
    from splitstree6.data import SplitsBlock

    st.start()
    st.clear_java_messages()
    a = np.array([[0., 2., 5., 6., 6.], [2., 0., 5., 6., 6.], [5., 5., 0., 3., 3.],
                  [6., 6., 3., 0., 2.], [6., 6., 3., 2., 0.]])
    d = st.Distances(a, list("abcde"))
    NeighborNet().compute(ProgressPercentage(), d.taxa._block, d._block, SplitsBlock())
    assert "NNet algorithm" in st.java_messages()
