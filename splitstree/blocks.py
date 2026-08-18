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

from dataclasses import dataclass
from typing import Iterable, Iterator, Sequence

import numpy as np

from . import _convert
from ._jvm import start


def _java():
    """The Java classes we need, once the JVM is up."""
    start()
    import splitstree6.data as d
    import jloda.phylo as p
    return d, p


# --------------------------------------------------------------------------- taxa


class Taxa(Sequence):
    """A set of taxa, in order. Indexing is zero-based: ``taxa[0]`` is the first."""

    def __init__(self, labels: Iterable[str] | None = None, *, _block=None):
        if _block is not None:
            self._block = _block
        else:
            labels = [str(x) for x in (labels or [])]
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
        return self.labels.index(label, *args)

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


class Distances:
    """A symmetric distance matrix over a set of taxa."""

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


class Characters:
    """An alignment: one equal-length sequence per taxon."""

    def __init__(self, sequences=None, taxa=None, *, datatype: str | None = None,
                 _block=None, _taxa=None):
        d, _ = _java()
        if _block is not None:
            self._block, self.taxa = _block, _taxa
        else:
            seqs = [str(s) for s in sequences]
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
            if datatype is not None:
                from splitstree6.data.parts import CharactersType
                self._block.setDataType(CharactersType.valueOf(str(datatype)))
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


class Splits(Sequence):
    """A set of splits, with the circular ordering and fit that produced them."""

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


# --------------------------------------------------------------------------- trees


class Trees(Sequence):
    """A list of phylogenetic trees or rooted networks, as Newick."""

    def __init__(self, newick=None, taxa=None, *, rooted: bool | None = None,
                 _block=None, _taxa=None):
        d, p = _java()
        if _block is not None:
            self._block, self.taxa = _block, _taxa
        else:
            strings = [str(s).strip() for s in (newick or [])]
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
            for t in trees:
                for v in t.nodes():
                    lab = t.getLabel(v)
                    if lab is not None and str(lab) in index:
                        t.addTaxon(v, index[str(lab)])
                self._block.getTrees().add(t)
            if rooted is not None:
                self._block.setRooted(bool(rooted))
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


# ------------------------------------------------------------------------- network


class Network:
    """A phylogenetic network as a graph: nodes, edges and their labels."""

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
