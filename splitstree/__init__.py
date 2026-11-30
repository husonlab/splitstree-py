"""splitstree - phylogenetic trees and networks: the SplitsTree algorithms, from Python.

The algorithms are SplitsTree's own, run in this process on a JVM that is started on
first use; the answers are the ones the SplitsTree application gives.

    >>> import splitstree as st
    >>> chars = st.read("alignment.fasta")            # or st.datasets.load("primates")
    >>> dist = st.hamming_distance(chars)
    >>> splits = st.neighbor_net(dist)
    >>> splits.plot()                                 # the split network (needs matplotlib)
    >>> tree = st.bootstrap_tree(st.neighbor_joining(dist), replicates=100)
    >>> print(st.methods(splits, tree))               # methods paragraph and references
    >>> st.write(splits, "network.nex")

Data: :class:`Characters`, :class:`Distances`, :class:`Splits`, :class:`Trees` and
:class:`Network`, each carrying its taxa. Algorithms: one function per SplitsTree
algorithm, snake_case (``neighbor_net``), with its options as keyword arguments, and a
class of the Java name (``NeighborNet``) carrying the same options;
:func:`list_algorithms` shows which apply to what. Files: :func:`read` and
:func:`write`, with the format detected. Drawing: ``.plot()`` and ``.layout()`` on
splits, trees and networks. Reproducibility: every result remembers how it was made
(:func:`history`, :func:`methods`).

Optional set-up, before the first call: ``st.configure(heap="8G", threads=8)``.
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
from .blocks import Characters, Distances, Network, Report, Split, Splits, Taxa, Trees
from .provenance import citations, history, methods
from . import datasets, layout, plot
from ._catalog import list_algorithms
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

__version__ = "6.11.1.0rc1"

__all__ = [
    "Taxa",
    "Distances",
    "Characters",
    "Splits",
    "Split",
    "Trees",
    "Network",
    "Report",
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
    "methods",
    "citations",
    "history",
    "plot",
    "datasets",
    "layout",
    "list_algorithms",
    "SplitsTreeError",
    "JvmNotFoundError",
    "JarsNotFoundError",
    "AlreadyStartedError",
    "__version__",
    *_algorithms.__all__,
]


def splitstree_version() -> str:
    """The version of SplitsTree whose jars this package runs, e.g. ``'6.11.0'``.

    Recorded by ``tools/sync_jars.py`` from ``git describe``, so a build two commits
    past a release reads ``'6.11.0-2-g284f6249'``. Java is told the same value at
    start-up, so this is also what SplitsTree itself reports. Starts the JVM.
    """
    start()
    from splitstree6.main import Version
    return str(Version.VERSION)
