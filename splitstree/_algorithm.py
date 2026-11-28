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

    def _check_input(self, data) -> None:
        """Refuse a block of the wrong kind, by name, before anything is computed."""
        given = type(data).__name__
        if not hasattr(data, "_block"):
            raise TypeError(f"{type(self).__name__} needs a splitstree data block, got {given}")
        actual = str(data._block.getClass().getSimpleName())
        if actual != self._from_block:
            raise TypeError(
                f"{type(self).__name__} takes {self._from_block.replace('Block', '').lower()}, "
                f"not {actual.replace('Block', '').lower()}"
            )

    @staticmethod
    def _listener(progress: bool):
        from jloda.util.progress import ProgressPercentage, ProgressSilent
        return ProgressPercentage() if progress else ProgressSilent()

    def apply(self, data, *, taxa=None, progress: bool = False):
        """Run the algorithm on a data block, returning a new one.

        :param data: the input block; its taxa are used unless ``taxa`` is given
        :param taxa: override the taxa
        :param progress: report progress on stderr rather than capturing it
        """
        start()
        from . import io as _io

        self._check_input(data)

        taxa = taxa if taxa is not None else data.taxa
        alg = self._new_java()
        if not alg.isApplicable(taxa._block, data._block):
            raise SplitsTreeError(
                f"{type(self).__name__} is not applicable to this input "
                f"({len(taxa)} taxa, {len(data) if hasattr(data, '__len__') else '?'} items)"
            )

        _warn_if_experimental(self, alg)
        out = alg.getToClass().getConstructor().newInstance()
        characters = _characters_behind(alg, data)
        with _java_errors(self):
            if characters is not None:
                alg.compute(self._listener(progress), taxa._block, data._block, out,
                            characters._block)
            else:
                alg.compute(self._listener(progress), taxa._block, data._block, out)
        _stamp_network_type(alg, out)

        return _result(self, data, out, taxa)

    __call__ = apply

    def __repr__(self) -> str:
        shown = ", ".join(f"{k}={v!r}" for k, v in self.options.items())
        return f"{type(self).__name__}({shown})"


def _result(algorithm, data, out, taxa):
    """Wrap a computed Java block, recording which step produced it."""
    from . import io as _io
    from .blocks import Report
    from .provenance import Step
    if algorithm._to_block == "ReportBlock":
        result = Report("\n".join(str(line) for line in out.getLines()))
    else:
        result = _io.wrap(out, taxa)
    result._step = Step(algorithm=algorithm, input=data)
    return result


class _java_errors:
    """Turn the errors an algorithm reports into :class:`SplitsTreeError`.

    SplitsTree algorithms report a problem with their input - "too few trees", "some
    input trees have incomplete taxa", a NaN distance - by throwing an ``IOException``
    with a message meant for the user. That message is the useful part, so it becomes
    the Python error, with the Java exception kept as ``__cause__`` for anyone debugging.
    Anything else Java throws (a NullPointerException, say) is a defect, and is left to
    surface as it is rather than dressed up as an input problem.
    """

    def __init__(self, wrapper):
        self.name = type(wrapper).__name__

    def __enter__(self):
        return self

    def __exit__(self, kind, ex, tb):
        if ex is None:
            return False
        from java.io import IOException
        from jloda.util.progress import ProgressListener  # noqa: F401 - JVM is up
        canceled = type(ex).__name__ == "CanceledException"
        if isinstance(ex, IOException) or canceled:
            message = str(ex.getMessage() or "").strip() if hasattr(ex, "getMessage") else str(ex)
            if canceled:
                message = message or "canceled"
            prefix = f"{self.name}: "
            raise SplitsTreeError(message if message.startswith(prefix) else prefix + message) from ex
        return False


def _characters_behind(alg, data):
    """The alignment ``data`` was computed from, for an algorithm that can use it.

    Some algorithms take distances but label their output with the sequences behind
    them - the minimum spanning network does (``IUsesCharacters`` in SplitsTree). In the
    application they find those sequences two steps back up the workflow; here the same
    two steps are taken back through the block's history, so the output is the same.
    ``None`` when there is no such alignment, which those algorithms accept.
    """
    from splitstree6.algorithms import IUsesCharacters
    if not isinstance(alg, IUsesCharacters):
        return None
    from .blocks import Characters
    from .provenance import step_of
    parent = step_of(data).input
    return parent if isinstance(parent, Characters) else None


_warned: set = set()


def _warn_if_experimental(wrapper, alg) -> None:
    """Once per algorithm and process, as the SplitsTree workflow does on its first use."""
    from splitstree6.algorithms import IExperimental
    name = type(wrapper).__name__
    if name not in _warned and IExperimental.class_.isInstance(alg):
        import warnings
        _warned.add(name)
        warnings.warn(f"{name} is experimental code in SplitsTree", stacklevel=4)


def _stamp_network_type(alg, out) -> None:
    """Fill in the kind of network an algorithm produced, when the algorithm did not say.

    A copy of ``Algorithm.stampNetworkType`` in SplitsTree (``workflow/Algorithm.java``),
    which only the workflow calls - it is private, inside ``computeInWorkflow``. Without
    it a network computed here can stay ``Other`` where the application has
    ``DistanceNetwork`` or ``HaplotypeNetwork``, and ShaveFilter with ``deviation="Auto"``
    picks its deviation measure from that type, so the same call would give a different
    answer from Python than from the GUI. Only fills a gap, as the Java does.
    """
    from splitstree6.data import NetworkBlock
    if not isinstance(out, NetworkBlock) or out.getNetworkType() != NetworkBlock.Type.Other:
        return
    from splitstree6.algorithms.characters.characters2network import Characters2Network
    from splitstree6.algorithms.distances.distances2network import Distances2Network
    if isinstance(alg, Distances2Network):
        out.setNetworkType(NetworkBlock.Type.DistanceNetwork)
    elif isinstance(alg, Characters2Network):
        out.setNetworkType(NetworkBlock.Type.HaplotypeNetwork)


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
        elif kind in _ARRAY_KINDS:
            prop.setValue(_java_array(kind, value, alg, py_name))
        else:
            prop.setValue(value)
    except (TypeError, ValueError) as ex:
        if isinstance(ex, ValueError) and str(ex).startswith(type(alg).__name__):
            raise
        raise ValueError(
            f"{type(alg).__name__}: {py_name}={value!r} is not a valid {kind.lower()}") from ex


_ARRAY_KINDS = ("intArray", "doubleArray", "doubleSquareMatrix", "stringArray")


def _java_array(kind: str, value, alg, py_name):
    """A Python sequence (or numpy array) -> the Java array an array-valued option holds.

    Shapes are checked here, because Java would accept a base-frequency vector of the
    wrong length and only fail, or silently misbehave, inside the computation.
    """
    import jpype
    import numpy as np
    where = f"{type(alg).__name__}: {py_name}"
    if kind == "stringArray":
        if isinstance(value, str):          # one label is a list of one, not of characters
            value = [value]
        return jpype.JArray(jpype.JString)([str(v) for v in value])
    a = np.asarray(value, dtype=np.float64)
    if kind == "doubleSquareMatrix":
        if a.ndim != 2 or a.shape[0] != a.shape[1]:
            raise ValueError(f"{where} must be a square matrix, got shape {a.shape}")
        return jpype.JArray.of(np.ascontiguousarray(a))
    if a.ndim != 1:
        raise ValueError(f"{where} must be one-dimensional, got shape {a.shape}")
    if kind == "intArray":
        if not np.all(a == np.round(a)):
            raise ValueError(f"{where} must hold whole numbers")
        return jpype.JArray(jpype.JInt)([int(x) for x in a])
    return jpype.JArray(jpype.JDouble)(a.tolist())
