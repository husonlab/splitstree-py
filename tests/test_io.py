"""Reading and writing.

The round-trip test is data-driven over the whole writer matrix - every block type
in every format SplitsTree offers for it - so a new exporter is covered the day it
is added.

The tests that read the SplitsTree examples/ corpus are skipped unless
$SPLITSTREE_EXAMPLES points at it, so a fresh clone with no data still runs green.
"""

import os
from pathlib import Path

import numpy as np
import pytest

import splitstree as st

EXAMPLES = os.environ.get("SPLITSTREE_EXAMPLES")
needs_examples = pytest.mark.skipif(not EXAMPLES, reason="set $SPLITSTREE_EXAMPLES to the SplitsTree examples/ directory")


# ------------------------------------------------------------------ discovery

def test_formats_come_from_java_not_from_a_hardcoded_list():
    assert "Nexus" in st.input_formats()
    assert "FastA" in st.input_formats()
    assert "Unknown" not in st.input_formats()
    assert "Nexus" in st.output_formats()


def test_exporters_are_per_block_type():
    d = st.Distances(np.zeros((2, 2)), ["a", "b"])
    t = st.Trees(["(a,b);"])
    assert "Newick" in st.output_formats(t)
    assert "Newick" not in st.output_formats(d)      # no such thing as Newick distances


# ---------------------------------------------------------------------- read

def test_read_missing_file():
    with pytest.raises(FileNotFoundError):
        st.read("/no/such/file.nex")


def test_read_nonsense_file_says_what_is_readable(tmp_path):
    p = tmp_path / "junk.xyz"
    p.write_text("this is not a phylogenetic anything\n")
    with pytest.raises(st.SplitsTreeError) as e:
        st.read(p)
    assert "Nexus" in str(e.value)                   # tells you what it can read


def test_typed_reader_rejects_the_wrong_kind(tmp_path):
    p = tmp_path / "t.tre"
    p.write_text("((a,b),c);\n")
    assert len(st.read_trees(p)) == 1
    with pytest.raises(st.SplitsTreeError, match="not distances"):
        st.read_distances(p)


# -------------------------------------------------------------- round trips

def _fixtures():
    taxa = ["alpha", "beta", "gamma", "delta"]
    m = np.array([[0, 2, 5, 6], [2, 0, 5, 6], [5, 5, 0, 3], [6, 6, 3, 0]], dtype=float)
    dist = st.Distances(m, taxa)

    from jloda.util.progress import ProgressSilent
    from splitstree6.algorithms.distances.distances2splits import NeighborNet
    from splitstree6.data import SplitsBlock
    sb = SplitsBlock()
    NeighborNet().compute(ProgressSilent(), dist.taxa._block, dist._block, sb)

    return {
        "Characters": st.Characters(["ACGTACGT", "ACGTACGA", "TCGTACGT", "TCGAACGT"], taxa, datatype="DNA"),
        "Distances": dist,
        "Splits": st.Splits(_block=sb, _taxa=dist.taxa),
        "Trees": st.Trees(["((alpha,beta),(gamma,delta));"]),
    }


def _cases():
    st.start()
    out = []
    for name, block in _fixtures().items():
        for fmt in st.output_formats(block):
            out.append(pytest.param(name, block, fmt, id=f"{name}-{fmt}"))
    return out


@pytest.mark.parametrize("name,block,fmt", _cases())
def test_every_writer_produces_something_and_reads_back_if_readable(name, block, fmt, tmp_path):
    path = tmp_path / f"{name}.{fmt.lower()}"
    st.write(block, path, format=fmt)
    assert path.is_file() and path.stat().st_size > 0, f"{fmt} wrote nothing"

    if fmt not in st.input_formats():
        return                                        # PlainText and friends are write-only

    back = st.read(path, format=fmt)
    assert len(back.taxa) == len(block.taxa), f"{name} as {fmt}: taxa {len(block.taxa)} -> {len(back.taxa)}"
    assert set(back.taxa.labels) == set(block.taxa.labels)


def test_distances_survive_a_nexus_round_trip(tmp_path):
    """Values, not just shape."""
    m = np.array([[0, 2, 5], [2, 0, 4], [5, 4, 0]], dtype=float)
    d = st.Distances(m, ["a", "b", "c"])
    p = st.write(d, tmp_path / "d.nex")
    assert np.allclose(st.read(p).matrix, m)


def test_write_infers_the_format_from_the_suffix(tmp_path):
    t = st.Trees(["((a,b),c);"])
    p = st.write(t, tmp_path / "t.tree")
    assert p.read_text().strip().startswith("(")


def test_nexus_is_written_as_a_complete_file_by_default(tmp_path):
    """SplitsTree's plain Nexus exporter emits a bare block, which its own reader
    then rejects. write() prepends the header and TAXA block so the file works."""
    d = st.Distances(np.zeros((2, 2)), ["a", "b"])
    complete = st.write(d, tmp_path / "complete.nex")
    text = complete.read_text()
    assert text.lstrip().startswith("#nexus") and "BEGIN TAXA" in text
    assert st.detect(complete) == ("DistancesBlock", "Nexus")

    fragment = st.write(d, tmp_path / "fragment.nex", prepend_taxa=False)
    assert "BEGIN TAXA" not in fragment.read_text()
    assert st.detect(fragment)[0] == "Unknown"        # not a standalone file, by design


def test_write_rejects_an_impossible_format(tmp_path):
    d = st.Distances(np.zeros((2, 2)), ["a", "b"])
    with pytest.raises(st.SplitsTreeError, match="Available for this block"):
        st.write(d, tmp_path / "d.tre", format="Newick")


# ------------------------------------------------------- the examples corpus

# Files in the corpus that SplitsTree's detector claims but its readers cannot read.
# These are SplitsTree-side issues, not packaging ones, and are recorded so that a NEW
# failure is caught while these do not block. Reported to Daniel 2026-08-18.
KNOWN_UNREADABLE = {
    "genomes/domestic-mtdna.fasta": "ragged FastA: line 482 has the wrong length",
    "programs/beast2/Darwins-finches.xml": "BEAST2 input XML, claimed as Nexml; no trees in it",
    "publications/Greenhill2015/beast2/huon.xml": "BEAST2 input XML, claimed as Nexml; no trees in it",
    "programs/dendroscope3/fishes/both-hybrid.nexml": "Nexml but the reader finds no trees",
    "publications/Gruenstaeudl2019/genewise-alignments/ML-trees-rerooted.tree": "Newick the reader rejects at position 81",
    "publications/Gruenstaeudl2019/genewise-alignments/nj.workf6": "a SplitsTree5 workflow file, claimed as Nexus characters, reads as empty",
}


@needs_examples
def test_reads_the_examples_corpus():
    """Every file in examples/ that SplitsTree claims it can read, is read.

    Failures here are the interesting ones: a file the detector claims and the reader
    then chokes on is a real defect in SplitsTree, not in this package.
    """
    root = Path(EXAMPLES)
    claimed, read_ok, failures = 0, 0, []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix in (".stree6", ".pdf", ".png", ".svg", ".txt", ".gz"):
            continue
        try:
            kind, fmt = st.detect(path)
        except Exception:                             # noqa: BLE001
            continue
        if kind == "Unknown" or fmt == "Unknown":
            continue
        claimed += 1
        try:
            block = st.read(path)
            assert len(block.taxa) > 0, f"{path.name}: read but no taxa"
            read_ok += 1
        except Exception as ex:                       # noqa: BLE001
            failures.append(f"{path.relative_to(root)} [{kind}/{fmt}]: {type(ex).__name__}: {ex}")

    print(f"\n{read_ok}/{claimed} readable files read")
    assert claimed > 10, "found suspiciously few readable files - is $SPLITSTREE_EXAMPLES right?"

    unexpected = [f for f in failures if f.split(" [")[0] not in KNOWN_UNREADABLE]
    fixed = sorted(set(KNOWN_UNREADABLE) - {f.split(" [")[0] for f in failures})
    if fixed:
        print("no longer failing - remove from KNOWN_UNREADABLE:\n  " + "\n  ".join(fixed))
    assert not unexpected, ("files the detector claimed but the reader could not read:\n"
                            + "\n".join(unexpected))
