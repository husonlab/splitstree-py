"""splitstree - the SplitsTree algorithms, from Python.

SplitsTree computes phylogenetic trees and networks. This package exposes its
algorithms directly: they are plain Java, they need no graphical toolkit, and
they run in this process through a JVM that is started on first use.

    >>> import splitstree as st
    >>> st.configure(heap="4G")           # optional, but must precede the first call
    >>> st.start()

The data blocks are here; the generated algorithm surface is still to come, so
for now algorithms are reached through their Java classes:

    >>> import numpy as np
    >>> d = st.Distances(np.array([[0., 2.], [2., 0.]]), ["a", "b"])
    >>> d.matrix.shape
    (2, 2)
"""

from ._jvm import (
    clear_java_messages,
    configure,
    is_started,
    java_messages,
    jvm,
    silence_java_stderr,
    start,
)
from . import algorithms as _algorithms
from .algorithms import *  # noqa: F401,F403 - the generated algorithm surface
from .blocks import Characters, Distances, Network, Split, Splits, Taxa, Trees
from .io import (
    detect,
    input_formats,
    output_formats,
    read,
    read_characters,
    read_distances,
    read_network,
    read_splits,
    read_trees,
    write,
)
from .errors import (
    AlreadyStartedError,
    JarsNotFoundError,
    JvmNotFoundError,
    SplitsTreeError,
)

__version__ = "0.0.1.dev0"

__all__ = [
    "Taxa",
    "Distances",
    "Characters",
    "Splits",
    "Split",
    "Trees",
    "Network",
    "read",
    "read_characters",
    "read_distances",
    "read_trees",
    "read_splits",
    "read_network",
    "write",
    "detect",
    "input_formats",
    "output_formats",
    "configure",
    "start",
    "is_started",
    "jvm",
    "silence_java_stderr",
    "java_messages",
    "clear_java_messages",
    "splitstree_version",
    "SplitsTreeError",
    "JvmNotFoundError",
    "JarsNotFoundError",
    "AlreadyStartedError",
    "__version__",
    *_algorithms.__all__,
]


def splitstree_version() -> str:
    """The version of the SplitsTree jars this package is running against.

    Reads it from the jar manifest, so it is ``dev`` for jars built from a
    checkout rather than from a release.
    """
    start()
    from splitstree6.main import Version
    return str(Version.VERSION)
