"""splitstree - the SplitsTree algorithms, from Python.

SplitsTree computes phylogenetic trees and networks. This package exposes its
algorithms directly: they are plain Java, they need no graphical toolkit, and
they run in this process through a JVM that is started on first use.

    >>> import splitstree as st
    >>> st.configure(heap="4G")           # optional, but must precede the first call
    >>> st.start()

Nothing here yet computes anything: this is the JVM bootstrap (step 2 of the
plan). The data blocks and the generated algorithm surface follow.
"""

from ._jvm import configure, is_started, jvm, silence_java_stderr, start
from .errors import (
    AlreadyStartedError,
    JarsNotFoundError,
    JvmNotFoundError,
    SplitsTreeError,
)

__version__ = "0.0.1.dev0"

__all__ = [
    "configure",
    "start",
    "is_started",
    "jvm",
    "silence_java_stderr",
    "splitstree_version",
    "SplitsTreeError",
    "JvmNotFoundError",
    "JarsNotFoundError",
    "AlreadyStartedError",
    "__version__",
]


def splitstree_version() -> str:
    """The version of the SplitsTree jars this package is running against.

    Reads it from the jar manifest, so it is ``dev`` for jars built from a
    checkout rather than from a release.
    """
    start()
    from splitstree6.main import Version
    return str(Version.VERSION)
