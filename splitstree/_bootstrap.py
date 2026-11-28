"""The bootstraps, which need more than the block they are handed.

Every other algorithm in this package is a function of its input. The three bootstraps are
not. To attach support values to a set of splits or to a tree they resample the *original
alignment* - which is not their input - and push each replicate through the same chain of
algorithms that produced that input in the first place.

In the SplitsTree application both come from the workflow, the object that knows where a
result came from. Here every block remembers the step that produced it
(:mod:`splitstree.provenance`), so when ``tree`` was computed from an alignment in this
session, nothing more is needed::

    chars = st.read_characters("algae.nex")
    tree = st.neighbor_joining(st.hamming_distance(chars))
    boot = st.bootstrap_tree(tree, replicates=100)      # finds chars and the pipeline

Both can still be given, and must be for a tree that was read from a file or built from
Newick, which carries no history::

    boot = st.bootstrap_tree(tree, characters=chars,
                             pipeline=[st.HammingDistance(), st.NeighborJoining()])

A stated ``pipeline`` must be the chain that actually produced ``tree``, with the same
options. Nothing can check that: name a different one and you get support values for a
computation nobody performed, and they will look entirely plausible - which is why the
history, when there is one, is the better source. What *is* checked, in Java, is that the
chain composes, that it starts at the alignment and that it ends where the bootstrap
needs it to - a chain ending in trees is completed with a tree selector when splits are
wanted, which is what the application does too.

The support values are exactly reproducible at a given ``random_seed``. The order the
splits come back in is not, and neither is the circular ordering computed from them; that
is a property of SplitsTree's bootstrap, not of this binding.
"""

from __future__ import annotations

from ._algorithm import Algorithm
from ._jvm import start
from .errors import SplitsTreeError


class BootstrapAlgorithm(Algorithm):
    """Base for the algorithms that resample an alignment and replay a pipeline.

    Generated subclasses take the same options as any other algorithm; what differs is
    :meth:`apply`, which needs the alignment and the pipeline as well as the input block.
    """

    def apply(self, data, *, characters=None, pipeline=None, taxa=None,
              progress: bool = False):
        """Bootstrap ``data``, resampling ``characters`` through ``pipeline``.

        :param data: the block to attach support values to
        :param characters: the alignment to resample - the one the analysis started from
        :param pipeline: the algorithms leading from that alignment to ``data``,
            in order, configured as they were when they produced it
        :param taxa: override the taxa; ``data``'s are used otherwise
        :param progress: report progress on stderr rather than capturing it
        """
        start()
        from ._algorithm import _result, _warn_if_experimental

        self._check_input(data)
        characters, pipeline = self._from_history(data, characters, pipeline)
        characters = self._check_characters(characters)
        supplier = self._path_supplier(pipeline)

        taxa = taxa if taxa is not None else data.taxa
        alg = self._new_java()
        # deliberately NOT alg.isApplicable(): that asks whether this may be added to a
        # workflow, and there is no workflow here. The pipeline is checked instead.
        out = alg.getToClass().getConstructor().newInstance()
        _warn_if_experimental(self, alg)
        from ._algorithm import _java_errors
        with _java_errors(self):
            alg.compute(self._listener(progress), taxa._block, data._block, out,
                        characters._block, supplier)
        return _result(self, data, out, taxa)

    __call__ = apply

    # ------------------------------------------------------------------ arguments

    def _from_history(self, data, characters, pipeline):
        """Fill in whichever of ``characters`` and ``pipeline`` was not given, from the
        steps that produced ``data``. Explicit arguments always win."""
        if characters is not None and pipeline is not None:
            return characters, pipeline
        from .blocks import Characters
        from .provenance import pipeline_from, step_of

        if characters is None:
            found, steps = pipeline_from(data, Characters)
        else:                                   # walk back to the alignment that was named
            found, steps, current, collected = None, None, data, []
            while current is not None and step_of(current).algorithm is not None:
                collected.append(step_of(current).algorithm)
                current = step_of(current).input
                if current is characters:
                    found, steps = characters, collected[::-1]
                    break
        if found is None:
            raise TypeError(
                f"{type(self).__name__} needs characters= and pipeline=: bootstrapping "
                f"resamples the alignment the input was computed from, and this input has no "
                f"such history in this session"
                + (" leading back to the characters given" if characters is not None else "")
                + " (it was read from a file or built in Python). Pass both explicitly")
        return found, (pipeline if pipeline is not None else steps)

    def _check_characters(self, characters):
        from .blocks import Characters
        if characters is None:
            raise TypeError(
                f"{type(self).__name__} needs characters=: bootstrapping resamples the "
                f"original alignment, which is not its input"
            )
        if not isinstance(characters, Characters):
            raise TypeError(
                f"{type(self).__name__}: characters= must be an alignment, got "
                f"{type(characters).__name__}"
            )
        return characters

    def _path_supplier(self, pipeline):
        """Hand the stated chain to Java, which checks that it composes."""
        from java.util import ArrayList
        from splitstree6.algorithms.utils import BootstrappingUtils
        from splitstree6.data import SplitsBlock, TreesBlock

        if not pipeline:
            raise TypeError(
                f"{type(self).__name__} needs pipeline=: the algorithms that led from the "
                f"alignment to this input, so each replicate can take the same route"
            )
        steps = ArrayList()
        for step in pipeline:
            if isinstance(step, type) and issubclass(step, Algorithm):
                raise TypeError(
                    f"{type(self).__name__}: pipeline= takes algorithm instances, not "
                    f"classes - write {step.__name__}() rather than {step.__name__}"
                )
            if not isinstance(step, Algorithm):
                raise TypeError(
                    f"{type(self).__name__}: pipeline= takes algorithms, got "
                    f"{type(step).__name__}"
                )
            steps.add(step._new_java())

        target = TreesBlock if self._to_block == "TreesBlock" else SplitsBlock
        try:
            return BootstrappingUtils.newPathSupplier(steps, target.class_)
        except Exception as ex:                                  # a Java IOException
            message = getattr(ex, "message", None)
            text = str(message() if callable(message) else ex)
            raise SplitsTreeError(
                text.replace("Bootstrapping: ", f"{type(self).__name__}: pipeline= ", 1)
                + ". The pipeline is the chain of algorithms that produced this input, "
                  "starting from the alignment"
            ) from ex
