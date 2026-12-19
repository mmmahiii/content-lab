"""Overlap the first composition bundle build with planning. No browser or API calls."""

from __future__ import annotations

import os
import subprocess
import threading

from content_lab_factory.render import designed


def _prepare() -> None:
    node = designed.node_binary()
    if not node:
        return
    try:
        # The renderer rechecks the source hash at render time, including after a
        # failed warm-up. No temporary job data or server needed at this stage.
        subprocess.run(
            [node, str(designed.RENDERER), "--prepare"],
            cwd=designed.RENDERER.parent.parent,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=180,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return


class BundleWarmup:
    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def start(self) -> None:
        if os.environ.get("CONTENT_LAB_DESIGNED") == "0" or not designed.available():
            return
        with self._lock:
            if self._thread is None:
                self._thread = threading.Thread(target=_prepare, name="bundle", daemon=True)
                self._thread.start()

    def wait(self) -> None:
        with self._lock:
            thread = self._thread
        if thread is not None:
            thread.join()
