"""OCR Foundry Studio web backend (stdlib HTTP server + Foundry API + Doc-Synth bridge)."""

from __future__ import annotations

from .doc_synth_bridge import DocSynthBridge, DocSynthUnavailableError
from .foundry_api import FoundryService, PathConfinementError
from .server import FoundryWebServer, create_server, serve

__all__ = [
    "DocSynthBridge",
    "DocSynthUnavailableError",
    "FoundryService",
    "FoundryWebServer",
    "PathConfinementError",
    "create_server",
    "serve",
]
