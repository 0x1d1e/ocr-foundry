"""OCR Foundry - synthetic OCR training data, distributed as `khocr-gen`."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("khocr-gen")
except PackageNotFoundError:
    __version__ = "0.0.0"
