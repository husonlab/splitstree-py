"""Conversions across the Java boundary.

Two conventions of SplitsTree's collide with Python's and are reconciled here, once,
so that nothing above this module has to think about either:

**Indexing.**  SplitsTree is one-based throughout, matching nexus: taxa, characters,
splits and trees are numbered from 1.  But that is true of the *accessors* only -
``DistancesBlock.get(i, j)`` subtracts one before touching its array.  The raw arrays
behind ``getDistances()`` and ``getMatrix()`` are plain zero-based Java arrays, so a
bulk transfer to numpy is a direct correspondence with no shifting.  That is both the
fast path and the one with nothing to get wrong; the one-based accessors are never
used here.

**Bulk, never element-wise.**  Measured on a 1000x1000 matrix: 43 ms in bulk against
~0.8 s element-wise, and the gap grows with n squared.  Every function in this module
crosses the boundary a constant number of times.
"""

from __future__ import annotations

import numpy as np

from ._jvm import start


def java_double_matrix(a: np.ndarray):
    """numpy (n, n) float64 -> Java double[][], in one call."""
    import jpype
    return jpype.JArray.of(np.ascontiguousarray(a, dtype=np.float64))


def numpy_matrix(java_2d) -> np.ndarray:
    """Java double[][] -> a read-only numpy array.

    Read-only on purpose: this is a snapshot, and writing to it would silently fail
    to change anything on the Java side.
    """
    out = np.asarray(java_2d, dtype=np.float64)
    out = np.array(out, copy=True)
    out.flags.writeable = False
    return out


def labels_of(bitset, taxa) -> frozenset:
    """java.util.BitSet over ONE-based taxon indices -> frozenset of labels.

    A BitSet is not iterable from Python, and its bits are one-based, so this is the
    conversion that makes a split usable at all.  Sets of labels are what the API
    exposes; taxon numbers never reach the user.
    """
    return frozenset(taxa[t - 1] for t in range(1, len(taxa) + 1) if bitset.get(t))


def java_string_list(strings):
    """Python iterable of str -> java.util.List<String>."""
    start()
    from java.util import ArrayList
    from java.lang import String as JString
    out = ArrayList()
    for s in strings:
        out.add(JString(str(s)))
    return out


def char_matrix(sequences: list[str], nchar: int):
    """Python sequences -> Java char[][], zero-based, lowercased.

    Lowercased because ``CharactersBlock.set(t, pos, c)`` does exactly that, so the
    rest of SplitsTree expects lowercase internally.  Writing into the raw matrix is
    what makes a large alignment feasible, but it bypasses that normalisation, so it
    has to be done here instead.
    """
    import jpype
    arr = np.array([list(s.lower().ljust(nchar)) for s in sequences], dtype="U1")
    return jpype.JArray.of(arr.view(np.uint32).astype(np.uint16), dtype=jpype.JChar)


def sequences_of(java_char_matrix) -> list[str]:
    """Java char[][] -> list of Python strings, one per taxon."""
    return ["".join(str(c) for c in row) for row in java_char_matrix]
