"""The data blocks, as Python objects.

Each class wraps a live Java block rather than copying its contents into Python.
Algorithms consume and produce Java blocks, so wrapping means a result can be fed
straight into the next algorithm without a round trip; the Pythonic views convert
lazily and cache.

Three rules hold throughout, and they are the difference between this and a Java
API with Python syntax:

* **No one-based indices.**  ``taxa[0]`` is the first taxon.  Splits and cycles are
  expressed as taxon *labels*, not numbers, so the question does not arise for them.
* **numpy in, numpy out** for anything matrix-shaped, transferred in bulk.
* **The taxa travel with the data**, so ``neighbor_net(distances)`` needs no second
  argument.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Iterator, Sequence

import numpy as np

from . import _convert
from ._jvm import start
from .provenance import CONSTRUCTED, Step


def _java():
    """The Java classes we need, once the JVM is up."""
    start()
    import splitstree6.data as d
    import jloda.phylo as p
    return d, p


# ------------------------------------------------------------------ shared behaviour


class _Block:
    """What every data block has: the step that produced it, and what follows from that."""

    _step: Step = CONSTRUCTED

    def history(self) -> list[Step]:
        """The steps that produced this block, oldest first; see :mod:`splitstree.provenance`."""
        from .provenance import history
        return history(self)

    def methods(self) -> str:
        """A methods paragraph, with references, for the analysis that produced this block."""
        from .provenance import methods
        return methods(self)

    def _derived(self, other):
        """A block made from this one in Python (a subset), which starts a new history."""
        other._step = Step(path=f"derived from {self!r} in Python")
        return other


def _need(module: str, extra: str):
    import importlib
    try:
        return importlib.import_module(module)
    except ImportError:
        raise ImportError(f"this needs {module.split('.')[0]}, an optional dependency of "
                          f'splitstree:\n    pip install "splitstree[{extra}]"') from None


def _several(x):
    """``x``, or a list with ``x`` alone if it is a string: never the letters of a string.

    R has only strings to offer here, since a vector of length one becomes one.
    """
    return [x] if isinstance(x, str) else x


# --------------------------------------------------------------------------- taxa


class Taxa(Sequence):
    """A set of taxa, in order. Indexing is zero-based: ``taxa[0]`` is the first."""

    def __init__(self, labels: Iterable[str] | None = None, *, _block=None):
        if _block is not None:
            self._block = _block
        else:
            labels = [str(x) for x in _several(labels or [])]
            seen = set()
            duplicates = [x for x in labels if x in seen or seen.add(x)]
            if duplicates:
                raise ValueError(f"duplicate taxon labels: {sorted(set(duplicates))}")
            blank = [i for i, x in enumerate(labels) if not x.strip()]
            if blank:
                raise ValueError(f"blank taxon labels at positions {blank}")
            d, _ = _java()
            self._block = d.TaxaBlock()
            if labels:
                self._block.addTaxaByNames(_convert.java_string_list(labels))
        self._labels: tuple[str, ...] | None = None

    @property
    def labels(self) -> tuple[str, ...]:
        if self._labels is None:
            n = int(self._block.getNtax())
            self._labels = tuple(str(self._block.getLabel(t)) for t in range(1, n + 1))
        return self._labels

    def __len__(self) -> int:
        return len(self.labels)

    def __getitem__(self, i):
        return self.labels[i]

    def index(self, label: str, *args) -> int:
        """Zero-based position of a label."""
        try:
            return self.labels.index(label, *args)
        except ValueError:
            raise ValueError(f"no taxon is called {label!r}") from None

    def __repr__(self) -> str:
        shown = ", ".join(repr(x) for x in self.labels[:4])
        more = f", ... +{len(self) - 4}" if len(self) > 4 else ""
        return f"Taxa([{shown}{more}])"


def _as_taxa(taxa, n: int, what: str) -> Taxa:
    """Accept a Taxa, a list of labels, or nothing (then invent t1..tn)."""
    if taxa is None:
        return Taxa([f"t{i + 1}" for i in range(n)])
    if not isinstance(taxa, Taxa):
        taxa = Taxa(taxa)
    if len(taxa) != n:
        raise ValueError(f"{what} has {n} taxa but {len(taxa)} labels were given")
    return taxa


# ---------------------------------------------------------------------- distances


class Distances(_Block):
    """A symmetric distance matrix over a set of taxa.

    ``Distances(matrix, labels)`` from any square array-like; ``matrix`` is the
    read-only numpy view, ``to_pandas()`` the labelled one.
    """

    def __init__(self, matrix=None, taxa=None, *, check: bool = True, _block=None, _taxa=None):
        d, _ = _java()
        if _block is not None:
            self._block, self.taxa = _block, _taxa
        else:
            a = np.asarray(matrix, dtype=np.float64)
            if check:
                _check_distances(a)
            elif a.ndim != 2 or a.shape[0] != a.shape[1]:
                raise ValueError(f"distance matrix must be square, got shape {a.shape}")
            self.taxa = _as_taxa(taxa, a.shape[0], "distance matrix")
            self._block = d.DistancesBlock()
            self._block.setNtax(a.shape[0])
            if a.shape[0]:                                    # JArray.of cannot describe a 0x0 array
                self._block.set(_convert.java_double_matrix(a))  # one call, zero-based both sides
        self._matrix: np.ndarray | None = None

    @property
    def matrix(self) -> np.ndarray:
        """The distances as a read-only ``(n, n)`` float64 array, zero-based."""
        if self._matrix is None:
            self._matrix = _convert.numpy_matrix(self._block.getDistances())
        return self._matrix

    def __len__(self) -> int:
        return int(self._block.getNtax())

    def __array__(self, dtype=None, copy=None):
        return np.asarray(self.matrix, dtype=dtype)

    def __repr__(self) -> str:
        return f"Distances({len(self)} taxa)"

    def distance(self, a: str, b: str) -> float:
        """The distance between two taxa, by label."""
        return float(self.matrix[self.taxa.index(a), self.taxa.index(b)])

    def subset(self, labels) -> "Distances":
        """The distances between the given taxa only, in the order given."""
        idx = [self.taxa.index(x) for x in _several(labels)]
        return self._derived(Distances(self.matrix[np.ix_(idx, idx)], [self.taxa[i] for i in idx]))

    def to_pandas(self):
        """A labelled ``pandas.DataFrame`` (needs pandas)."""
        pd = _need("pandas", "pandas")
        return pd.DataFrame(np.array(self.matrix), index=list(self.taxa.labels),
                            columns=list(self.taxa.labels))

    @classmethod
    def from_pandas(cls, frame, *, check: bool = True) -> "Distances":
        """From a square ``DataFrame`` whose index holds the taxon labels."""
        if list(frame.index) != list(frame.columns):
            raise ValueError("the DataFrame's index and columns must hold the same labels, in the same order")
        return cls(frame.to_numpy(dtype=np.float64), [str(x) for x in frame.index], check=check)

    def _repr_html_(self) -> str:
        n = len(self)
        if n > 30:
            return f"<pre>{self!r}</pre>"
        head = "".join(f"<th>{_html(x)}</th>" for x in self.taxa.labels)
        rows = "".join(
            f"<tr><th>{_html(self.taxa[i])}</th>"
            + "".join(f"<td>{self.matrix[i, j]:.4g}</td>" for j in range(n)) + "</tr>"
            for i in range(n))
        return f"<table><tr><th></th>{head}</tr>{rows}</table>"


def _check_distances(a: np.ndarray) -> None:
    if a.ndim != 2 or a.shape[0] != a.shape[1]:
        raise ValueError(f"distance matrix must be square, got shape {a.shape}")
    if not np.all(np.isfinite(a)):
        bad = np.argwhere(~np.isfinite(a))[0]
        raise ValueError(f"distance matrix has a non-finite value at [{bad[0]}, {bad[1]}]")
    if np.any(a < 0):
        bad = np.argwhere(a < 0)[0]
        raise ValueError(f"distance matrix has a negative value {a[tuple(bad)]} at [{bad[0]}, {bad[1]}]")
    diag = np.abs(np.diag(a))
    if diag.size and diag.max() > 1e-9:
        i = int(np.argmax(diag))
        raise ValueError(f"distance matrix has a non-zero diagonal: [{i}, {i}] = {a[i, i]}")
    asym = np.abs(a - a.T)
    if asym.size and asym.max() > 1e-9:
        i, j = np.unravel_index(np.argmax(asym), asym.shape)
        raise ValueError(
            f"distance matrix is not symmetric: [{i}, {j}] = {a[i, j]} but [{j}, {i}] = {a[j, i]}. "
            f"Pass check=False to accept it as it stands."
        )


# --------------------------------------------------------------------- characters


def _set_datatype(block, sequences: list[str], datatype: str | None) -> None:
    """Set type, symbols and missing character the way FastAReader and PhylipReader do.

    The type alone is not enough: the readers also decide that N is the missing character
    of an otherwise plain DNA alignment. Left undetermined, N and the ambiguity codes
    count as ordinary states, which changes even Hamming distances without any error.

    A given ``datatype`` replaces the inferred one, with the symbols that belong to it. N
    stays the missing character if that type is DNA or RNA; elsewhere it is an amino acid,
    an ambiguity code or a state like any other.
    """
    import jpype
    from java.util import List as JList
    from splitstree6.data.parts import CharactersType
    from splitstree6.io.readers.characters import PhylipReader
    given = None if datatype is None else CharactersType.valueOf(str(datatype))
    # computeStates only collects a set, so one string holding each character once will do
    alphabet = "".join(sorted(set().union(*sequences))).lower()
    missing = jpype.JChar("?" if "?" in alphabet else "\0")          # 0: none was seen
    states = PhylipReader.computeStates(JList.of(alphabet), missing, block.getGapCharacter())
    # lowercasing can repeat a character ("Aa" -> "aa"), but computeStates returns a set
    block.setDataTypeAndSymbolsFromStates(states, missing)
    if given is not None:
        block.setSymbols(given.getSymbols() or states)     # Unknown has no symbols of its own
        block.setDataType(given)
        if given not in (CharactersType.DNA, CharactersType.RNA):
            block.setMissingCharacter("?")


class Characters(_Block):
    """An alignment: one equal-length sequence per taxon.

    ``Characters(["ACGT...", ...], labels, datatype="DNA")``, or from a dict, a
    Biopython alignment or a file (:func:`splitstree.read`).

    Without ``datatype`` SplitsTree infers it from the characters, together with the
    symbols and the missing character, exactly as it does when it reads a FASTA file.
    Like there, data other than nucleotides and amino acids come out as
    ``'Unknown'``, and so does an alignment with only one letter in it. A given
    ``datatype`` replaces the inferred type and brings its own symbols.
    """

    def __init__(self, sequences=None, taxa=None, *, datatype: str | None = None,
                 _block=None, _taxa=None):
        d, _ = _java()
        if _block is not None:
            self._block, self.taxa = _block, _taxa
        else:
            seqs = [str(s) for s in _several(sequences)]
            lengths = {len(s) for s in seqs}
            if len(lengths) > 1:
                by_len = {}
                for i, s in enumerate(seqs):
                    by_len.setdefault(len(s), []).append(i)
                raise ValueError(
                    "alignment is ragged: sequences have lengths "
                    + ", ".join(f"{k} (rows {v[:3]}{'...' if len(v) > 3 else ''})"
                                for k, v in sorted(by_len.items()))
                )
            nchar = lengths.pop() if lengths else 0
            self.taxa = _as_taxa(taxa, len(seqs), "alignment")
            self._block = d.CharactersBlock()
            self._block.setDimension(len(seqs), nchar)
            if seqs and nchar:
                # write into the raw zero-based matrix in one go; _convert lowercases,
                # which is what the per-cell setter would have done
                jm = self._block.getMatrix()
                src = _convert.char_matrix(seqs, nchar)
                for i in range(len(seqs)):
                    jm[i] = src[i]
            if datatype is not None or (seqs and nchar):
                _set_datatype(self._block, seqs, datatype)
        self._sequences: list[str] | None = None

    @property
    def sequences(self) -> list[str]:
        if self._sequences is None:
            self._sequences = _convert.sequences_of(self._block.getMatrix())
        return self._sequences

    @property
    def datatype(self) -> str:
        return str(self._block.getDataType())

    @property
    def nchar(self) -> int:
        return int(self._block.getNchar())

    def __len__(self) -> int:
        return int(self._block.getNtax())

    def __repr__(self) -> str:
        return f"Characters({len(self)} taxa x {self.nchar} sites, {self.datatype})"

    def to_dict(self) -> dict[str, str]:
        """Label -> sequence, in taxon order."""
        return dict(zip(self.taxa.labels, self.sequences))

    @classmethod
    def from_dict(cls, sequences: dict, *, datatype: str | None = None) -> "Characters":
        """From a mapping of label -> sequence."""
        return cls(list(sequences.values()), list(sequences.keys()), datatype=datatype)

    @classmethod
    def from_biopython(cls, alignment, *, datatype: str | None = None) -> "Characters":
        """From a Biopython ``MultipleSeqAlignment`` (or any iterable of records with
        ``.id`` and ``.seq``)."""
        records = list(alignment)
        return cls([str(r.seq) for r in records], [str(r.id) for r in records], datatype=datatype)

    def to_biopython(self):
        """A Biopython ``MultipleSeqAlignment`` (needs biopython)."""
        align = _need("Bio.Align", "bio")
        seq = _need("Bio.Seq", "bio")
        record = _need("Bio.SeqRecord", "bio")
        return align.MultipleSeqAlignment(
            [record.SeqRecord(seq.Seq(s), id=t, description="")
             for t, s in zip(self.taxa.labels, self.sequences)])

    def subset(self, labels) -> "Characters":
        """The rows of the given taxa only, in the order given.

        Everything else is kept, as when taxa are deselected in SplitsTree: the type, the
        symbols, the missing and gap characters, and the sites' weights and labels.
        """
        from jloda.util.progress import ProgressSilent
        from splitstree6.algorithms.characters.characters2characters import CharactersTaxaFilter
        taxa = Taxa([self.taxa[self.taxa.index(x)] for x in _several(labels)])
        block = self._block.newInstance()
        CharactersTaxaFilter().filter(ProgressSilent(), self.taxa._block, taxa._block,
                                      self._block, block)
        return self._derived(Characters(_block=block, _taxa=taxa))


# -------------------------------------------------------------------------- splits


@dataclass(frozen=True)
class Split:
    """One split: a bipartition of the taxa, by label."""
    a: frozenset
    b: frozenset
    weight: float
    confidence: float = -1.0

    def __len__(self) -> int:
        return len(self.a)

    def is_trivial(self) -> bool:
        return len(self.a) == 1 or len(self.b) == 1

    def __repr__(self) -> str:
        small = self.a if len(self.a) <= len(self.b) else self.b
        return "Split({" + ", ".join(sorted(small)) + "}" + f", weight={self.weight:g})"


class Splits(_Block, Sequence):
    """A set of splits, with the circular ordering and fit that produced them.

    Each split is a :class:`Split` - a bipartition of the taxon *labels*, with a weight
    and a confidence. ``plot()`` draws the split network as SplitsTree does.
    """

    def __init__(self, *, _block=None, _taxa=None):
        self._block, self.taxa = _block, _taxa
        self._splits: tuple[Split, ...] | None = None

    def _materialise(self) -> tuple[Split, ...]:
        if self._splits is None:
            labels = self.taxa.labels
            out = []
            for s in self._block.getSplits():
                a = _convert.labels_of(s.getA(), labels)
                out.append(Split(a=a, b=frozenset(labels) - a,
                                 weight=float(s.getWeight()),
                                 confidence=float(s.getConfidence())))
            self._splits = tuple(out)
        return self._splits

    def __len__(self) -> int:
        return int(self._block.getNsplits())

    def __getitem__(self, i):
        return self._materialise()[i]

    def __iter__(self) -> Iterator[Split]:
        return iter(self._materialise())

    @property
    def cycle(self) -> tuple[str, ...]:
        """The circular ordering, as labels. (Java stores it one-based with an unused slot 0.)"""
        c = self._block.getCycle()
        if c is None:
            return ()
        return tuple(self.taxa[t - 1] for t in list(c)[1:])

    @property
    def fit(self) -> float:
        return float(self._block.getFit())

    @property
    def compatibility(self) -> str:
        return str(self._block.getCompatibility())

    def weights(self) -> np.ndarray:
        return np.array([s.weight for s in self], dtype=np.float64)

    def __repr__(self) -> str:
        return f"Splits({len(self)} splits, {len(self.taxa)} taxa, fit={self.fit:g}, {self.compatibility})"

    def nontrivial(self) -> list[Split]:
        """The splits that separate at least two taxa from at least two others."""
        return [x for x in self if not x.is_trivial()]

    def to_matrix(self) -> np.ndarray:
        """``(n_splits, n_taxa)`` 0/1 array: row i has a 1 for each taxon on side ``a``."""
        labels = self.taxa.labels
        out = np.zeros((len(self), len(labels)), dtype=np.int8)
        for i, x in enumerate(self):
            for t in x.a:
                out[i, labels.index(t)] = 1
        return out

    def to_pandas(self):
        """One row per split: the smaller side, its size, weight and confidence (needs pandas)."""
        pd = _need("pandas", "pandas")
        rows = []
        for x in self:
            small = x.a if len(x.a) <= len(x.b) else x.b
            rows.append({"side": tuple(sorted(small)), "size": len(small),
                         "weight": x.weight, "confidence": x.confidence})
        return pd.DataFrame(rows)

    def layout(self, method: str = "outline", *, use_weights: bool = True):
        """Node coordinates for drawing; see :func:`splitstree.layout.splits_layout`."""
        from .layout import splits_layout
        return splits_layout(self, method=method, use_weights=use_weights)

    def plot(self, **kw):
        """Draw the split network with matplotlib; see :func:`splitstree.plot.plot_splits`."""
        from .plot import plot_splits
        return plot_splits(self, **kw)

    def to_networkx(self, method: str = "outline", *, use_weights: bool = True):
        """The split network as an undirected ``networkx.Graph`` (needs networkx).

        Nodes carry ``pos`` and ``taxa``; edges carry ``split``, the zero-based index of
        the split they represent, and ``weight``, that split's weight.
        """
        return _layout_to_networkx(self.layout(method, use_weights=use_weights),
                                   directed=False, splits=self)


# --------------------------------------------------------------------------- trees


class Trees(_Block, Sequence):
    """A list of phylogenetic trees or rooted networks, as Newick.

    ``Trees(["((a,b),c);", ...])`` from strings; ``trees[i]`` is the Newick of tree ``i``
    (zero-based), and ``plot(i)`` draws it.
    """

    def __init__(self, newick=None, taxa=None, *, rooted: bool | None = None,
                 _block=None, _taxa=None):
        d, p = _java()
        if _block is not None:
            self._block, self.taxa = _block, _taxa
        else:
            strings = [str(s).strip() for s in _several(newick or [])]
            self._block = d.TreesBlock()
            trees = []
            for i, s in enumerate(strings):
                if not s.endswith(";"):
                    s += ";"
                t = p.PhyloTree()
                try:
                    t.parseBracketNotation(s, True)
                except Exception as ex:                       # noqa: BLE001 - Java exception
                    raise ValueError(f"could not parse tree {i}: {ex}") from None
                # the parser stops at the first semicolon that is not quoted or in a comment
                after = re.sub(r"'[^']*'|\[[^]]*\]", "", s).partition(";")[2]
                if after.strip("; \t\r\n"):
                    raise ValueError(f"the string for tree {i} holds more than one tree: give "
                                     f"a list with one string per tree, or read the file with "
                                     f"splitstree.read()")
                trees.append(t)
            labels: list[str] = []
            for t in trees:
                for v in t.nodes():
                    lab = t.getLabel(v)
                    if lab is not None and str(lab) not in labels:
                        labels.append(str(lab))
            self.taxa = _as_taxa(taxa, len(labels), "trees") if taxa is not None else Taxa(labels)

            # Register each labelled node as its taxon. Parsing Newick fills in labels but
            # NOT the node -> taxon-id mapping, and an algorithm that asks a tree which taxa
            # it holds then sees none: PhyloFusion reports "Leaf with no taxon" and returns a
            # network with hybridization number 0. NewickReader does this too (line ~180);
            # doing it here is what makes a Trees built from strings equivalent to one read
            # from a file.
            index = {label: i + 1 for i, label in enumerate(self.taxa.labels)}
            label_sets = []
            for k, t in enumerate(trees):
                found = set()
                for v in t.nodes():
                    lab = t.getLabel(v)
                    if lab is not None and str(lab) in index:
                        t.addTaxon(v, index[str(lab)])
                        found.add(str(lab))
                label_sets.append(found)
                if t.getName() is None or not str(t.getName()).strip():
                    t.setName(f"tree-{k + 1}")
                self._block.getTrees().add(t)
            # the three flags NewickReader sets, set the same way, so that the algorithms
            # that check them (LSATree wants a reticulated block, ClusterNetwork a
            # non-partial one) treat this block as they would the same file
            self._block.setRooted(True if rooted is None else bool(rooted))
            self._block.setReticulated(any(bool(t.hasReticulateEdges()) for t in trees))
            self._block.setPartial(len({frozenset(x) for x in label_sets}) > 1)
        self._newick: tuple[str, ...] | None = None

    @property
    def newick(self) -> tuple[str, ...]:
        if self._newick is None:
            self._newick = tuple(
                str(self._block.getTree(i).toBracketString(True)) + ";"
                for i in range(1, len(self) + 1))
        return self._newick

    def __len__(self) -> int:
        return int(self._block.getNTrees())

    def __getitem__(self, i):
        return self.newick[i]

    @property
    def rooted(self) -> bool:
        return bool(self._block.isRooted())

    @property
    def partial(self) -> bool:
        return bool(self._block.isPartial())

    @property
    def reticulated(self) -> bool:
        return bool(self._block.isReticulated())

    def __repr__(self) -> str:
        kind = "networks" if self.reticulated else "trees"
        return f"Trees({len(self)} {kind}, {len(self.taxa)} taxa, rooted={self.rooted})"

    def layout(self, which: int = 0, *, layout: str = "rectangular", scaling: str = "to_scale"):
        """Node coordinates for drawing tree ``which``; see :func:`splitstree.layout.tree_layout`."""
        from .layout import tree_layout
        return tree_layout(self, which, layout=layout, scaling=scaling)

    def plot(self, which: int = 0, **kw):
        """Draw tree ``which`` with matplotlib; see :func:`splitstree.plot.plot_tree`."""
        from .plot import plot_tree
        return plot_tree(self, which, **kw)

    def to_networkx(self, which: int = 0):
        """Tree ``which`` as a ``networkx.DiGraph``, edges directed away from the root
        (needs networkx). Nodes carry ``taxa`` and ``label``; edges carry ``weight``
        and ``reticulate``."""
        start()
        nx = _need("networkx", "networkx")
        tree = self._block.getTree(which + 1)
        g = nx.DiGraph()
        ids = {}
        for i, v in enumerate(tree.nodes()):
            ids[v.getId()] = i
            taxa = tuple(self.taxa.labels[int(t) - 1] for t in tree.getTaxa(v))
            label = tree.getLabel(v)
            g.add_node(i, taxa=taxa, label=None if label is None else str(label))
        for e in tree.edges():
            g.add_edge(ids[e.getSource().getId()], ids[e.getTarget().getId()],
                       weight=float(tree.getWeight(e)),
                       reticulate=bool(tree.isReticulateEdge(e)))
        g.graph["root"] = ids[tree.getRoot().getId()] if tree.getRoot() is not None else None
        return g


# ------------------------------------------------------------------------- network


class Network(_Block):
    """A phylogenetic network as a graph: nodes, edges and their labels.

    Produced by the haplotype- and distance-network methods (median joining, minimum
    spanning network, PCoA, ...). ``plot()`` draws it; ``to_networkx()`` hands it on.
    """

    def __init__(self, *, _block=None, _taxa=None):
        self._block, self.taxa = _block, _taxa

    @property
    def n_nodes(self) -> int:
        return int(self._block.getNumberOfNodes())

    @property
    def n_edges(self) -> int:
        return int(self._block.getNumberOfEdges())

    def labels(self) -> list[str | None]:
        g = self._block.getGraph()
        return [None if g.getLabel(v) is None else str(g.getLabel(v)) for v in g.nodes()]

    def __len__(self) -> int:
        return self.n_nodes

    def __repr__(self) -> str:
        return f"Network({self.n_nodes} nodes, {self.n_edges} edges)"

    @property
    def network_type(self) -> str:
        """What kind of network SplitsTree considers this, e.g. ``'HaplotypeNetwork'``."""
        return str(self._block.getNetworkType())

    def layout(self):
        """Node coordinates for drawing; see :func:`splitstree.layout.network_layout`."""
        from .layout import network_layout
        return network_layout(self)

    def plot(self, **kw):
        """Draw the network with matplotlib; see :func:`splitstree.plot.plot_network`."""
        from .plot import plot_network
        return plot_network(self, **kw)

    def to_networkx(self):
        """The network as an undirected ``networkx.Graph`` (needs networkx).

        Nodes carry ``taxa`` and ``label``, and ``states`` - the sequence - where
        SplitsTree recorded one. Edges carry ``weight``, and ``sites`` - the one-based
        alignment positions that differ across the edge, as SplitsTree labels them - in a
        haplotype network or a minimum spanning network computed from an alignment.
        """
        start()
        nx = _need("networkx", "networkx")
        from splitstree6.data import NetworkBlock
        graph = self._block.getGraph()
        g = nx.Graph()
        ids = {}
        labels = self.taxa.labels
        for i, v in enumerate(graph.nodes()):
            ids[v.getId()] = i
            taxa = tuple(labels[int(t) - 1] for t in graph.getTaxa(v))
            label = graph.getLabel(v)
            attrs = {"taxa": taxa, "label": None if label is None else str(label)}
            states = self._block.getNodeData(v).get(NetworkBlock.NODE_STATES_KEY)
            if states is not None:
                attrs["states"] = str(states)
            g.add_node(i, **attrs)
        for e in graph.edges():
            attrs = {"weight": float(graph.getWeight(e))}
            sites = self._block.getEdgeData(e).get(NetworkBlock.EDGE_SITES_KEY)
            if sites is not None:
                attrs["sites"] = str(sites)
            g.add_edge(ids[e.getSource().getId()], ids[e.getTarget().getId()], **attrs)
        return g


# -------------------------------------------------------------------------- report


class Report(str):
    """The text a report algorithm produces (delta score, phi test, Shapley values, ...).

    A plain ``str`` in every respect; it also remembers how it was produced, so that
    :func:`splitstree.methods` can describe it.
    """

    _step: Step = CONSTRUCTED

    def history(self) -> list[Step]:
        from .provenance import history
        return history(self)


# ------------------------------------------------------------------------- helpers


def _html(text) -> str:
    import html
    return html.escape(str(text))


def _layout_to_networkx(layout, *, directed: bool, splits=None):
    nx = _need("networkx", "networkx")
    g = nx.DiGraph() if directed else nx.Graph()
    for i in range(layout.n_nodes):
        g.add_node(i, pos=tuple(layout.points[i]), taxa=layout.taxa[i])
    weights = splits.weights() if splits is not None else None
    for k, (u, v) in enumerate(layout.edges):
        attrs = {}
        if layout.edge_split is not None:
            attrs["split"] = int(layout.edge_split[k])
            if weights is not None and 0 <= layout.edge_split[k] < len(weights):
                attrs["weight"] = float(weights[layout.edge_split[k]])
        g.add_edge(int(u), int(v), **attrs)
    return g
