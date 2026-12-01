"""The examples and the tutorial notebook must run as they stand.

They are documentation, and documentation that no longer runs is worse than none. Each
example script is run in a fresh interpreter, as a user would run it; the notebook is
executed cell by cell. Both take a few seconds each, so they are marked slow:
``pytest -m "not slow"`` leaves them out.
"""

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
SCRIPTS = sorted(EXAMPLES.glob("[0-9]*.py"))


@pytest.mark.slow
@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.stem)
def test_example_runs(script):
    pytest.importorskip("matplotlib")
    env = dict(os.environ, MPLBACKEND="Agg")
    done = subprocess.run([sys.executable, str(script)], capture_output=True, text=True,
                          env=env, timeout=600)
    assert done.returncode == 0, f"{script.name} failed:\n{done.stdout[-2000:]}\n{done.stderr[-3000:]}"


def test_there_are_examples():
    assert len(SCRIPTS) >= 8


@pytest.mark.slow
def test_the_notebook_runs_without_errors():
    nbformat = pytest.importorskip("nbformat")
    nbclient = pytest.importorskip("nbclient")
    pytest.importorskip("ipykernel")
    pytest.importorskip("matplotlib")
    nb = nbformat.read(EXAMPLES / "tutorial.ipynb", as_version=4)
    nbclient.NotebookClient(nb, timeout=600, kernel_name="python3",
                            resources={"metadata": {"path": str(EXAMPLES)}}).execute()
    errors = [o for c in nb.cells if c.cell_type == "code" for o in c.outputs
              if o.output_type == "error"]
    assert not errors, errors[0]


def test_the_notebook_is_generated_from_its_source():
    """examples/tutorial.ipynb is written by tools/build_notebook.py; an edit made to the
    notebook by hand would be lost the next time it is rebuilt."""
    nbformat = pytest.importorskip("nbformat")
    sys.path.insert(0, str(EXAMPLES.parent / "tools"))
    try:
        import build_notebook
    finally:
        sys.path.pop(0)
    nb = nbformat.read(EXAMPLES / "tutorial.ipynb", as_version=4)
    assert [c.source for c in nb.cells] == [c.source for c in build_notebook.CELLS]


def test_the_links_of_the_readme_work_on_pypi():
    """PyPI shows README.md as the project page, where a relative link leads nowhere. The
    links to this repository and its Pages site must lead to files that are here."""
    root = EXAMPLES.parent
    links = re.findall(r"\]\(([^)\s]+)\)", (root / "README.md").read_text(encoding="utf-8"))
    assert links and [x for x in links if not x.startswith("https://")] == []
    ours = [re.sub(r"^.*/splitstree-py/(?:(?:blob|tree)/main/)?|#.*$", "", x)
            for x in links if "/splitstree-py/" in x]
    files = [f"docs/{x[:-5]}.md" if x.endswith(".html") else x for x in ours]
    assert files and [x for x in files if not (root / x).exists()] == []
