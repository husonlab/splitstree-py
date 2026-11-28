"""What algorithms there are, and which apply to what."""

from __future__ import annotations

import inspect
from dataclasses import dataclass

_KINDS = {"characters": "CharactersBlock", "distances": "DistancesBlock",
          "splits": "SplitsBlock", "trees": "TreesBlock", "network": "NetworkBlock",
          "report": "ReportBlock", "genomes": "GenomesBlock"}


@dataclass(frozen=True)
class AlgorithmInfo:
    name: str
    function: str
    input: str
    output: str
    description: str
    cite: str
    options: tuple[str, ...]

    def __str__(self) -> str:
        return f"{self.function:32} {self.input:>10} -> {self.output:<10} {self.description}"


class Catalog(list):
    """A list of :class:`AlgorithmInfo` that prints as a table."""

    def __str__(self) -> str:
        return "\n".join(str(a) for a in self)

    def __repr__(self) -> str:
        return f"<{len(self)} algorithms>\n{self}"

    def _repr_html_(self) -> str:
        import html
        rows = "".join(
            f"<tr><td><code>{a.function}</code></td><td>{a.input}</td><td>{a.output}</td>"
            f"<td>{html.escape(a.description)}</td><td>{html.escape(a.cite)}</td></tr>"
            for a in self)
        return ("<table><tr><th>function</th><th>input</th><th>output</th>"
                f"<th>description</th><th>cite</th></tr>{rows}</table>")


def _short(block: str) -> str:
    return block.replace("Block", "").lower()


def list_algorithms(input: str | None = None, output: str | None = None) -> Catalog:
    """Every algorithm, or those taking ``input`` and/or producing ``output``.

    ``input`` and ``output`` are kinds of data: ``"characters"``, ``"distances"``,
    ``"splits"``, ``"trees"``, ``"network"``, ``"report"``.

        >>> print(st.list_algorithms("distances", "splits"))
        neighbor_net                      distances -> splits  Computes a set of cyclic splits ...
    """
    from . import algorithms
    for kind in (input, output):
        if kind is not None and kind.lower() not in _KINDS:
            raise ValueError(f"unknown kind {kind!r}; one of {sorted(_KINDS)}")
    out = Catalog()
    for name in algorithms.__all__:
        cls = getattr(algorithms, name)
        if not inspect.isclass(cls):
            continue
        if input is not None and cls._from_block != _KINDS[input.lower()]:
            continue
        if output is not None and cls._to_block != _KINDS[output.lower()]:
            continue
        doc = (cls.__doc__ or "").strip().splitlines()[0] if cls.__doc__ else ""
        cite = ", ".join(cls.citation.split(";")[0::2]) if cls.citation else ""
        out.append(AlgorithmInfo(
            # the generator lists each class followed by its function
            name=name, function=algorithms.__all__[algorithms.__all__.index(name) + 1],
            input=_short(cls._from_block), output=_short(cls._to_block),
            description=doc, cite=cite.strip(), options=tuple(cls._option_names)))
    return out
