"""OCR Foundry - synthetic OCR training data generator."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("ocr-foundry")
except PackageNotFoundError:
    __version__ = "0.2.2"
