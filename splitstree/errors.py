"""Exception types for splitstree."""


class SplitsTreeError(Exception):
    """Base class for every error this package raises deliberately."""


class JvmNotFoundError(SplitsTreeError):
    """No Java runtime was found that this package can use.

    Carries the full search report, because the search order and the reason each
    candidate was rejected is exactly what the user needs in order to fix it.
    """

    def __init__(self, message: str, report: str = ""):
        super().__init__(message if not report else f"{message}\n\n{report}")
        self.report = report


class JarsNotFoundError(SplitsTreeError):
    """The bundled SplitsTree jars are missing."""


class AlreadyStartedError(SplitsTreeError):
    """configure() was called after the JVM had already been started.

    A process gets one JVM, once: JPype cannot restart or reconfigure it. Raised
    rather than ignored, because silently discarding a heap size is worse.
    """
