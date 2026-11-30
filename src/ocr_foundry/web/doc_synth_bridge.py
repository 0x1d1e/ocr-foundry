"""Lazy lifecycle management and HTTP proxy bridge for the Node Doc-Synth worker."""

from __future__ import annotations

import collections
import json
import os
import queue
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


class DocSynthUnavailableError(RuntimeError):
    """Raised when the optional Node/Playwright Doc-Synth runtime is unavailable."""

    def __init__(self, message: str, capabilities: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.capabilities = capabilities or {}


def resolve_doc_synth_dir(
    explicit_dir: str | Path | None = None,
    *,
    repo_root: Path | None = None,
) -> Path | None:
    """Locate the ``web/`` directory containing ``doc_synth_worker.ts``."""
    if explicit_dir is not None:
        candidate = Path(explicit_dir).expanduser().resolve()
        return candidate if candidate.is_dir() else None

    search_roots: list[Path] = [Path.cwd() / "web"]
    if repo_root is not None:
        search_roots.append(repo_root / "web")
    package_repo_guess = Path(__file__).resolve().parents[3] / "web"
    search_roots.append(package_repo_guess)

    for candidate in search_roots:
        resolved = candidate.resolve()
        if (resolved / "doc_synth_worker.ts").is_file():
            return resolved
    for candidate in search_roots:
        resolved = candidate.resolve()
        if resolved.is_dir() and (resolved / "package.json").is_file():
            return resolved
    return None


def find_chromium_executable() -> Path | None:
    """Locate a Chromium binary compatible with Playwright."""
    candidates: list[str] = []
    env_path = os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH")
    if env_path:
        candidates.append(env_path)
    candidates.extend(
        [
            "/ms-playwright/chrome-headless-shell-linux64/chrome-headless-shell",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
            "/usr/bin/google-chrome",
        ]
    )
    for raw in candidates:
        p = Path(raw)
        if p.is_file():
            return p

    cache_roots = [
        Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "")),
        Path.home() / ".cache" / "ms-playwright",
    ]
    for root in cache_roots:
        if not str(root) or not root.is_dir():
            continue
        for pattern in (
            "chromium_headless_shell-*/chrome-headless-shell-*/chrome-headless-shell",
            "chromium_headless_shell-*/chrome-linux/headless_shell",
            "chromium-*/chrome-linux*/chrome",
        ):
            matches = sorted(root.glob(pattern), reverse=True)
            for match in matches:
                if match.is_file():
                    return match
    return None


def _find_tsx_command(doc_synth_dir: Path, worker_script: Path) -> list[str] | None:
    """Resolve the command list to execute ``doc_synth_worker.ts``."""
    local_tsx_bin = doc_synth_dir / "node_modules" / ".bin" / "tsx"
    if local_tsx_bin.is_file():
        return [str(local_tsx_bin), str(worker_script)]

    local_tsx_cli = doc_synth_dir / "node_modules" / "tsx" / "dist" / "cli.mjs"
    node_bin = shutil.which("node")
    if node_bin and local_tsx_cli.is_file():
        return [node_bin, str(local_tsx_cli), str(worker_script)]

    global_tsx = shutil.which("tsx")
    if global_tsx:
        return [global_tsx, str(worker_script)]
    return None


class DocSynthBridge:
    """Lazily spawns and proxies requests to ``doc_synth_worker.ts``."""

    def __init__(
        self,
        workspace: Path,
        doc_synth_dir: Path | None = None,
        *,
        repo_root: Path | None = None,
        startup_timeout: float = 30.0,
        request_timeout: float = 180.0,
    ) -> None:
        self.workspace = Path(workspace).resolve()
        self.repo_root = repo_root.resolve() if repo_root else None
        self._explicit_dir = Path(doc_synth_dir).resolve() if doc_synth_dir else None
        self._startup_timeout = float(startup_timeout)
        self._request_timeout = float(request_timeout)

        self._lock = threading.Lock()
        self._process: subprocess.Popen[str] | None = None
        self._worker_url: str | None = None
        self._stderr_tail: collections.deque[str] = collections.deque(maxlen=50)

    def _resolved_dir(self) -> Path | None:
        return resolve_doc_synth_dir(self._explicit_dir, repo_root=self.repo_root)

    def _is_running_unlocked(self) -> bool:
        return (
            self._process is not None
            and self._process.poll() is None
            and self._worker_url is not None
        )

    def probe_capabilities(self) -> dict[str, Any]:
        """Inspect Node, npm dependencies, worker script, and Chromium availability."""
        doc_dir = self._resolved_dir()
        node_found = shutil.which("node") is not None
        worker_present = bool(doc_dir and (doc_dir / "doc_synth_worker.ts").is_file())
        deps_installed = bool(doc_dir and (doc_dir / "node_modules").is_dir() and worker_present)
        chromium_found = find_chromium_executable() is not None

        if doc_dir is None:
            reason = "doc_synth_dir not found (pass --doc-synth-dir to point at web/)"
        elif not worker_present:
            reason = f"doc_synth_worker.ts not found in {doc_dir}"
        elif not node_found:
            reason = "Node.js binary ('node') not found on PATH"
        elif not deps_installed:
            reason = f"Node dependencies not installed in {doc_dir} (run npm install in web/)"
        elif not chromium_found:
            reason = "Playwright Chromium executable not found"
        else:
            reason = "ok"

        available = bool(
            doc_dir and worker_present and node_found and deps_installed and chromium_found
        )
        with self._lock:
            worker_running = self._is_running_unlocked()

        return {
            "available": available,
            "reason": reason,
            "node_found": node_found,
            "deps_installed": deps_installed,
            "chromium_found": chromium_found,
            "doc_synth_dir": str(doc_dir) if doc_dir else None,
            "worker_running": worker_running,
        }

    def ensure_started(self) -> str:
        """Return the running worker base URL, starting the worker lazily if needed."""
        with self._lock:
            if self._is_running_unlocked() and self._worker_url is not None:
                return self._worker_url

        caps = self.probe_capabilities()
        if not caps["available"]:
            raise DocSynthUnavailableError(caps["reason"], caps)

        doc_dir = Path(caps["doc_synth_dir"])
        worker_script = doc_dir / "doc_synth_worker.ts"
        base_cmd = _find_tsx_command(doc_dir, worker_script)
        if base_cmd is None:
            caps["available"] = False
            caps["deps_installed"] = False
            caps["reason"] = f"tsx runner not found in {doc_dir}/node_modules or PATH"
            raise DocSynthUnavailableError(caps["reason"], caps)

        with self._lock:
            if self._is_running_unlocked() and self._worker_url is not None:
                return self._worker_url

            self._cleanup_process_unlocked()
            self._stderr_tail.clear()
            self.workspace.mkdir(parents=True, exist_ok=True)

            cmd = [
                *base_cmd,
                "--port",
                "0",
                "--workspace",
                str(self.workspace),
            ]
            try:
                proc = subprocess.Popen(
                    cmd,
                    cwd=str(doc_dir),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                )
            except OSError as exc:
                raise DocSynthUnavailableError(
                    f"Failed to launch doc_synth_worker.ts: {exc}", caps
                ) from exc

            self._process = proc
            line_queue: queue.Queue[str | None] = queue.Queue()

            def _drain_stderr() -> None:
                if proc.stderr is None:
                    return
                try:
                    for line in proc.stderr:
                        self._stderr_tail.append(line.rstrip())
                except Exception:
                    pass

            def _read_stdout() -> None:
                if proc.stdout is None:
                    line_queue.put(None)
                    return
                try:
                    for line in proc.stdout:
                        line_queue.put(line)
                except Exception:
                    pass
                finally:
                    line_queue.put(None)

            threading.Thread(target=_drain_stderr, daemon=True, name="doc-synth-stderr").start()
            threading.Thread(target=_read_stdout, daemon=True, name="doc-synth-stdout").start()

            ready_url: str | None = None
            import time

            deadline = time.monotonic() + self._startup_timeout
            while time.monotonic() < deadline:
                remaining = max(0.05, deadline - time.monotonic())
                try:
                    raw_line = line_queue.get(timeout=remaining)
                except queue.Empty:
                    break
                if raw_line is None:
                    break
                stripped = raw_line.strip()
                if not stripped:
                    continue
                try:
                    msg = json.loads(stripped)
                except json.JSONDecodeError:
                    continue
                if (
                    isinstance(msg, dict)
                    and msg.get("ready") is True
                    and isinstance(msg.get("url"), str)
                ):
                    ready_url = msg["url"].rstrip("/")
                    break

            if ready_url is None:
                stderr_hint = " | ".join(list(self._stderr_tail)[-5:])
                self._cleanup_process_unlocked()
                caps["worker_running"] = False
                detail = f" ({stderr_hint})" if stderr_hint else ""
                raise DocSynthUnavailableError(
                    f"doc_synth_worker.ts failed to signal readiness{detail}", caps
                )

            self._worker_url = ready_url
            return ready_url

    def forward(
        self,
        method: str,
        path_and_query: str,
        *,
        body: bytes | None = None,
        content_type: str | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        """Forward an HTTP request to the Node worker and return (status, headers, body)."""
        base_url = self.ensure_started()
        target_url = f"{base_url}{path_and_query}"
        headers: dict[str, str] = {}
        if content_type:
            headers["Content-Type"] = content_type
        elif body is not None:
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(
            target_url,
            data=body if method.upper() in {"POST", "PUT", "PATCH"} else None,
            headers=headers,
            method=method.upper(),
        )
        try:
            with urllib.request.urlopen(req, timeout=self._request_timeout) as resp:
                resp_headers = {
                    k: v
                    for k, v in resp.headers.items()
                    if k.lower() in {"content-type", "cache-control"}
                }
                return int(resp.status), resp_headers, resp.read()
        except urllib.error.HTTPError as exc:
            err_headers = {
                k: v
                for k, v in exc.headers.items()
                if k.lower() in {"content-type", "cache-control"}
            }
            return int(exc.code), err_headers, exc.read()
        except (urllib.error.URLError, OSError) as exc:
            with self._lock:
                self._cleanup_process_unlocked()
            raise DocSynthUnavailableError(
                f"doc_synth_worker.ts request failed: {exc}",
                self.probe_capabilities(),
            ) from exc

    def _cleanup_process_unlocked(self) -> None:
        proc = self._process
        self._process = None
        self._worker_url = None
        if proc is None:
            return
        try:
            if proc.stdin is not None and not proc.stdin.closed:
                proc.stdin.close()
        except Exception:
            pass
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=3.0)
            except Exception:
                try:
                    proc.kill()
                    proc.wait(timeout=2.0)
                except Exception:
                    pass

    def shutdown(self) -> None:
        """Terminate the managed Node worker cleanly if running."""
        with self._lock:
            self._cleanup_process_unlocked()
