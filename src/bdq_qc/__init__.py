"""Framework for Python implementations of TDWG BDQ tests."""

from importlib.metadata import PackageNotFoundError, version

from bdq_qc.baseline import BDQ_BASELINE

try:
    __version__ = version("py-bdq-qc")
except PackageNotFoundError:  # running from a source tree that is not installed
    __version__ = "0+unknown"

__all__ = ["BDQ_BASELINE", "__version__"]
