"""The base class the generated algorithm wrappers stand on.

Holds the option values a user passed, builds a fresh Java algorithm for each run with
those options applied, computes, and hands back the output block wrapped in its Python
class. A fresh instance per run matters: a Java algorithm carries mutable option state
and, in the application, is owned by a workflow node, so sharing one between calls would
leak settings from one call into the next.
"""

from __future__ import annotations

from ._jvm import start
from .errors import SplitsTreeError


class Algorithm:
    _java_class: str = ""
    _from_block: str = ""
    _to_block: str = ""
    _option_names: dict = {}
    citation: str = ""

    def __init__(self, **options):
        unknown = set(options) - set(self._option_names)
        if unknown:
            raise TypeError(
                f"{type(self).__name__} has no option(s) {sorted(unknown)}. "
                f"Known: {sorted(self._option_names) or 'none'}"
            )
        self.options = {k: v for k, v in options.items() if v is not None}

    # ------------------------------------------------------------------ running

    def _new_java(self):
        start()
        from java.lang import Class as JClass
        from splitstree6.options import Option

        alg = JClass.forName(self._java_class).getConstructor().newInstance()
        if not self.options:
            return alg
        by_name = {str(o.getName()): o for o in Option.getAllOptions(alg)}
        for py_name, value in self.options.items():
            option = by_name[self._option_names[py_name]]
            _set(option, value, self, py_name)
        return alg

    def apply(self, data, *, taxa=None, progress: bool = False):
        """Run the algorithm on a data block, returning a new one.

        :param data: the input block; its taxa are used unless ``taxa`` is given
        :param taxa: override the taxa
        :param progress: report progress on stderr rather than capturing it
        """
        start()
        from jloda.util.progress import ProgressPercentage, ProgressSilent
        from . import io as _io

        given = type(data).__name__
        if not hasattr(data, "_block"):
            raise TypeError(f"{type(self).__name__} needs a splitstree data block, got {given}")
        actual = str(data._block.getClass().getSimpleName())
        if actual != self._from_block:
            raise TypeError(
                f"{type(self).__name__} takes {self._from_block.replace('Block', '').lower()}, "
                f"not {actual.replace('Block', '').lower()}"
            )

        taxa = taxa if taxa is not None else data.taxa
        alg = self._new_java()
        if not alg.isApplicable(taxa._block, data._block):
            raise SplitsTreeError(
                f"{type(self).__name__} is not applicable to this input "
                f"({len(taxa)} taxa, {len(data) if hasattr(data, '__len__') else '?'} items)"
            )

        out = alg.getToClass().getConstructor().newInstance()
        alg.compute(ProgressPercentage() if progress else ProgressSilent(),
                    taxa._block, data._block, out)

        if self._to_block == "ReportBlock":
            return "\n".join(str(line) for line in out.getLines())
        return _io.wrap(out, taxa)

    __call__ = apply

    def __repr__(self) -> str:
        shown = ", ".join(f"{k}={v!r}" for k, v in self.options.items())
        return f"{type(self).__name__}({shown})"


def _set(option, value, alg, py_name):
    """Push a Python value into a Java option property, with a legible error."""
    kind = str(option.getOptionValueType())
    legal = option.getLegalValues()
    prop = option.getProperty()

    if legal is not None:
        names = [str(v) for v in legal]
        match = next((n for n in names if n.lower() == str(value).lower()), None)
        if match is None:
            raise ValueError(
                f"{type(alg).__name__}: {py_name}={value!r} is not one of {names}")
        prop.setValue(option.getEnumValueForName(match))
        return

    # set(), not setValue(): the property classes declare both setValue(Object) and
    # setValue(Boolean/Number), which JPype cannot choose between - it raises
    # "Ambiguous overloads". The primitive set() has exactly one signature.
    try:
        if kind == "Boolean":
            prop.set(bool(value))
        elif kind == "Integer":
            prop.set(int(value))
        elif kind in ("Double", "Float"):
            prop.set(float(value))
        elif kind == "String":
            prop.set(str(value))
        else:
            prop.setValue(value)
    except (TypeError, ValueError) as ex:
        raise ValueError(
            f"{type(alg).__name__}: {py_name}={value!r} is not a valid {kind.lower()}") from ex
