"""Coordinates for drawing splits, trees and networks, computed by SplitsTree.

SplitsTree's views are JavaFX, but the geometry under them is not: each view calls a
pure routine that fills a map from nodes to points, and only then builds shapes. Those
routines are called here, headless, so a drawing made from Python has exactly the
geometry SplitsTree would give it - the same outline, the same equal-angle embedding,
the same rectangular or radial tree. Nothing about the layout is recomputed in Python.

What the view layer adds on top, and this module therefore does not have:

* **Label placement.** SplitsTree measures its labels with the toolkit; a matplotlib
  drawing places its own (see :mod:`splitstree.plot`).
* **Curved edges.** Circular and rounded tree edges are control points computed by
  view code. Here an edge is a straight segment, or, for a rectangular tree, an elbow.
* **Pixels.** Coordinates are in model units - an edge of weight 1 has length 1 - which
  is what a plotting library wants anyway.

The result is a :class:`Layout`: numpy arrays of node points and edge endpoints, plus
the taxon labels and, for split networks, which split each edge represents.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np

from ._jvm import start

SplitsMethod = Literal["outline", "splits"]
TreeLayoutName = Literal["rectangular", "circular", "radial", "triangular"]
TreeScaling = Literal["to_scale", "early_branching", "late_branching"]


@dataclass
class Layout:
    """Node coordinates and edges, ready to draw.

    All indices are zero-based positions in :attr:`points`.
    """

    kind: str
    """``"splits"``, ``"outline"``, ``"tree"`` or ``"network"``."""
    points: np.ndarray
    """``(n_nodes, 2)`` float array of node coordinates."""
    edges: np.ndarray
    """``(n_edges, 2)`` int array: source and target node of each edge."""
    taxa: list[tuple[str, ...]]
    """For each node, the taxon labels it carries (usually none or one)."""
    edge_split: np.ndarray | None = None
    """For a split network, the zero-based index into the :class:`~splitstree.Splits`
    of the split each edge represents."""
    edge_reticulate: np.ndarray | None = None
    """For a tree or rooted network, whether each edge is a reticulate edge."""
    edge_support: np.ndarray | None = None
    """For a tree, the support (confidence) on each edge, NaN where there is none."""
    node_labels: list[str | None] = field(default_factory=list)
    """For a tree, the label of each node as Newick has it - for an internal node this
    is often a support value."""
    loops: list[np.ndarray] = field(default_factory=list)
    """For an outline, each loop as an array of node indices, in order."""
    root: int | None = None
    """The root node of a tree or rooted network."""
    rectangular: bool = False
    """Draw edges as elbows: across from the parent, then along to the child."""

    @property
    def n_nodes(self) -> int:
        return len(self.points)

    @property
    def n_edges(self) -> int:
        return len(self.edges)

    def leaf_points(self) -> dict[str, np.ndarray]:
        """The position of each taxon, by label."""
        out = {}
        for i, labels in enumerate(self.taxa):
            for label in labels:
                out[label] = self.points[i]
        return out

    def __repr__(self) -> str:
        extra = f", {len(self.loops)} loops" if self.loops else ""
        return f"Layout({self.kind}: {self.n_nodes} nodes, {self.n_edges} edges{extra})"


# ------------------------------------------------------------------------ helpers


def _index(graph):
    """Node -> zero-based position, in the graph's own iteration order."""
    nodes = list(graph.nodes())
    return nodes, {v.getId(): i for i, v in enumerate(nodes)}


def _points(nodes, point_of) -> np.ndarray:
    out = np.zeros((len(nodes), 2), dtype=np.float64)
    for i, v in enumerate(nodes):
        p = point_of(v)
        if p is not None:
            out[i] = (float(p.getX()), float(p.getY()))
    return out


def _taxa_of(graph, nodes, labels) -> list[tuple[str, ...]]:
    out = []
    for v in nodes:
        ids = [int(t) for t in graph.getTaxa(v)]
        out.append(tuple(labels[t - 1] for t in ids if 1 <= t <= len(labels)))
    return out


# ------------------------------------------------------------------------- splits


def splits_layout(splits, *, method: SplitsMethod = "outline", use_weights: bool = True) -> Layout:
    """Lay out a split network the way SplitsTree's splits view does.

    :param splits: a :class:`~splitstree.Splits`
    :param method: ``"outline"`` (SplitsTree's default for circular splits: one
        polygon per loop, Bryant & Huson 2023) or ``"splits"`` (the equal-angle
        split network, Dress & Huson 2004, with parallel edges for every split)
    :param use_weights: edge lengths proportional to split weights; ``False`` draws
        every split with unit length
    """
    start()
    from java.util import ArrayList, BitSet
    from jloda.phylo import PhyloSplitsGraph
    from jloda.util.progress import ProgressSilent
    from splitstree6.data import SplitsBlock
    from splitstree6.layout.splits.algorithms import EqualAngle, PhylogeneticOutline
    from splitstree6.algorithms.utils import SplitsBlockUtilities

    taxa = splits.taxa
    if len(splits) == 0:
        raise ValueError("there are no splits to lay out")

    # work on a copy: a layout may compute and store a cycle, and the user's block
    # should come out of a drawing exactly as it went in
    block = SplitsBlock(splits._block)
    if block.getCycle() is None or len(block.getCycle()) == 0:
        block.setCycle(SplitsBlockUtilities.computeCycle(len(taxa), block.getSplits()))

    graph = PhyloSplitsGraph()
    point_map = graph.newNodeArray()
    loops = ArrayList()
    used = BitSet()
    if method == "outline":
        PhylogeneticOutline.apply(ProgressSilent(), bool(use_weights), taxa._block, block, graph,
                                  point_map, used, loops, 0, 0.0)
    elif method == "splits":
        from splitstree6.layout.splits.algorithms import ConvexHull
        if not EqualAngle.apply(ProgressSilent(), bool(use_weights), taxa._block, block, graph,
                                BitSet(), used):
            ConvexHull.apply(ProgressSilent(), taxa._block, block, graph, used)
        EqualAngle.assignAnglesToEdges(len(taxa), block, block.getCycle(), graph, BitSet(), 360.0)
        EqualAngle.assignCoordinatesToNodes(bool(use_weights), graph, point_map,
                                            block.getCycle()[1], 0)
    else:
        raise ValueError(f"method must be 'outline' or 'splits', not {method!r}")

    nodes, index = _index(graph)
    edges, edge_split = [], []
    for e in graph.edges():
        edges.append((index[e.getSource().getId()], index[e.getTarget().getId()]))
        edge_split.append(int(graph.getSplit(e)) - 1)
    return Layout(
        kind="outline" if method == "outline" else "splits",
        points=_points(nodes, point_map.get),
        edges=np.array(edges, dtype=np.int64).reshape(-1, 2),
        taxa=_taxa_of(graph, nodes, taxa.labels),
        edge_split=np.array(edge_split, dtype=np.int64),
        loops=[np.array([index[v.getId()] for v in loop], dtype=np.int64) for loop in loops],
    )


# -------------------------------------------------------------------------- trees

_LAYOUTS = {"rectangular": "Rectangular", "circular": "Circular", "radial": "Radial",
            "triangular": "Triangular"}
_SCALINGS = {"to_scale": "ToScale", "early_branching": "EarlyBranching",
             "late_branching": "LateBranching"}


def tree_layout(trees, which: int = 0, *, layout: TreeLayoutName = "rectangular",
                scaling: TreeScaling = "to_scale", seed: int = 666) -> Layout:
    """Lay out one tree or rooted network the way SplitsTree's tree view does.

    :param trees: a :class:`~splitstree.Trees`
    :param which: which tree, zero-based
    :param layout: ``"rectangular"``, ``"circular"``, ``"radial"`` or ``"triangular"``
    :param scaling: ``"to_scale"`` (a phylogram: edge lengths are branch lengths) or a
        cladogram, ``"early_branching"`` or ``"late_branching"``
    :param seed: for the placement of reticulate edges in a network; SplitsTree's
        tree view uses 666, so the default gives the same drawing
    """
    start()
    from java.util import HashMap, Random
    from jloda.phylo import LSAUtils, PhyloTree
    from jloda.phylogeny.layout import Averaging
    from jloda.phylogeny.layout import LayoutRootedPhylogeny as JLayout
    from splitstree6.layout.tree import LayoutRootedPhylogeny

    if not 0 <= which < len(trees):
        raise IndexError(f"tree {which} of {len(trees)}")
    try:
        jlayout = getattr(JLayout.Layout, _LAYOUTS[layout])
        jscaling = getattr(JLayout.Scaling, _SCALINGS[scaling])
    except KeyError as ex:
        raise ValueError(f"unknown layout or scaling {ex.args[0]!r}; layouts: "
                         f"{sorted(_LAYOUTS)}, scalings: {sorted(_SCALINGS)}") from None

    tree = PhyloTree(trees._block.getTree(which + 1))       # a copy: layout sets the LSA map
    if tree.getRoot() is None:
        raise ValueError(f"tree {which} has no root")
    reticulated = bool(tree.hasReticulateEdges())
    if reticulated:
        LSAUtils.setLSAChildrenAndTransfersMap(tree)
    else:
        LSAUtils.setLSAChildrenMap(tree)

    angles, point_map = HashMap(), HashMap()
    LayoutRootedPhylogeny.apply(tree, jlayout, jscaling, Averaging.LeafAverage, reticulated,
                                Random(seed), angles, point_map)

    nodes, index = _index(tree)
    edges, reticulate, support = [], [], []
    for e in tree.edges():
        edges.append((index[e.getSource().getId()], index[e.getTarget().getId()]))
        reticulate.append(bool(tree.isReticulateEdge(e)))
        support.append(float(tree.getConfidence(e)) if tree.hasEdgeConfidences() else np.nan)
    labels = [None if tree.getLabel(v) is None else str(tree.getLabel(v)) for v in nodes]
    return Layout(
        kind="tree",
        points=_points(nodes, point_map.get),
        edges=np.array(edges, dtype=np.int64).reshape(-1, 2),
        taxa=_taxa_of(tree, nodes, trees.taxa.labels),
        edge_reticulate=np.array(reticulate, dtype=bool),
        edge_support=np.array(support, dtype=np.float64),
        node_labels=labels,
        root=index[tree.getRoot().getId()],
        rectangular=(layout == "rectangular"),
    )


# ------------------------------------------------------------------------ network


def network_layout(network) -> Layout:
    """A force-directed layout of a :class:`~splitstree.Network`, as SplitsTree's network
    view computes it (the ``GraphLayouts`` service of jloda; FMMM when installed)."""
    start()
    from jloda.graph.layout import GraphLayouts

    graph = network._block.getGraph()
    nodes, index = _index(graph)
    points = np.zeros((len(nodes), 2), dtype=np.float64)
    if len(nodes) > 1:
        def put(v, p):
            points[index[v.getId()]] = (float(p.getX()), float(p.getY()))
        GraphLayouts.getService().apply(graph, None, put)
    edges = [(index[e.getSource().getId()], index[e.getTarget().getId()]) for e in graph.edges()]
    labels = network.taxa.labels
    taxa = []
    for v in nodes:
        ids = [int(t) for t in graph.getTaxa(v)] if hasattr(graph, "getTaxa") else []
        taxa.append(tuple(labels[t - 1] for t in ids if 1 <= t <= len(labels)))
    return Layout(kind="network", points=points,
                  edges=np.array(edges, dtype=np.int64).reshape(-1, 2), taxa=taxa)
