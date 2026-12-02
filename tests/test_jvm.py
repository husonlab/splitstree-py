"""Tests for the JVM bootstrap.

Split deliberately into tests that need no JVM (fast, always runnable) and ones
that start it. Because a process gets one JVM once, the starting tests cannot be
isolated from each other - they share the JVM, and that is a fact about JPype
rather than a shortcoming of the tests.
"""

import os
import platform
import subprocess
import sys
from pathlib import Path

import pytest

import splitstree as st
from splitstree import _jvm


# ---------------------------------------------------------------- no JVM needed

@pytest.mark.parametrize("given,expected", [
    ("arm64", "arm64"), ("aarch64", "arm64"), ("AARCH64", "arm64"),
    ("x86_64", "x86_64"), ("amd64", "x86_64"), ("AMD64", "x86_64"), ("x64", "x86_64"),
    ("i386", "x86"), ("x86", "x86"),
    ("riscv64", "riscv64"),                 # unknown names pass through, lowercased
])
def test_arch_names_are_normalised(given, expected):
    """Python and Java spell architectures differently; comparing them raw
    would reject a perfectly good JVM."""
    assert _jvm._canonical_arch(given) == expected


def test_interpreter_arch_agrees_with_platform():
    assert _jvm.interpreter_arch() == _jvm._canonical_arch(platform.machine())


def test_probe_rejects_a_directory_that_is_not_a_java_home(tmp_path):
    jvm, why = _jvm._probe(tmp_path)
    assert jvm is None and "no bin" in why


def test_probe_rejects_a_missing_directory(tmp_path):
    jvm, why = _jvm._probe(tmp_path / "nope")
    assert jvm is None and why == "no such directory"


def test_jars_error_names_every_place_it_looked(monkeypatch, tmp_path):
    monkeypatch.setitem(_jvm._config, "jars", tmp_path)      # empty
    monkeypatch.setenv("SPLITSTREE_JARS", str(tmp_path))
    monkeypatch.setattr(_jvm, "__file__", str(tmp_path / "_jvm.py"))
    with pytest.raises(st.JarsNotFoundError) as e:
        _jvm.find_jars()
    text = str(e.value)
    assert "configure(jars=" in text and "SPLITSTREE_JARS" in text and "sync_jars" in text


def test_no_jvm_error_says_where_it_looked_and_how_to_fix(monkeypatch):
    """The most important error message in the package."""
    monkeypatch.setattr(_jvm, "_candidates", lambda: [
        ("splitstree.configure(jvm_path=...)", None),
        ("$JAVA_HOME", Path("/definitely/not/a/jdk")),
    ])
    with pytest.raises(st.JvmNotFoundError) as e:
        _jvm.find_jvm()
    text = str(e.value)
    assert "No usable Java runtime found" in text
    assert _jvm.interpreter_arch() in text            # says what it needs
    assert str(Path("/definitely/not/a/jdk")) in text  # says what it tried
    assert "rejected:" in text                        # says why
    assert "JAVA_HOME" in text                        # says how to fix


@pytest.mark.parametrize("built_for,expected", [
    ("win-amd64", "x86_64"), ("win-arm64", "arm64"), ("win32", "x86"),
])
def test_on_windows_the_architecture_is_that_of_python(monkeypatch, built_for, expected):
    """On Windows for ARM, platform.machine() (3.12 and later) names the computer's. JPype
    has wheels for x64 Python only, so every JVM that fits would be refused."""
    import sysconfig
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sysconfig, "get_platform", lambda: built_for)
    monkeypatch.setattr(platform, "machine", lambda: "ARM64")
    assert _jvm.interpreter_arch() == expected


# ------------------------------------------------------------------ java on PATH

LIBRARY = {"darwin": "lib/server/libjvm.dylib", "win32": "bin/server/jvm.dll"}.get(
    sys.platform, "lib/server/libjvm.so")


def fake_java(directory: Path, *lines: str) -> Path:
    """A program called java that answers -XshowSettings:properties with the given lines."""
    directory.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        launcher = directory / "java.bat"
        launcher.write_text("@echo off\n" + "".join(f"echo     {x}\n" for x in lines))
    else:
        launcher = directory / "java"
        launcher.write_text("#!/bin/sh\ncat <<'END'\n"
                            + "".join(f"    {x}\n" for x in lines) + "END\n")
        launcher.chmod(0o755)
    return launcher


def fake_home(home: Path) -> Path:
    library = home / LIBRARY
    library.parent.mkdir(parents=True)
    library.touch()
    return library


@pytest.fixture
def only_java_on_path(monkeypatch, tmp_path):
    """Nothing configured, JAVA_HOME not set, no conda: java on PATH is the only source left."""
    monkeypatch.setitem(_jvm._config, "jvm_path", None)
    for var in ("SPLITSTREE_JAVA_HOME", "JAVA_HOME"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(_jvm, "_macos_installed_jvms", lambda: [])
    for name in ("prefix", "base_prefix"):
        monkeypatch.setattr(sys, name, str(tmp_path / "no conda"))
    return lambda launcher: monkeypatch.setattr(_jvm.shutil, "which", lambda name: str(launcher))


def fits(home: Path, version: str = "21.0.1") -> list[str]:
    return [f"java.home = {home}", f"java.version = {version}",
            f"os.arch = {_jvm.interpreter_arch()}"]


def test_java_on_path_need_not_be_in_the_bin_of_its_home(only_java_on_path, tmp_path):
    """Oracle's javapath on Windows, and the shims of jenv and asdf: java is alone there."""
    library = fake_home(tmp_path / "jdk-21")
    only_java_on_path(fake_java(tmp_path / "javapath", *fits(tmp_path / "jdk-21")))
    chosen = _jvm.find_jvm()
    assert (chosen.home, chosen.library, chosen.version) == (tmp_path / "jdk-21", library, 21)


def test_java_on_path_is_not_looked_for_around_the_launcher(only_java_on_path, tmp_path):
    """/usr/bin/java on macOS starts a JDK from elsewhere. Searching all of /usr for a
    libjvm found one of the other architecture, which could not be loaded."""
    library = fake_home(tmp_path / "jdk")
    fake_home(tmp_path / "usr" / "local" / "Cellar" / "openjdk" / "other")
    only_java_on_path(fake_java(tmp_path / "usr" / "bin", *fits(tmp_path / "jdk")))
    assert _jvm.find_jvm().library == library


def test_java_on_path_without_a_library_is_rejected(only_java_on_path, tmp_path):
    fake_home(tmp_path / "usr" / "local" / "Cellar" / "openjdk" / "other")
    only_java_on_path(fake_java(tmp_path / "usr" / "bin", *fits(tmp_path / "gone")))
    with pytest.raises(st.JvmNotFoundError, match="no libjvm found"):
        _jvm.find_jvm()


def test_java_on_path_that_is_too_old_is_rejected(only_java_on_path, tmp_path):
    fake_home(tmp_path / "jdk8")
    launcher = fake_java(tmp_path / "javapath", *fits(tmp_path / "jdk8", "1.8.0_441"))
    only_java_on_path(launcher)
    with pytest.raises(st.JvmNotFoundError, match="Java 8, need 17 or later") as e:
        _jvm.find_jvm()
    assert str(launcher) in str(e.value)


def conda_environment(prefix: Path) -> Path:
    """An environment with openjdk in it, as conda-forge lays it out."""
    (prefix / "conda-meta").mkdir(parents=True)
    return prefix / "Library" / "lib" / "jvm" if os.name == "nt" else prefix / "lib" / "jvm"


def test_the_java_of_the_conda_environment_is_a_candidate_before_the_path(monkeypatch, tmp_path):
    """Activating the environment sets JAVA_HOME, but Jupyter and R do not activate it."""
    home = conda_environment(tmp_path / "env")
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "env"))
    monkeypatch.setattr(sys, "base_prefix", str(tmp_path / "env"))
    where = [x for _, x in _jvm._candidates()]
    sources = [x for x, _ in _jvm._candidates()]
    assert where.count(home) == 1
    assert sources.index("$JAVA_HOME") < where.index(home) < sources.index(_jvm._ON_PATH)


def test_a_virtual_environment_made_from_conda_has_its_java(monkeypatch, tmp_path):
    home = conda_environment(tmp_path / "env")
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "venv"))
    monkeypatch.setattr(sys, "base_prefix", str(tmp_path / "env"))
    assert home in [x for _, x in _jvm._candidates()]


def test_outside_conda_there_is_no_such_candidate(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    monkeypatch.setattr(sys, "base_prefix", str(tmp_path))
    assert not any("conda" in source for source, _ in _jvm._candidates())


@pytest.mark.skipif(os.name == "nt", reason="a home must have a java.exe, which this test cannot make")
def test_the_java_of_the_conda_environment_is_found(only_java_on_path, monkeypatch, tmp_path):
    home = conda_environment(tmp_path / "env")
    library = fake_home(home)
    fake_java(home / "bin", *fits(home))
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "env"))
    only_java_on_path(tmp_path / "there is no java")
    assert _jvm.find_jvm().library == library


def test_a_home_whose_library_is_elsewhere(tmp_path):
    """Homebrew: JAVA_HOME=/opt/homebrew/opt/openjdk, the JDK itself is four levels down."""
    if os.name == "nt":
        pytest.skip("a home must have a java.exe, which this test cannot make")
    library = fake_home(tmp_path / "opt" / "libexec" / "openjdk.jdk" / "Contents" / "Home")
    fake_java(tmp_path / "opt" / "bin", *fits(library.parent.parent.parent))
    jvm, why = _jvm._probe(tmp_path / "opt")
    assert why == "" and jvm.library == library


@pytest.mark.skipif(os.name == "nt", reason="needs a shell script")
def test_output_of_java_that_cannot_be_decoded_does_no_harm(only_java_on_path, tmp_path):
    """A user name with an umlaut, where Java and Python do not agree on the encoding."""
    library = fake_home(tmp_path / "jdk")
    launcher = fake_java(tmp_path / "bin", *fits(tmp_path / "jdk"), "user.name = M@ller")
    launcher.write_bytes(launcher.read_bytes().replace(b"M@ller", b"M\xfcller"))
    only_java_on_path(launcher)
    assert _jvm.find_jvm().library == library


def test_an_extra_classpath_of_one_is_not_read_letter_by_letter(monkeypatch):
    monkeypatch.setattr(_jvm, "_started", False)
    monkeypatch.setitem(_jvm._config, "extra_classpath", [])
    for given in ("extra.jar", Path("extra.jar"), ["extra.jar"]):
        st.configure(extra_classpath=given)
        assert [str(x) for x in _jvm._config["extra_classpath"]] == ["extra.jar"]


# -------------------------------------------------------------------- needs a JVM

def test_start_is_idempotent_and_finds_a_jvm():
    st.start()
    st.start()
    assert st.is_started()
    chosen = st.jvm()
    assert chosen.version >= _jvm.MINIMUM_JAVA_VERSION
    assert chosen.arch == _jvm.interpreter_arch()
    assert chosen.library.is_file()


def test_the_java_of_this_process_is_found_through_a_launcher_outside_its_home(
        only_java_on_path, tmp_path):
    """The same with a real java, which says itself where it lives."""
    st.start()
    real = st.jvm().home / "bin" / ("java.exe" if os.name == "nt" else "java")
    if os.name == "nt":
        launcher = tmp_path / "java.bat"
        launcher.write_text(f'@"{real}" %*\n')
    else:
        launcher = tmp_path / "java"
        launcher.write_text(f'#!/bin/sh\nexec "{real}" "$@"\n')
        launcher.chmod(0o755)
    only_java_on_path(launcher)
    assert _jvm.find_jvm().library.samefile(st.jvm().library)


CTRL_C = """
import os, signal, sys, time
def handler(number, frame):
    print("mine", flush=True)
signal.signal(signal.SIGINT, {handler})
import splitstree as st
st.start()
os.kill(os.getpid(), signal.SIGINT)
time.sleep(3)
print(len(st.datasets.load("primates")), "taxa, still running", flush=True)
"""


@pytest.mark.skipif(os.name == "nt", reason="os.kill(SIGINT) ends a process on Windows")
@pytest.mark.parametrize("handler,printed,code", [
    ("handler", ["mine", "12 taxa, still running"], 0),
    ("signal.default_int_handler", [], 130),
])
def test_a_program_that_handles_ctrl_c_itself_keeps_doing_so(handler, printed, code):
    """R is such a program: reticulate installs a handler, and with the JVM's in its place,
    Ctrl-C ended the whole R session. In a plain Python script, Ctrl-C ends the process."""
    r = subprocess.run([sys.executable, "-c", CTRL_C.format(handler=handler)],
                       capture_output=True, text=True, timeout=120)
    assert (r.stdout.splitlines(), r.returncode) == (printed, code), r.stderr


def test_configure_after_start_raises_rather_than_being_ignored():
    st.start()
    with pytest.raises(st.AlreadyStartedError):
        st.configure(heap="16G")


def test_splitstree_version_is_readable():
    assert isinstance(st.splitstree_version(), str)


def test_the_algorithms_are_reachable_and_give_the_known_answer():
    """The five-taxon fixture from the spike, whose answer is known independently."""
    st.start()
    from java.util import Arrays
    from jloda.util.progress import ProgressSilent
    from splitstree6.algorithms.distances.distances2splits import NeighborNet
    from splitstree6.data import DistancesBlock, SplitsBlock, TaxaBlock
    import numpy as np

    taxa = TaxaBlock()
    taxa.addTaxaByNames(Arrays.asList(["a", "b", "c", "d", "e"]))
    d = np.array([[0, 2, 5, 6, 6], [2, 0, 5, 6, 6], [5, 5, 0, 3, 3],
                  [6, 6, 3, 0, 2], [6, 6, 3, 2, 0]], dtype=np.float64)
    dist = DistancesBlock()
    dist.setNtax(5)
    dist.set(d)

    splits = SplitsBlock()
    NeighborNet().compute(ProgressSilent(), taxa, dist, splits)
    assert int(splits.getNsplits()) == 7
    assert round(float(splits.getFit()), 1) == 100.0


# ------------------------------------------------------- quiet and capture

def test_quiet_is_on_by_default():
    """Decided 2026-08-18: a library should not print progress chatter, and Java users
    do not see this output either unless they open the message window."""
    from splitstree import _jvm
    assert _jvm._config["quiet"] is True


def test_java_stderr_is_captured_not_discarded(capfd):
    """The Python equivalent of opening the message window."""
    st.start()
    st.clear_java_messages()
    from java.lang import System as JSystem
    JSystem.err.println("a message from Java")

    out, err = capfd.readouterr()
    assert "a message from Java" not in err          # not on the console
    assert "a message from Java" in st.java_messages()  # but not lost either


def test_java_messages_can_be_cleared():
    st.start()
    from java.lang import System as JSystem
    JSystem.err.println("transient")
    assert st.java_messages(clear=True)
    assert st.java_messages() == ""


def test_algorithm_chatter_is_captured():
    """The real case: NeighborNet writes three lines unless progress is silent."""
    import numpy as np
    from jloda.util.progress import ProgressPercentage
    from splitstree6.algorithms.distances.distances2splits import NeighborNet
    from splitstree6.data import SplitsBlock

    st.start()
    st.clear_java_messages()
    a = np.array([[0., 2., 5., 6., 6.], [2., 0., 5., 6., 6.], [5., 5., 0., 3., 3.],
                  [6., 6., 3., 0., 2.], [6., 6., 3., 2., 0.]])
    d = st.Distances(a, list("abcde"))
    NeighborNet().compute(ProgressPercentage(), d.taxa._block, d._block, SplitsBlock())
    assert "NNet algorithm" in st.java_messages()


@pytest.mark.skipif(os.name == "nt", reason="realpath on Windows turns the POSIX path into C:\\...")
def test_apple_python_is_refused_before_the_jvm_can_crash_it(monkeypatch):
    """Measured 2026-11-28: Xcode's /usr/bin/python3 dies with SIGBUS when a JVM starts."""
    import sys
    from splitstree import _jvm
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(sys, "executable", "/Applications/Xcode.app/Contents/Developer/"
                        "Library/Frameworks/Python3.framework/Versions/3.9/bin/python3")
    monkeypatch.delenv("SPLITSTREE_ALLOW_APPLE_PYTHON", raising=False)
    with pytest.raises(st.SplitsTreeError, match="Apple's own Python"):
        _jvm._refuse_apple_python()
    monkeypatch.setenv("SPLITSTREE_ALLOW_APPLE_PYTHON", "1")
    _jvm._refuse_apple_python()                    # the override lets it through


def test_macos_jvm_discovery_filters_by_architecture(monkeypatch):
    """java_home -a does not filter on macOS 26; the plist from java_home -X is used."""
    import plistlib
    import subprocess
    from splitstree import _jvm
    entries = [{"JVMArch": "arm64", "JVMVersion": "23", "JVMHomePath": "/jdk/arm23"},
               {"JVMArch": "x86_64", "JVMVersion": "22.0.1", "JVMHomePath": "/jdk/x86-22"},
               {"JVMArch": "x86_64", "JVMVersion": "17.0.2", "JVMHomePath": "/jdk/x86-17"},
               {"JVMArch": "x86_64", "JVMVersion": "1.8.0_131", "JVMHomePath": "/jdk/x86-8"}]

    class Done:
        stdout = plistlib.dumps(entries)

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Done())
    monkeypatch.setattr(_jvm, "interpreter_arch", lambda: "x86_64")
    found = [Path(p) for _, p in _jvm._macos_installed_jvms()]
    assert found == [Path("/jdk/x86-22"), Path("/jdk/x86-17")]
