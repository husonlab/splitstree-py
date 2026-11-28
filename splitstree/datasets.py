"""Small example datasets, bundled with the package.

They are taken from the ``examples/`` directory of SplitsTree, chosen to cover each kind
of input - DNA, RNA, protein, binary characters, haplotypes, sets of trees and a rooted
network - while staying small enough to run in a second. They are what the
documentation, the examples and the tests use, so that everything there runs as it is.

    >>> import splitstree as st
    >>> st.datasets.names()
    ['algae', 'buttercups', 'cardona', 'cichlids', 'dolphins', 'dolphins_binary', ...]
    >>> chars = st.datasets.load("primates")
    >>> st.datasets.path("primates")            # the file itself, to pass elsewhere
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

_DIR = Path(__file__).resolve().parent / "data"


@dataclass(frozen=True)
class Dataset:
    name: str
    file: str
    holds: str
    description: str
    source: str

    @property
    def path(self) -> Path:
        return _DIR / self.file

    def load(self):
        from .io import read
        return read(self.path)

    def __str__(self) -> str:
        return f"{self.name:16} {self.holds:30} {self.description}"


_ALL = [
    Dataset("primates", "primates.nex", "DNA, 12 taxa x 898 sites",
            "DNA sequences of twelve primates, from lemur to human; the classic SplitsTree example.",
            "SplitsTree examples/programs/splitstree4/primates.nex"),
    Dataset("algae", "algae.nex", "RNA, 8 taxa x 920 sites",
            "RNA sequences of land plants, green algae, Euglena, a cyanobacterium (Anacystis) "
            "and Olithodiscus; an example file since SplitsTree2.",
            "SplitsTree examples/programs/splitstree4/algae.nex"),
    Dataset("buttercups", "buttercups-cytochromeC.fasta", "protein, 100 taxa x 364 sites",
            "Cytochrome c sequences of 100 buttercups (Ranunculaceae), as analysed with "
            "Neighbor-Net in Bryant & Huson 2023.",
            "D. Bryant and D.H. Huson, NeighborNet: improved algorithms and implementation. "
            "Frontiers in Bioinformatics 3, 2023"),
    Dataset("dolphins", "dusky-dolphins.nex", "DNA, 36 haplotypes x 60 sites",
            "DNA haplotypes of 36 dusky dolphins; the haplotype-network example.",
            "SplitsTree examples/programs/splitstree4/dusky_dolphins.nex"),
    Dataset("dolphins_binary", "dusky-dolphins-binary.nex", "binary, 36 taxa x 60 sites",
            "The dusky dolphin haplotypes as 0/1 characters, for the binary-data methods.",
            "SplitsTree examples/programs/splitstree4/dolphins_binary.nex; "
            "the file cites Dusky Dolphins MBE 12:1781-1792 (2003)"),
    Dataset("popart", "popart-example.nex", "DNA, 7 taxa x 56 sites, with traits",
            "The PopART example: a few haplotypes with sampling locations as traits.",
            "http://popart.otago.ac.nz/examplenex.shtml, modified from a DnaSP sample file"),
    Dataset("six_trees", "six-trees.nex", "6 unrooted trees on 6 taxa",
            "Six trees on the same six taxa, for consensus and super networks.",
            "SplitsTree examples/programs/splitstree4/sixtrees.nex"),
    Dataset("cichlids", "cichlids-two-trees.nex", "2 rooted trees on 37 taxa",
            "Two gene trees of gastropod-shell-breeding cichlids from Lake Tanganyika, whose "
            "disagreement is explained by introgressive hybridization.",
            "S. Koblmueller et al., Reticulate phylogeny of gastropod-shell-breeding cichlids "
            "from Lake Tanganyika. BMC Evolutionary Biology 7:7, 2007"),
    Dataset("cardona", "cardona-rooted-network.tre", "1 rooted network, 8 leaves",
            "The rooted phylogenetic network of Figure 2 of the extended Newick paper, as "
            "extended Newick. Its internal nodes are labelled, and SplitsTree reads those "
            "labels as taxa too, so the block has 19 taxa.",
            "G. Cardona, F. Rossello and G. Valiente, Extended Newick: it is time for a standard "
            "representation of phylogenetic networks. BMC Bioinformatics 9:532, 2008"),
]
_BY_NAME = {d.name: d for d in _ALL}


def names() -> list[str]:
    """The names of the bundled datasets."""
    return sorted(_BY_NAME)


def info(name: str | None = None):
    """One dataset's description, or, with no name, a table of all of them."""
    if name is None:
        return "\n".join(str(d) for d in sorted(_ALL, key=lambda d: d.name))
    return _get(name)


def path(name: str) -> Path:
    """The file holding a dataset, to read with another tool or pass to :func:`splitstree.read`."""
    return _get(name).path


def load(name: str):
    """Read a dataset, returning a :class:`~splitstree.Characters`, :class:`~splitstree.Trees`
    or whatever else the file holds."""
    return _get(name).load()


def species_names(name: str = "buttercups") -> dict[str, str]:
    """For a dataset whose taxa are accession numbers, the species each one is from.

    Only the buttercups have such a table: their taxa are the protein accessions, and
    ``labels.txt`` of the published analysis names the species. Pass the result as
    ``labels=`` to a drawing to show the names.
    """
    if name != "buttercups":
        raise KeyError(f"no species table for {name!r}; only 'buttercups' has one")
    rows = (_DIR / "buttercups-species.tsv").read_text().splitlines()[1:]
    return dict(line.split("\t", 1) for line in rows if "\t" in line)


def _get(name: str) -> Dataset:
    try:
        return _BY_NAME[name]
    except KeyError:
        raise KeyError(f"no dataset {name!r}; there are: {', '.join(names())}") from None
