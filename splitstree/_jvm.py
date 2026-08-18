"""Finding a usable Java runtime, and starting it exactly once.

JPype loads a JVM *into this process*, which has two consequences that shape
everything here:

1. **A process gets one JVM, once.**  It cannot be restarted or reconfigured, so
   :func:`configure` must be called before the first use and raises afterwards
   rather than silently discarding the request.

2. **The JVM's architecture must match the interpreter's.**  This is not a
   theoretical caveat.  On the machine this package was developed on, ``python3``
   is arm64 while the ``java`` on ``PATH`` is an x86_64 GraalVM, so the machine's
   default JVM cannot be used at all.  Every candidate is therefore checked for
   architecture as well as version, *before* we try to load it - a mismatch
   surfaces from JPype as an opaque ``OSError`` otherwise.

The error raised when nothing suitable is found is the most important message in
this package: it is the first thing most users will see go wrong.  It reports
every place that was looked, what was found there, and why each candidate was
rejected.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .errors import AlreadyStartedError, JarsNotFoundError, JvmNotFoundError

MINIMUM_JAVA_VERSION = 17

_started = False
_chosen: "Jvm | None" = None
_config: dict = {
    "heap": None,
    "threads": None,
    "jvm_path": None,
    "jars": None,
    "extra_classpath": [],
    "quiet": True,
}

_captured = None        # java.io.ByteArrayOutputStream holding Java's stderr while quiet
_capture_stream = None  # the PrintStream we installed, so we can tell if it was replaced


# --------------------------------------------------------------------------- arch


def _canonical_arch(name: str) -> str:
    """Map the many spellings of an architecture onto one token.

    Python says arm64/aarch64/x86_64/AMD64 depending on platform; Java says
    aarch64/x86_64/amd64/x86.  Comparing them raw gives false mismatches.
    """
    n = name.strip().lower()
    if n in ("arm64", "aarch64"):
        return "arm64"
    if n in ("x86_64", "amd64", "x64"):
        return "x86_64"
    if n in ("x86", "i386", "i486", "i586", "i686"):
        return "x86"
    return n


def interpreter_arch() -> str:
    return _canonical_arch(platform.machine())


# --------------------------------------------------------------------------- probing


@dataclass
class Jvm:
    home: Path
    version: int
    arch: str
    library: Path

    def __str__(self) -> str:
        return f"{self.home} (Java {self.version}, {self.arch})"


def _library_for(home: Path) -> Path | None:
    """Locate libjvm inside a Java home, for JPype's ``jvmpath``."""
    candidates = [
        home / "lib" / "server" / "libjvm.dylib",      # macOS, modern layout
        home / "lib" / "server" / "libjvm.so",         # Linux
        home / "bin" / "server" / "jvm.dll",           # Windows
        home / "jre" / "lib" / "server" / "libjvm.dylib",
        home / "jre" / "lib" / "server" / "libjvm.so",
        home / "jre" / "bin" / "server" / "jvm.dll",
    ]
    for c in candidates:
        if c.is_file():
            return c
    # last resort: a search, for layouts we have not met
    for pattern in ("libjvm.dylib", "libjvm.so", "jvm.dll"):
        found = next(iter(sorted(home.rglob(pattern))), None)
        if found is not None:
            return found
    return None


def _probe(home: Path) -> tuple[Jvm | None, str]:
    """Inspect a Java home. Returns (jvm, reason-it-was-rejected)."""
    if not home.is_dir():
        return None, "no such directory"
    launcher = home / "bin" / ("java.exe" if os.name == "nt" else "java")
    if not launcher.is_file():
        return None, f"no {launcher.relative_to(home)} inside"

    # -XshowSettings:properties is the only reliable way to learn the version and
    # architecture without loading the library into this process, which is the very
    # thing we are trying to avoid doing blindly.
    try:
        out = subprocess.run(
            [str(launcher), "-XshowSettings:properties", "-version"],
            capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as ex:
        return None, f"could not run it ({type(ex).__name__})"

    props = {}
    for line in (out.stderr + out.stdout).splitlines():
        if "=" in line:
            k, _, v = line.partition("=")
            props[k.strip()] = v.strip()

    raw_version = props.get("java.version", "")
    try:
        major = int(raw_version.split(".")[0].split("-")[0])
        if major == 1:                                   # 1.8.0_xxx style
            major = int(raw_version.split(".")[1])
    except (ValueError, IndexError):
        return None, f"could not parse java.version {raw_version!r}"

    arch = _canonical_arch(props.get("os.arch", "?"))
    if major < MINIMUM_JAVA_VERSION:
        return None, f"Java {major}, need {MINIMUM_JAVA_VERSION} or later"
    if arch != interpreter_arch():
        return None, (f"{arch}, but this Python is {interpreter_arch()} "
                      f"(the JVM is loaded into this process, so they must match)")

    library = _library_for(home)
    if library is None:
        return None, f"Java {major}, {arch}, but no libjvm found inside"
    return Jvm(home=home, version=major, arch=arch, library=library), ""


def _candidates() -> list[tuple[str, Path | None]]:
    """Where to look, in order, with the name of each source for the report."""
    found: list[tuple[str, Path | None]] = []

    cfg = _config["jvm_path"]
    found.append(("splitstree.configure(jvm_path=...)", Path(cfg) if cfg else None))

    for var in ("SPLITSTREE_JAVA_HOME", "JAVA_HOME"):
        value = os.environ.get(var)
        found.append((f"${var}", Path(value) if value else None))

    launcher = shutil.which("java")
    # <home>/bin/java -> <home>
    found.append(("java on PATH", Path(launcher).resolve().parent.parent if launcher else None))

    if sys.platform == "darwin":
        try:
            out = subprocess.run(["/usr/libexec/java_home", "-v", str(MINIMUM_JAVA_VERSION) + "+",
                                  "-a", interpreter_arch()],
                                 capture_output=True, text=True, timeout=30)
            home = out.stdout.strip()
            found.append(("/usr/libexec/java_home", Path(home) if home else None))
        except (OSError, subprocess.SubprocessError):
            found.append(("/usr/libexec/java_home", None))

    return found


def find_jvm() -> Jvm:
    """Return the first usable JVM, or raise with a report of everything tried."""
    lines = []
    for source, home in _candidates():
        if home is None:
            lines.append(f"  {source:<38} not set")
            continue
        jvm, why = _probe(home)
        if jvm is not None:
            return jvm
        lines.append(f"  {source:<38} {home}")
        lines.append(f"  {'':<38}   rejected: {why}")

    report = "Looked in this order:\n" + "\n".join(lines) + "\n\n" + _how_to_fix()
    raise JvmNotFoundError(
        f"No usable Java runtime found. splitstree needs a Java {MINIMUM_JAVA_VERSION}+ runtime "
        f"whose architecture matches this Python interpreter ({interpreter_arch()}).",
        report,
    )


def _how_to_fix() -> str:
    common = ("Install a matching JDK and point JAVA_HOME at it. The easiest route, "
              "if you use conda:\n    conda install -c conda-forge openjdk\n")
    if sys.platform == "darwin":
        return common + ("\nOn macOS, with a JDK already installed:\n"
                         f'    export JAVA_HOME=$(/usr/libexec/java_home -v {MINIMUM_JAVA_VERSION}+ '
                         f'-a {interpreter_arch()})\n')
    if sys.platform.startswith("win"):
        return common + ('\nOn Windows:\n    setx JAVA_HOME "C:\\Program Files\\Java\\jdk-17"\n'
                         "(then open a new terminal, and note that a path with spaces is fine)\n")
    return common + ("\nOn Linux:\n    sudo apt install openjdk-17-jdk    # or your distribution's equivalent\n"
                     "    export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64\n")


# --------------------------------------------------------------------------- jars


def find_jars() -> list[Path]:
    """Locate the SplitsTree jars: configured, then env, then bundled in the wheel."""
    tried = []

    configured = _config["jars"]
    if configured:
        p = Path(configured)
        tried.append(f"  splitstree.configure(jars=...)   {p}")
        jars = sorted(p.glob("*.jar"))
        if jars:
            return jars

    env = os.environ.get("SPLITSTREE_JARS")
    if env:
        p = Path(env)
        tried.append(f"  $SPLITSTREE_JARS                 {p}")
        jars = sorted(p.glob("*.jar"))
        if jars:
            return jars

    bundled = Path(__file__).resolve().parent / "jars"
    tried.append(f"  bundled with the package         {bundled}")
    jars = sorted(bundled.glob("*.jar"))
    if jars:
        return jars

    raise JarsNotFoundError(
        "No SplitsTree jars found.\n\nLooked in:\n" + "\n".join(tried) +
        "\n\nIn a release these are bundled inside the package. Working from a checkout, "
        "build SplitsTree and run:\n    python tools/sync_jars.py /path/to/splitstree6\n"
        "or point $SPLITSTREE_JARS at a directory containing them."
    )


# --------------------------------------------------------------------------- lifecycle


def configure(*, heap: str | None = None, threads: int | None = None,
              jvm_path: str | os.PathLike | None = None,
              jars: str | os.PathLike | None = None,
              extra_classpath: list | None = None,
              quiet: bool | None = None) -> None:
    """Set JVM options. Must be called before the first use of any algorithm.

    :param heap: maximum heap, e.g. ``"8G"`` (JVM ``-Xmx``)
    :param threads: how many cores SplitsTree may use
    :param jvm_path: a specific Java home to use, skipping the search
    :param jars: directory holding the SplitsTree jars
    :param extra_classpath: further jars or directories to put on the classpath
    :param quiet: capture Java's stderr rather than printing it (default True);
        see :func:`java_messages`
    :raises AlreadyStartedError: if the JVM is already running
    """
    if _started:
        raise AlreadyStartedError(
            "The JVM is already running, and a process gets only one. "
            "Call splitstree.configure(...) before the first algorithm call."
        )
    for key, value in (("heap", heap), ("threads", threads), ("jvm_path", jvm_path),
                       ("jars", jars), ("quiet", quiet)):
        if value is not None:
            _config[key] = value
    if extra_classpath:
        _config["extra_classpath"] = list(extra_classpath)


def start() -> None:
    """Start the JVM if it is not already running. Idempotent, and called for you."""
    global _started, _chosen
    if _started:
        return

    import jpype  # imported here so that `import splitstree` stays cheap
    import jpype.imports  # installs the import hook, so `from splitstree6.data import ...` works

    jvm = find_jvm()
    jars = find_jars()

    args = []
    if _config["heap"]:
        args.append(f"-Xmx{_config['heap']}")

    # A list, not a joined string: JPype uses the right separator per platform, which
    # is ';' on Windows and ':' elsewhere. Joining it ourselves is a classic bug.
    classpath = [str(j) for j in jars] + [str(p) for p in _config["extra_classpath"]]

    jpype.startJVM(str(jvm.library), *args, classpath=classpath, convertStrings=False)
    _started = True
    _chosen = jvm

    if _config["threads"]:
        from jloda.util import ProgramExecutorService
        ProgramExecutorService.setNumberOfCoresToUse(int(_config["threads"]))

    if _config["quiet"]:
        silence_java_stderr()


def silence_java_stderr() -> None:
    """Capture Java's ``System.err`` instead of letting it print. On by default.

    Algorithms write progress lines there (``NNet algorithm: ActiveSet taxa: 5 ...``),
    and on a machine whose JavaFX natives do not match the JVM there is a page of
    harmless ``UnsatisfiedLinkError`` as well. That is right for a command-line tool
    and wrong for a library.

    Captured rather than discarded, so nothing is actually lost: :func:`java_messages`
    returns it, which is the equivalent of opening the message window in the SplitsTree
    application. Java users do not see this output either unless they go looking.

    Exceptions are unaffected either way: JPype turns a thrown Java exception into a
    Python one, it does not read stderr. What capture *does* affect is a stack trace
    that Java prints rather than throws (jloda's ``Basic.caught``) - which now shows up
    in :func:`java_messages` rather than on the console.
    """
    global _captured, _capture_stream
    from java.io import ByteArrayOutputStream, PrintStream
    from java.lang import System
    _captured = ByteArrayOutputStream()
    _capture_stream = PrintStream(_captured, True)
    System.setErr(_capture_stream)


MAX_CAPTURED = 1 << 20


def java_messages(*, clear: bool = False) -> str:
    """Whatever Java has written to stderr since the JVM started.

    Empty unless ``quiet`` is on, which it is by default. The buffer is reset once it
    passes 1 MB, so a long session cannot grow without bound; anything that chatty is
    better read with ``configure(quiet=False)``.
    """
    global _captured
    if _captured is None:
        return ""
    _reinstall_capture()
    text = str(_captured.toString("UTF-8"))
    if clear or _captured.size() > MAX_CAPTURED:
        _captured.reset()
    return text


def clear_java_messages() -> None:
    if _captured is not None:
        _reinstall_capture()
        _captured.reset()


def _reinstall_capture() -> None:
    """Put our stream back if something replaced System.err.

    SplitsTree legitimately swaps System.err in places - Basic.hideSystemErr() around a
    noisy third-party call, for instance - and a swap that is not restored leaves capture
    pointing at a stream nobody reads. Observed after running the whole algorithm
    catalogue in sequence, though not reproducible from any single algorithm, so rather
    than depend on finding the culprit this simply re-installs. Anything written while
    someone else owned the stream is gone; nothing after this call is.
    """
    if _capture_stream is None:
        return
    from java.lang import System
    if not System.err.equals(_capture_stream):
        System.setErr(_capture_stream)


def is_started() -> bool:
    return _started


def jvm() -> "Jvm | None":
    """The JVM that was chosen, once started. Useful in bug reports."""
    return _chosen
