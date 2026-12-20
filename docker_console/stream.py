"""A handle on a long-lived streamed command (``docker logs -f``, events …)."""

from __future__ import annotations

import subprocess
import threading
from typing import Callable, List, Optional


class StreamHandle:
    """Returned by :meth:`Transport.stream`. :meth:`stop` terminates the
    process and joins the reader; safe to call more than once."""

    def __init__(self) -> None:
        self._proc: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None
        self._stopped = False
        self._lock = threading.Lock()

    @property
    def running(self) -> bool:
        with self._lock:
            if self._stopped:
                return False
            proc = self._proc
        return proc is not None and proc.poll() is None

    def stop(self) -> None:
        with self._lock:
            if self._stopped:
                return
            self._stopped = True
            proc, thread = self._proc, self._thread
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=2)
            except Exception:  # noqa: BLE001
                try:
                    proc.kill()
                except Exception:  # noqa: BLE001
                    pass
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2)


def spawn_stream(argv: List[str], *,
                 on_line: Callable[[str], None],
                 on_done: Optional[Callable[[int], None]],
                 input: Optional[str],
                 dispatch: Callable[..., None]) -> StreamHandle:
    """Run ``argv``, merging stderr into stdout, and pump lines to the UI."""
    handle = StreamHandle()
    try:
        proc = subprocess.Popen(
            argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL,
            text=True, bufsize=1,
        )
    except OSError:
        handle._stopped = True  # noqa: SLF001
        if on_done is not None:
            dispatch(on_done, -1)
        return handle
    if input is not None and proc.stdin is not None:
        try:
            proc.stdin.write(input)
            proc.stdin.close()
        except Exception:  # noqa: BLE001
            pass

    def reader() -> None:
        try:
            assert proc.stdout is not None
            for raw in proc.stdout:
                if handle._stopped:  # noqa: SLF001
                    break
                dispatch(on_line, raw.rstrip("\n\r"))
        except Exception:  # noqa: BLE001
            pass
        finally:
            try:
                if proc.stdout is not None:
                    proc.stdout.close()
            except Exception:  # noqa: BLE001
                pass
            try:
                code = proc.wait(timeout=1)
            except Exception:  # noqa: BLE001
                code = proc.poll()
            if on_done is not None:
                dispatch(on_done, code if code is not None else -1)

    thread = threading.Thread(target=reader, daemon=True)
    handle._proc, handle._thread = proc, thread  # noqa: SLF001
    thread.start()
    return handle
