"""Small, deterministic, scope-aware memory state machine.

The module deliberately has no I/O.  Callers own persistence and identity.
"""

import copy
import re

MAX_ID = 2_147_483_647
IDENT = re.compile(r"^[A-Za-z0-9_-]{1,48}$")
OPS = {"set", "conflict", "once", "withdraw", "forget", "read"}


def _bad():
    raise ValueError("invalid memory input")


def _id(value):
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 1 <= value <= MAX_ID
    ):
        _bad()
    return value


def _ident(value):
    if not isinstance(value, str) or not IDENT.fullmatch(value):
        _bad()
    return value


def _scope(value):
    if (
        not isinstance(value, list)
        or len(value) > 2
        or any(not isinstance(x, str) for x in value)
    ):
        _bad()
    return [_ident(x) for x in value]


def _value(value):
    if not isinstance(value, str) or not 0 < len(value) <= 500:
        _bad()
    if value != value.strip() or any(
        ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF for c in value
    ):
        _bad()
    return value


def _until(value, event_id):
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not event_id < value <= MAX_ID
    ):
        _bad()
    return value


def _entry(entry, clock):
    if not isinstance(entry, dict) or set(entry) not in (
        {"id", "op", "key", "scope", "value"},
        {"id", "op", "key", "scope", "value", "until"},
    ):
        _bad()
    eid = _id(entry["id"])
    if (
        eid > clock
        or not isinstance(entry["op"], str)
        or entry["op"] not in {"set", "conflict", "once"}
    ):
        _bad()
    if entry["op"] == "once" and "until" in entry:
        _bad()
    _ident(entry["key"])
    _scope(entry["scope"])
    _value(entry["value"])
    if "until" in entry:
        _until(entry["until"], eid)


def validate_state(state):
    if not isinstance(state, dict) or set(state) != {"clock", "entries"}:
        _bad()
    clock = state["clock"]
    if (
        isinstance(clock, bool)
        or not isinstance(clock, int)
        or not 0 <= clock <= MAX_ID
    ):
        _bad()
    entries = state["entries"]
    if not isinstance(entries, list):
        _bad()
    previous = 0
    slots = set()
    overrides = set()
    regular = set()
    for entry in entries:
        _entry(entry, clock)
        if entry.get("until", MAX_ID + 1) <= clock or entry["id"] <= previous:
            _bad()
        previous = entry["id"]
        loc = (entry["key"], tuple(entry["scope"]))
        if entry["op"] == "set" and loc in slots:
            _bad()
        slots.add(loc)
        if entry["op"] == "once":
            if loc in overrides:
                _bad()
            overrides.add(loc)
        else:
            signature = (loc, entry["value"])
            if signature in regular:
                _bad()
            regular.add(signature)


def empty():
    return {"clock": 0, "entries": []}


def _event(event):
    if not isinstance(event, dict) or not isinstance(event.get("op"), str):
        _bad()
    op = event["op"]
    if op not in OPS:
        _bad()
    expected = {
        "set": {"id", "op", "key", "scope", "value"},
        "conflict": {"id", "op", "key", "scope", "value"},
        "once": {"id", "op", "key", "scope", "value"},
        "withdraw": {"id", "op", "key", "scope"},
        "forget": {"id", "op", "key"},
        "read": {"id", "op", "key", "scope"},
    }
    if set(event) not in (expected[op], expected[op] | {"until"}) or (
        op in {"once", "withdraw", "forget", "read"} and "until" in event
    ):
        _bad()
    eid = _id(event.get("id"))
    _ident(event.get("key"))
    if op != "forget":
        _scope(event.get("scope"))
    if op in {"set", "conflict", "once"}:
        _value(event.get("value"))
        if "until" in event:
            _until(event["until"], eid)
    return eid


def _live(entry, now):
    return "until" not in entry or now < entry["until"]


def step(state, event):
    validate_state(state)
    eid = _event(event)
    if eid <= state["clock"]:
        _bad()
    now = eid
    entries = [copy.deepcopy(x) for x in state["entries"] if _live(x, now)]
    op = event["op"]
    key = event["key"]
    scope = event.get("scope")
    if op == "set":
        entries = [x for x in entries if not (x["key"] == key and x["scope"] == scope)]
    elif op == "withdraw":
        entries = [x for x in entries if not (x["key"] == key and x["scope"] == scope)]
    elif op == "forget":
        entries = [x for x in entries if x["key"] != key]
    if op in {"set", "conflict", "once"}:
        if op == "once":
            entries = [
                x
                for x in entries
                if not (x["op"] == "once" and x["key"] == key and x["scope"] == scope)
            ]
        elif op == "conflict":
            entries = [
                x
                for x in entries
                if not (
                    x["op"] in {"set", "conflict"}
                    and x["key"] == key
                    and x["scope"] == scope
                    and x["value"] == event["value"]
                )
            ]
        add = {
            "id": eid,
            "op": op,
            "key": key,
            "scope": copy.deepcopy(scope),
            "value": event["value"],
        }
        if "until" in event:
            add["until"] = event["until"]
        entries.append(add)
    result = None
    if op == "read":
        exact_once = [
            x
            for x in entries
            if x["op"] == "once" and x["key"] == key and x["scope"] == scope
        ]
        if exact_once:
            x = exact_once[-1]
            result = {"decision": "use", "value": x["value"], "evidence": [x["id"]]}
            entries.remove(x)
        else:
            regular = [
                x
                for x in entries
                if x["op"] in {"set", "conflict"}
                and x["key"] == key
                and len(x["scope"]) <= len(scope)
                and scope[: len(x["scope"])] == x["scope"]
            ]
            depth = max((len(x["scope"]) for x in regular), default=None)
            chosen = (
                [x for x in regular if len(x["scope"]) == depth]
                if depth is not None
                else []
            )
            if len(chosen) == 1:
                result = {
                    "decision": "use",
                    "value": chosen[0]["value"],
                    "evidence": [chosen[0]["id"]],
                }
            elif chosen:
                result = {
                    "decision": "clarify",
                    "value": None,
                    "evidence": sorted(x["id"] for x in chosen),
                }
            else:
                result = {"decision": "ask", "value": None, "evidence": []}
    new = {"clock": eid, "entries": sorted(entries, key=lambda x: x["id"])}
    validate_state(new)
    return new, result
