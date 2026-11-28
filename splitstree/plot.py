"""Drawing splits, trees and networks with matplotlib.

The geometry comes from SplitsTree (:mod:`splitstree.layout`); this module only draws
it. matplotlib is an optional dependency - ``pip install "splitstree[plot]"`` - and is
imported when a drawing is first asked for, not when the package is.

    >>> splits = st.neighbor_net(st.hamming_distance(chars))
    >>> ax = splits.plot()                       # the outline, as SplitsTree draws it
    >>> ax.figure.savefig("network.pdf")

Every function takes ``ax=`` to draw into an existing axes, and returns the axes, so a
drawing can be combined with anything else matplotlib can do.
"""

from __future__ import annotations

import math

import numpy as np

from .layout import Layout, network_layout, splits_layout, tree_layout

EDGE_COLOR = "#222222"
LOOP_COLOR = "#dfe7f1"        # SplitsTree's outline fill, a pale blue-grey
RETICULATE_COLOR = "#c2410c"
LABEL_COLOR = "#111111"


def _pyplot():
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        raise ImportError(
            "drawing needs matplotlib, which is an optional dependency of splitstree:\n"
            '    pip install "splitstree[plot]"      # or: pip install matplotlib'
        ) from None
    return plt


def _axes(ax, size):
    plt = _pyplot()
    if ax is None:
        _, ax = plt.subplots(figsize=size)
    return ax


def _segments(layout: Layout, mask=None) -> list:
    """Straight segments for the edges, or elbows for a rectangular tree."""
    p = layout.points
    segments = []
    for k, (u, v) in enumerate(layout.edges):
        if mask is not None and not mask[k]:
            continue
        if layout.rectangular and not (layout.edge_reticulate is not None
                                       and layout.edge_reticulate[k]):
            segments.append([p[u], (p[u][0], p[v][1]), p[v]])
        else:
            segments.append([p[u], p[v]])
    return segments


def _finish(ax, layout: Layout, equal: bool, invert_y: bool, title):
    ax.set_axis_off()
    if equal:
        ax.set_aspect("equal", adjustable="datalim")
    ax.autoscale_view()
    if invert_y:
        ax.invert_yaxis()
    if title:
        ax.set_title(title)
    return ax


def _namer(labels):
    """``labels=`` may be True, a mapping from taxon label to what to show, or a function."""
    if callable(labels) and not isinstance(labels, bool):
        return labels
    if hasattr(labels, "get"):
        return lambda t: labels.get(t, t)
    return lambda t: t


def _text(names, namer) -> str:
    return ", ".join(str(namer(t)) for t in names)


def _radial_labels(ax, layout: Layout, centre, fontsize, color, offset, namer=None):
    """Each taxon label just outside its node, pointing away from ``centre``."""
    namer = namer or (lambda t: t)
    for i, labels in enumerate(layout.taxa):
        if not labels:
            continue
        x, y = layout.points[i]
        angle = math.atan2(y - centre[1], x - centre[0])
        dx, dy = math.cos(angle), math.sin(angle)
        ha = "left" if dx > 0.3 else "right" if dx < -0.3 else "center"
        va = "bottom" if dy > 0.3 else "top" if dy < -0.3 else "center"
        ax.text(x + offset * dx, y + offset * dy, _text(labels, namer), fontsize=fontsize,
                color=color, ha=ha, va=va)


def _scale(layout: Layout) -> float:
    span = np.ptp(layout.points, axis=0) if layout.n_nodes else np.zeros(2)
    return float(max(span.max(), 1e-12))


# ------------------------------------------------------------------------- splits


def plot_splits(splits, *, ax=None, method="outline", use_weights: bool = True,
                labels=True, fontsize: float = 8, edge_color: str = EDGE_COLOR,
                loop_color: str | None = LOOP_COLOR, linewidth: float = 0.8,
                highlight=None, highlight_color: str = "#d6336c", title=None,
                figsize=(7, 7)):
    """Draw a split network.

    :param method: ``"outline"`` or ``"splits"``; see :func:`splitstree.layout.splits_layout`
    :param labels: ``True`` to show the taxon labels, ``False`` for none, or a mapping
        (or function) from taxon label to the text to show
    :param highlight: splits to draw in ``highlight_color`` - indices into ``splits``,
        or :class:`~splitstree.Split` objects
    :param loop_color: fill of the outline's loops; ``None`` for none
    """
    _pyplot()                       # the friendly error, before any other import
    from matplotlib.collections import LineCollection
    from matplotlib.patches import Polygon

    layout = splits_layout(splits, method=method, use_weights=use_weights)
    ax = _axes(ax, figsize)

    if loop_color and layout.loops:
        for loop in layout.loops:
            ax.add_patch(Polygon(layout.points[loop], closed=True, facecolor=loop_color,
                                 edgecolor="none", zorder=0))

    chosen = np.zeros(layout.n_edges, dtype=bool)
    if highlight is not None:
        wanted = set()
        everything = list(splits)
        for h in highlight:
            wanted.add(h if isinstance(h, (int, np.integer)) else everything.index(h))
        chosen = np.isin(layout.edge_split, list(wanted))

    ax.add_collection(LineCollection(_segments(layout, ~chosen), colors=edge_color,
                                     linewidths=linewidth, zorder=1))
    if chosen.any():
        ax.add_collection(LineCollection(_segments(layout, chosen), colors=highlight_color,
                                         linewidths=linewidth * 2.2, zorder=2))
    if labels is not False and labels is not None:
        centre = layout.points.mean(axis=0)
        _radial_labels(ax, layout, centre, fontsize, LABEL_COLOR, 0.012 * _scale(layout),
                       _namer(labels))
    return _finish(ax, layout, equal=True, invert_y=False, title=title)


# -------------------------------------------------------------------------- trees


def plot_tree(trees, which: int = 0, *, ax=None, layout="rectangular", scaling="to_scale",
              labels=True, support: bool = False, fontsize: float = 8,
              edge_color: str = EDGE_COLOR, reticulate_color: str = RETICULATE_COLOR,
              linewidth: float = 0.9, title=None, figsize=None):
    """Draw one tree or rooted network.

    :param which: which tree, zero-based
    :param layout: ``"rectangular"``, ``"circular"``, ``"radial"`` or ``"triangular"``
    :param scaling: ``"to_scale"``, ``"early_branching"`` or ``"late_branching"``
    :param labels: ``True``, ``False``, or a mapping (or function) from taxon label to
        the text to show
    :param support: label internal nodes with their support values, as Newick has them
    """
    _pyplot()                       # the friendly error, before any other import
    from matplotlib.collections import LineCollection

    lay = tree_layout(trees, which, layout=layout, scaling=scaling)
    n_leaves = sum(1 for t in lay.taxa if t)
    if figsize is None:
        figsize = (7, max(3.0, 0.18 * n_leaves)) if layout == "rectangular" else (7, 7)
    ax = _axes(ax, figsize)

    reticulate = lay.edge_reticulate if lay.edge_reticulate is not None else np.zeros(lay.n_edges, bool)
    ax.add_collection(LineCollection(_segments(lay, ~reticulate), colors=edge_color,
                                     linewidths=linewidth))
    if reticulate.any():
        ax.add_collection(LineCollection(_segments(lay, reticulate), colors=reticulate_color,
                                         linewidths=linewidth))

    # the label offset is measured along the axis it is applied in: in a rectangular tree
    # y counts leaves while x is branch length, and the two can differ a hundredfold
    if layout in ("rectangular", "triangular") and lay.n_nodes:
        gap = 0.012 * float(max(np.ptp(lay.points[:, 0]), 1e-12))
    else:
        gap = 0.01 * _scale(lay)
    show = labels is not False and labels is not None
    namer = _namer(labels)
    if show and layout in ("rectangular", "triangular"):
        for i, names in enumerate(lay.taxa):
            if names:
                x, y = lay.points[i]
                ax.text(x + gap, y, _text(names, namer), fontsize=fontsize, color=LABEL_COLOR,
                        ha="left", va="center")
    elif show:
        _radial_labels(ax, lay, lay.points[lay.root], fontsize, LABEL_COLOR, gap, namer)

    if support:
        # beside the node, just above the edge leading to it, as SplitsTree places them
        for i, label in enumerate(lay.node_labels):
            if label and not lay.taxa[i] and i != lay.root:
                x, y = lay.points[i]
                ax.text(x - gap * 0.3, y, label, fontsize=fontsize * 0.8, color="#555555",
                        ha="right", va="bottom")
    if title is None and len(trees) > 1:
        title = f"tree {which + 1} of {len(trees)}"
    return _finish(ax, lay, equal=layout in ("circular", "radial"),
                   invert_y=layout in ("rectangular", "triangular"), title=title)


# ------------------------------------------------------------------------ network


def plot_network(network, *, ax=None, labels=True, fontsize: float = 8,
                 node_size: float = 18, edge_color: str = EDGE_COLOR,
                 node_color: str = "#3b5b92", linewidth: float = 0.9, title=None,
                 figsize=(7, 7)):
    """Draw a :class:`~splitstree.Network`, such as a median-joining network."""
    _pyplot()                       # the friendly error, before any other import
    from matplotlib.collections import LineCollection

    lay = network_layout(network)
    ax = _axes(ax, figsize)
    ax.add_collection(LineCollection(_segments(lay), colors=edge_color, linewidths=linewidth,
                                     zorder=1))
    carrying = np.array([bool(t) for t in lay.taxa])
    if lay.n_nodes:
        sizes = np.array([node_size * max(1, len(t)) ** 0.5 if t else node_size * 0.25
                          for t in lay.taxa])
        ax.scatter(lay.points[:, 0], lay.points[:, 1], s=sizes,
                   c=np.where(carrying, node_color, edge_color), zorder=2, linewidths=0)
    if labels is not False and labels is not None:
        _radial_labels(ax, lay, lay.points.mean(axis=0), fontsize, LABEL_COLOR,
                       0.012 * _scale(lay), _namer(labels))
    return _finish(ax, lay, equal=True, invert_y=False, title=title)


def plot(block, **kw):
    """Draw whatever ``block`` is: splits, trees or a network."""
    from .blocks import Network, Splits, Trees
    if isinstance(block, Splits):
        return plot_splits(block, **kw)
    if isinstance(block, Trees):
        return plot_tree(block, **kw)
    if isinstance(block, Network):
        return plot_network(block, **kw)
    raise TypeError(f"cannot draw {type(block).__name__}; drawable are Splits, Trees and Network")
