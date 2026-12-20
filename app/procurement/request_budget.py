"""Application-level accounting for outbound model request attempts."""

import json
import os
import threading
from contextlib import contextmanager
from pathlib import Path

_path_locks = {}
_path_locks_guard = threading.Lock()


class RequestBudgetExceeded(RuntimeError):
    def __init__(self, attempted, limit):
        super().__init__(f"API request budget exhausted ({attempted}/{limit}).")
        self.attempted = attempted
        self.limit = limit


@contextmanager
def _file_lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    key = str(path.resolve())
    with _path_locks_guard:
        lock = _path_locks.setdefault(key, threading.RLock())
    with lock, path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


class RequestBudget:
    """Reserve durable request attempts before network dispatch."""

    def __init__(self, limit, state_path=None, initial_attempts=0):
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
            raise ValueError("Request budget must be a nonnegative integer.")
        if (
            not isinstance(initial_attempts, int)
            or isinstance(initial_attempts, bool)
            or initial_attempts < 0
        ):
            raise ValueError("Initial request attempts must be a nonnegative integer.")
        self.limit = limit
        self.state_path = Path(state_path) if state_path else None
        self._lock = threading.RLock()
        self._attempted = initial_attempts
        if self.state_path and self.state_path.exists():
            state = self._read_state()
            if self.limit > state["limit"]:
                raise ValueError(
                    "Cannot increase a persisted request budget; start a new quota window state."
                )
            self._attempted = state["attempted"]
            if self._attempted > self.limit:
                raise ValueError(
                    "Persisted request attempts already exceed the configured budget."
                )
        elif self._attempted > self.limit:
            raise ValueError("Initial request attempts exceed the configured budget.")

    def _read_state(self):
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
            attempted = state["attempted"]
            limit = state["limit"]
            if (
                state.get("version") != 1
                or not isinstance(attempted, int)
                or isinstance(attempted, bool)
                or attempted < 0
                or not isinstance(limit, int)
                or isinstance(limit, bool)
                or limit < 0
            ):
                raise ValueError
            return {"attempted": attempted, "limit": limit}
        except (OSError, KeyError, TypeError, json.JSONDecodeError, ValueError) as exc:
            raise ValueError("Invalid persisted API request budget state.") from exc

    def _read_count(self):
        return self._read_state()["attempted"]

    def _write_count(self, attempted):
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.state_path.with_name(
            self.state_path.name + f".{os.getpid()}.{threading.get_ident()}.tmp"
        )
        try:
            with temporary.open("w", encoding="utf-8", newline="\n") as handle:
                json.dump(
                    {"version": 1, "attempted": attempted, "limit": self.limit},
                    handle,
                    sort_keys=True,
                )
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.state_path)
        finally:
            if temporary.exists():
                temporary.unlink()

    def reserve_attempt(self):
        with self._lock:
            if self.state_path:
                lock_path = self.state_path.with_name(
                    self.state_path.name + ".lock"
                )
                with _file_lock(lock_path):
                    if self.state_path.exists():
                        state = self._read_state()
                        if self.limit > state["limit"]:
                            raise ValueError(
                                "Cannot increase a persisted request budget; "
                                "start a new quota window state."
                            )
                        attempted = state["attempted"]
                    else:
                        attempted = self._attempted
                    if attempted >= self.limit:
                        raise RequestBudgetExceeded(attempted, self.limit)
                    attempted += 1
                    self._write_count(attempted)
                    self._attempted = attempted
                    return attempted

            if self._attempted >= self.limit:
                raise RequestBudgetExceeded(self._attempted, self.limit)
            self._attempted += 1
            return self._attempted

    @property
    def attempted(self):
        with self._lock:
            if self.state_path and self.state_path.exists():
                lock_path = self.state_path.with_name(
                    self.state_path.name + ".lock"
                )
                with _file_lock(lock_path):
                    self._attempted = self._read_count()
            return self._attempted


_budget_cache = {}
_budget_cache_lock = threading.Lock()


def configured_request_budget():
    raw_limit = os.getenv("LLM_REQUEST_BUDGET")
    if raw_limit is None or not raw_limit.strip():
        if os.getenv("LLM_REQUEST_BUDGET_FILE"):
            raise ValueError(
                "LLM_REQUEST_BUDGET_FILE requires LLM_REQUEST_BUDGET."
            )
        return None
    try:
        limit = int(raw_limit)
    except ValueError as exc:
        raise ValueError("LLM_REQUEST_BUDGET must be a nonnegative integer.") from exc
    raw_initial = os.getenv("LLM_REQUEST_BUDGET_INITIAL_USED", "0")
    try:
        initial_attempts = int(raw_initial)
    except ValueError as exc:
        raise ValueError(
            "LLM_REQUEST_BUDGET_INITIAL_USED must be a nonnegative integer."
        ) from exc
    raw_path = os.getenv("LLM_REQUEST_BUDGET_FILE")
    state_path = str(Path(raw_path).resolve()) if raw_path else None
    key = (limit, state_path, initial_attempts)
    with _budget_cache_lock:
        if key not in _budget_cache:
            _budget_cache[key] = RequestBudget(
                limit, state_path, initial_attempts
            )
        return _budget_cache[key]
