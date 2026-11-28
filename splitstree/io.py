"""Reading and writing files.

Which readers and writers exist is asked of Java rather than hard-coded here - 18
readers and 31 writers in SplitsTree 6.11.0 - so a format added to SplitsTree shows up
in :func:`input_formats` without this file changing.

Reading auto-detects both the kind of data and the file format, so ``read()`` returns
a :class:`~splitstree.blocks.Characters`, :class:`~splitstree.blocks.Distances`,
:class:`~splitstree.blocks.Trees`, :class:`~splitstree.blocks.Splits` or
:class:`~splitstree.blocks.Network` according to what the file holds.
"""

from __future__ import annotations

import os
from pathlib import Path

from ._jvm import start
from .blocks import Characters, Distances, Network, Splits, Taxa, Trees
from .errors import SplitsTreeError
from .provenance import Step

UNKNOWN = "Unknown"

_WRAPPERS = {
    "CharactersBlock": Characters,
    "DistancesBlock": Distances,
    "SplitsBlock": Splits,
    "TreesBlock": Trees,
    "NetworkBlock": Network,
}


def _managers():
    start()
    from splitstree6.io.readers import ImportManager
    from splitstree6.io.writers import ExportManager
    return ImportManager.getInstance(), ExportManager.getInstance()


def wrap(java_block, taxa: Taxa):
    """Wrap a Java data block in its Python class."""
    name = str(java_block.getClass().getSimpleName())
    cls = _WRAPPERS.get(name)
    if cls is None:
        raise SplitsTreeError(f"no Python wrapper for {name} yet")
    return cls(_block=java_block, _taxa=taxa)


# ------------------------------------------------------------------ discovery


def input_formats() -> list[str]:
    """Every file format SplitsTree can read, e.g. ``['CSV', 'FastA', ...]``."""
    importer, _ = _managers()
    return sorted(str(f) for f in importer.getAllFileFormats() if str(f) != UNKNOWN)


def output_formats(block=None) -> list[str]:
    """Every exporter, or only those that accept the given block."""
    _, exporter = _managers()
    if block is None:
        return sorted(str(n) for n in exporter.getExporterNames())
    return sorted(str(n) for n in exporter.getExporterNames(block._block))


def detect(path) -> tuple[str, str]:
    """What SplitsTree makes of a file: ``(data type, file format)``.

    Both may come back ``'Unknown'``; that is the answer, not an error.
    """
    importer, _ = _managers()
    p = _existing(path)
    data_type = importer.determineInputType(str(p))
    fmt = str(importer.getFileFormat(str(p)))
    return (str(data_type.getSimpleName()) if data_type is not None else UNKNOWN), fmt


# ---------------------------------------------------------------------- read


def _existing(path) -> Path:
    p = Path(path).expanduser()
    if not p.is_file():
        raise FileNotFoundError(f"no such file: {p}")
    return p


def read(path, *, format: str | None = None, progress: bool = False):
    """Read a file, returning whichever block type it holds.

    :param path: the file to read
    :param format: force a file format instead of detecting one; see :func:`input_formats`
    :param progress: print progress to stderr while reading
    """
    start()
    from jloda.util.progress import ProgressPercentage, ProgressSilent
    from splitstree6.io.readers import Importer

    importer, _ = _managers()
    p = _existing(path)

    data_type = importer.determineInputType(str(p))
    if data_type is None:
        detected_type, detected_format = detect(p)
        raise SplitsTreeError(
            f"could not work out what kind of data is in {p.name} "
            f"(format detected as {detected_format!r}).\n"
            f"Readable formats are: {', '.join(input_formats())}"
        )

    file_format = format or str(importer.getFileFormat(str(p)))
    if file_format == UNKNOWN:
        raise SplitsTreeError(
            f"could not work out the format of {p.name}. Pass format= explicitly; "
            f"one of: {', '.join(input_formats())}"
        )

    reader = importer.getImporterByDataTypeAndFileFormat(data_type, file_format)
    if reader is None:
        raise SplitsTreeError(
            f"{p.name}: no reader for {str(data_type.getSimpleName())} in format {file_format!r}. "
            f"Formats available: {', '.join(input_formats())}"
        )

    pair = Importer.apply(ProgressPercentage() if progress else ProgressSilent(), reader, str(p))
    taxa = Taxa(_block=pair.getFirst())
    block = wrap(pair.getSecond(), taxa)
    block._step = Step(path=str(p))
    return block


def _typed(path, expected, name, **kw):
    block = read(path, **kw)
    if not isinstance(block, expected):
        raise SplitsTreeError(
            f"{Path(path).name} holds {type(block).__name__.lower()}, not {name}. "
            f"Use splitstree.read() if you do not know what a file contains."
        )
    return block


def read_characters(path, **kw) -> Characters:
    """Read an alignment, failing if the file holds something else."""
    return _typed(path, Characters, "an alignment", **kw)


def read_distances(path, **kw) -> Distances:
    return _typed(path, Distances, "distances", **kw)


def read_trees(path, **kw) -> Trees:
    return _typed(path, Trees, "trees", **kw)


def read_splits(path, **kw) -> Splits:
    return _typed(path, Splits, "splits", **kw)


def read_network(path, **kw) -> Network:
    return _typed(path, Network, "a network", **kw)


# --------------------------------------------------------------------- write


def _format_for_suffix(block, suffix: str) -> str | None:
    """Which exporter claims this file extension, for this block type?"""
    _, exporter = _managers()
    suffix = suffix.lstrip(".").lower()
    for writer in exporter.getExporters(block._block.getClass()):
        if any(str(e).lower() == suffix for e in writer.getFileExtensions()):
            return str(writer.getName())
    return None


def write(block, path, *, format: str | None = None, prepend_taxa: bool = True) -> Path:
    """Write a block to a file.

    :param block: a Characters, Distances, Splits, Trees or Network
    :param path: where to write; the format is taken from the suffix if not given
    :param format: an exporter name; see :func:`output_formats`
    :param prepend_taxa: for Nexus, write a complete file rather than a bare block
    :returns: the path written

    On ``prepend_taxa``: SplitsTree's plain ``Nexus`` exporter writes only the data
    block - no ``#nexus`` line and no ``TAXA`` block - because the application
    concatenates several blocks into one file.  As a standalone file that is not
    valid nexus, and SplitsTree's own reader will not take it back.  So this defaults
    to writing the complete file, and ``prepend_taxa=False`` gets the fragment for
    anyone assembling one by hand.
    """
    start()
    from java.io import BufferedWriter, FileOutputStream, OutputStreamWriter
    from java.nio.charset import StandardCharsets

    _, exporter = _managers()
    p = Path(path).expanduser()

    available = output_formats(block)
    if format is None:
        format = _format_for_suffix(block, p.suffix) or "Nexus"
    if format not in available:
        raise SplitsTreeError(
            f"cannot write {type(block).__name__.lower()} as {format!r}. "
            f"Available for this block: {', '.join(available)}"
        )

    # "NexusWithTaxa" is ExportManager's name for a complete Nexus file. Since SplitsTree
    # 6.11.0 write() sets the shared writer's prepend flag on every call, either way; up to
    # then it set it and never cleared it, and this function set the flag by hand instead.
    # Setting it by hand no longer works - write() overrides it - so the name is the way.
    java_format = "NexusWithTaxa" if format == "Nexus" and prepend_taxa else format

    p.parent.mkdir(parents=True, exist_ok=True)
    # the Writer overload deliberately: exportFile(String, ...) also touches
    # RecentFilesManager and NotificationManager, which are desktop-application state
    w = BufferedWriter(OutputStreamWriter(FileOutputStream(str(p)), StandardCharsets.UTF_8))
    try:
        exporter.write(block.taxa._block, block._block, java_format, w)
    finally:
        w.close()
    return p
