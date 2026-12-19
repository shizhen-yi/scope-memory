#!/usr/bin/env python3
"""Small, local-only command line boundary around memory_core.step."""

import argparse
import json
import math
import os
import re
import secrets
import sys
from pathlib import Path

try:
    import fcntl
except ImportError:  # pragma: no cover - this package targets POSIX workstations
    fcntl = None

sys.dont_write_bytecode = True
from memory_core import IDENT, OPS, empty, step, validate_state


class DuplicateKey(ValueError):
    pass


class EventInputError(ValueError):
    """Fixed diagnostics for event data. Never echo values or store paths."""


SCOPE_HINT = (
    'Invalid scope. Use [] for a global rule or one or two IDs, e.g. '
    '["client-project","weekly"]. Each ID needs 1-48 ASCII letters, digits, _ or -. '
    '中文项目请先约定固定的英文或数字代号。'
)


def _pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise DuplicateKey("duplicate JSON key")
        out[key] = value
    return out


def _integer(value):
    return int(value)


def _real(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("non-finite number")
    return number


def _read_json(stream):
    # parse_constant is intentionally rejected instead of accepting NaN or Infinity
    return json.load(
        stream,
        object_pairs_hook=_pairs,
        parse_constant=lambda value: (_ for _ in ()).throw(
            ValueError("non-finite number")
        ),
        parse_int=_integer,
        parse_float=_real,
    )


def _dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _check_event(event):
    if not isinstance(event, dict):
        raise EventInputError("Expected one JSON event object.")
    op = event.get("op")
    if isinstance(op, str) and op in OPS and op != "forget":
        scope = event.get("scope")
        if not isinstance(scope, list) or len(scope) > 2 or any(
            not isinstance(item, str) or not IDENT.fullmatch(item) for item in scope
        ):
            raise EventInputError(SCOPE_HINT)
    if op == "forget" and "scope" in event:
        raise EventInputError(
            "Forget affects every scope for a key. Use withdraw for a single scope."
        )
    try:
        step(empty(), event)
    except (ValueError, TypeError, RecursionError):
        raise EventInputError("Check id, op, key, scope and value fields.") from None


def _read_event():
    try:
        event = _read_json(sys.stdin)
    except (OSError, ValueError, TypeError, RecursionError):
        raise EventInputError("Expected one JSON event object.") from None
    _check_event(event)
    return event


def _safe_directory(raw, *, create=True):
    path = Path(raw)
    for ancestor in (path, *path.parents):
        if ancestor.is_symlink():
            raise ValueError("symlink path")
    if path.exists() and (path.is_symlink() or not path.is_dir()):
        raise ValueError("invalid directory")
    if create:
        path.mkdir(mode=0o700, parents=False, exist_ok=True)
    if path.is_symlink():
        raise ValueError("invalid directory")
    if path.stat().st_mode & 0o077:
        raise ValueError("directory is not private")
    if path.stat().st_uid != os.geteuid():
        raise ValueError("wrong directory owner")
    return path


def _check_files(directory):
    # Inspect under the store lock. Only a committing writer removes leftovers.
    pending = []
    for f in directory.iterdir():
        if f.is_symlink() or not f.is_file():
            raise ValueError("invalid file")
        st = f.stat()
        if st.st_uid != os.geteuid() or st.st_nlink != 1 or st.st_mode & 0o077:
            raise ValueError("invalid permissions")
        if f.name == "state.json":
            continue
        if not re.fullmatch(r"\.scope-memory-[0-9a-f]{32}\.tmp", f.name):
            raise ValueError("unexpected file")
        pending.append(f)
    if pending and not (directory / "state.json").exists():
        raise ValueError("unfinished initialization")
    return pending


def _read_state(path, *, required=False):
    if not required and not path.exists():
        return empty()
    with path.open("r", encoding="utf-8") as handle:
        state = _read_json(handle)
    validate_state(state)
    return state


def _write_state(path, state):
    directory = path.parent
    temporary = directory / (".scope-memory-" + secrets.token_hex(16) + ".tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(_dump(state))
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        try:
            dirfd = os.open(directory, os.O_RDONLY)
            try:
                os.fsync(dirfd)
            finally:
                os.close(dirfd)
        except OSError:
            pass
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def _locked(directory):
    """Lock the directory itself, avoiding a persistent lock or receipt file."""
    if fcntl is None:
        raise ValueError("directory locking is unavailable")
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
    except OSError:
        os.close(fd)
        raise
    return fd


def replay(path):
    with Path(path).open("r", encoding="utf-8") as handle:
        payload = _read_json(handle)
    if not isinstance(payload, dict) or set(payload) != {"events"}:
        raise ValueError("invalid replay")
    events = payload["events"]
    if not isinstance(events, list) or not events:
        raise ValueError("invalid replay")
    state = empty()
    output = None
    for event in events:
        _check_event(event)
        state, result = step(state, event)
        if result is not None:
            output = result
    if not isinstance(events[-1], dict) or events[-1].get("op") != "read":
        raise ValueError("replay must end in read")
    if output is None:
        raise ValueError("missing read result")
    sys.stdout.write(_dump(output) + "\n")


def apply_event(raw_directory):
    event = _read_event()  # reject malformed input before touching the store
    directory = _safe_directory(raw_directory)
    fd = _locked(directory)
    try:
        pending = _check_files(directory)
        state_file = directory / "state.json"
        state = _read_state(state_file)
        next_state, result = step(state, event)
        for orphan in pending:
            orphan.unlink()
        _write_state(state_file, next_state)
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)
    if result is None:
        sys.stdout.write(_dump({"ok": True, "clock": next_state["clock"]}) + "\n")
    else:
        sys.stdout.write(_dump(result) + "\n")


def snapshot(raw_directory):
    """Read a committed snapshot under the same lock as apply, without writing."""
    directory = _safe_directory(raw_directory, create=False)
    fd = _locked(directory)
    try:
        _check_files(directory)
        return _read_state(directory / "state.json", required=True)
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def show_clock(raw_directory):
    state = snapshot(raw_directory)
    sys.stdout.write(_dump({"clock": state["clock"]}) + "\n")


def preview(raw_directory):
    """Simulate an existing operation. Expose counts and IDs, never stored text."""
    event = _read_event()
    op = event["op"]
    if op not in ("read", "withdraw", "forget"):
        raise EventInputError("Preview accepts only read, withdraw or forget.")
    state = snapshot(raw_directory)
    future, result = step(state, event)
    # Compare before and after the real transition. Expiry affects the whole
    # store and should never be reported as a deletion requested by the caller.
    remaining = {entry["id"] for entry in future["entries"]}
    expired = removed = 0
    scopes = set()
    consumed = False
    for entry in state["entries"]:
        if entry["id"] in remaining:
            continue
        if "until" in entry and entry["until"] <= event["id"]:
            expired += 1
        elif op == "read":
            consumed = True
        else:
            removed += 1
            scopes.add(tuple(entry["scope"]))
    report = {
        "clock": state["clock"],
        "id": event["id"],
        "op": op,
        "decision": result["decision"] if result else None,
        "evidence": result["evidence"] if result else [],
        "consume_once": consumed,
        "expired": expired,
        "removed": removed,
        "scopes": len(scopes),
    }
    sys.stdout.write(_dump(report) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(add_help=True)
    commands = parser.add_subparsers(dest="command", required=True)
    replay_parser = commands.add_parser("replay")
    replay_parser.add_argument("input", type=Path)
    apply_parser = commands.add_parser("apply")
    apply_parser.add_argument("directory", type=Path)
    clock_parser = commands.add_parser(
        "clock", help="print the last event ID without consuming a preference"
    )
    clock_parser.add_argument("directory", type=Path)
    preview_parser = commands.add_parser(
        "preview", help="show the impact of a proposed read, withdraw or forget on stdin"
    )
    preview_parser.add_argument("directory", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "replay":
            replay(args.input)
        elif args.command == "clock":
            show_clock(args.directory)
        elif args.command == "preview":
            preview(args.directory)
        else:
            apply_event(args.directory)
        return 0
    except EventInputError as error:
        print(str(error), file=sys.stderr)
        return 2
    except (OSError, ValueError, TypeError, json.JSONDecodeError, RecursionError):
        print("invalid memory input or unavailable local state", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
