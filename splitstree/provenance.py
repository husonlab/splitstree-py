"""Where a result came from: the chain of steps, the methods text and the references.

In the SplitsTree application an analysis is an explicit object - the workflow - and
two things follow from that which a pile of function calls would lose: the program can
write a methods paragraph with citations for what was done, and a bootstrap knows which
alignment and which chain of algorithms to replay. This module keeps both from Python.

Every block remembers the step that produced it: the file it was read from, or the
algorithm (with its options) and the block it was applied to. Nothing is recorded
anywhere else, so the history of a result is exactly the chain of objects it was built
from, and it goes away when they do.

    >>> chars = st.read_characters("primates.nex")
    >>> splits = st.neighbor_net(st.hamming_distance(chars))
    >>> print(st.methods(splits))
    Methods:
    Analysis was performed using SplitsTree 6.11.0 (Huson and Bryant 2024).
    The original input consisted of 12 taxa and 12 character sequences of length 898.
    The Hamming Distance method (Hamming 1950) was used so as to obtain a 12x12 distance matrix.
    The Neighbor Net method (Bryant & Moulton 2004, ...) was used so as to obtain 30 splits, cyclic.
    ...

The sentences are SplitsTree's own: the templates, the option report and the citation
keys are all asked of the Java classes that the application's methods text uses.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Step:
    """How one block came to be."""

    algorithm: object = None
    """The :class:`~splitstree._algorithm.Algorithm` that computed it, with its options;
    ``None`` for a block that was read or constructed."""
    input: object = None
    """The block the algorithm was applied to."""
    path: str | None = None
    """The file it was read from, if it was read."""

    @property
    def is_origin(self) -> bool:
        return self.algorithm is None

    def __repr__(self) -> str:
        if self.algorithm is not None:
            return f"Step({self.algorithm!r} on {self.input!r})"
        if self.path:
            return f"Step(read {Path(self.path).name!r})"
        return "Step(constructed in Python)"


CONSTRUCTED = Step()


def step_of(block) -> Step:
    return getattr(block, "_step", CONSTRUCTED)


def history(block) -> list[Step]:
    """The steps that produced ``block``, oldest first.

    The first step is where the data came from - a file, or Python - and each later one
    is an algorithm applied to the result of the step before.
    """
    steps = []
    seen = set()
    current = block
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        step = step_of(current)
        steps.append(step)
        current = step.input
    return steps[::-1]


def origin(block):
    """The first block of the chain: the input the analysis started from."""
    current = block
    while step_of(current).input is not None:
        current = step_of(current).input
    return current


def pipeline_from(block, start_type):
    """The algorithms leading from the nearest ``start_type`` block back in the chain to
    ``block``, in order, and that block - or ``(None, None)`` if there is none."""
    algorithms = []
    current = block
    while current is not None:
        if isinstance(current, start_type) and algorithms:
            return current, algorithms[::-1]
        step = step_of(current)
        if step.algorithm is None:
            break
        algorithms.append(step.algorithm)
        current = step.input
    return None, None


# ------------------------------------------------------------------- methods text


def methods(*blocks) -> str:
    """A methods paragraph and reference list for the analyses that produced ``blocks``.

    Pass the results you are reporting; the steps they share are described once. The
    wording is SplitsTree's (``ExtractMethodsText``): one sentence per algorithm, naming
    any option that differs from its default, with the citation keys, followed by the
    full references.
    """
    from ._jvm import start
    start()
    from splitstree6.cite import ExtractCitations, ExtractMethodsText, ExtractOptionsText
    from splitstree6.algorithms import IFilter
    from . import splitstree_version

    if not blocks:
        raise TypeError("methods() needs at least one result to describe")

    references = {}
    for pair in ExtractCitations.getKeyCitations():
        references[str(pair.getFirst())] = str(pair.getSecond())
    keys = ", ".join(str(p.getFirst()) for p in ExtractCitations.getKeyCitations())

    out = ["Methods:"]
    out.append(str(ExtractMethodsText.PreambleTemplate).replace("%n", "")
               % (f"SplitsTree {splitstree_version()}", f" ({keys})" if keys else ""))
    out[-1] = out[-1].replace("  (", " (")

    origins_described = set()
    lines_seen = set()
    for block in blocks:
        chain = history(block)
        first = origin(block)
        if id(first) not in origins_described:
            origins_described.add(id(first))
            out.append(str(ExtractMethodsText.InputDataTemplate).replace("%n", "")
                       % (_short(first.taxa._block), _short(first._block)))
        current_blocks = _blocks_along(block)
        for step, produced in zip(chain[1:], current_blocks[1:]):
            alg = step.algorithm._new_java()
            name = _from_camel(str(alg.getName()))
            options = str(ExtractOptionsText.apply(alg))
            options = f" ({options})" if options else ""
            if isinstance(alg, IFilter):
                if not alg.isActive():
                    continue
                line = (str(ExtractMethodsText.FilterTemplate).replace("%n", "")
                        % (name, options, _full_stop(_lower_first(str(alg.getShortDescription())))))
            else:
                cites = ExtractCitations.apply(alg)
                if cites is not None:
                    for pair in cites:
                        references[str(pair.getFirst())] = str(pair.getSecond())
                line = (str(ExtractMethodsText.MethodWithOutputTemplate).replace("%n", "")
                        % (name, str(ExtractMethodsText.getKeysString(alg)), options,
                           _describe(produced), ""))
            if line not in lines_seen:
                lines_seen.add(line)
                out.append(line)

    if references:
        out.append("")
        out.append("References:")
        for key in sorted(references):
            out.append(f"{key}: {references[key]}")
    return "\n".join(out) + "\n"


def citations(*blocks) -> dict[str, str]:
    """Key -> full reference, for everything used to produce ``blocks``."""
    text = methods(*blocks)
    refs = text.split("References:\n", 1)[1] if "References:\n" in text else ""
    out = {}
    for line in refs.splitlines():
        key, _, paper = line.partition(": ")
        if key:
            out[key] = paper
    return out


def _blocks_along(block) -> list:
    chain = []
    current = block
    while current is not None:
        chain.append(current)
        current = step_of(current).input
    return chain[::-1]


def _short(java_block) -> str:
    # the workflow refreshes this whenever a node's block changes; nothing else does
    java_block.updateShortDescription()
    return str(java_block.getShortDescription()).strip()


def _describe(block) -> str:
    """The short description of a result; a report has no block, so it gets a noun."""
    if isinstance(block, str):
        return "a report"
    return _short(block._block)


def _from_camel(name: str) -> str:
    from jloda.util import StringUtils
    return str(StringUtils.fromCamelCase(name))


def _lower_first(s: str) -> str:
    s = s.strip()
    return s[:1].lower() + s[1:]


def _full_stop(s: str) -> str:
    s = s.strip()
    return s if s.endswith(".") else s + "."
