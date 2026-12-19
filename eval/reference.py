"""Independent backtracking reference for synthetic fixtures.

The shipping tool maintains a minimal current state. This checker instead scans
old events in reverse. Use only with synthetic histories, never live stores.
"""


def reference(events):
    read = events[-1]
    assert read["op"] == "read"
    path = read["scope"]
    history = []
    for e in reversed(events[:-1]):
        if e["key"] == read["key"]:
            if e["op"] == "forget":
                break
            history.append(e)
    for depth in range(len(path), -1, -1):
        used = depth != len(path)
        seen = set()
        live = []
        for e in history:
            if e["scope"] != path[:depth]:
                continue
            op = e["op"]
            if op == "withdraw":
                break
            if op == "once":
                if not used:
                    return dict(decision="use", value=e["value"], evidence=[e["id"]])
            elif op == "read":
                used = True
            elif op in ("set", "conflict"):
                if e["value"] not in seen and e.get("until", 2**31) > read["id"]:
                    live.append(e)
                seen.add(e["value"])
                if op == "set":
                    break
            else:
                raise ValueError("unknown event")
        if live:
            return dict(
                decision="use" if len(live) == 1 else "clarify",
                value=live[0]["value"] if len(live) == 1 else None,
                evidence=[e["id"] for e in reversed(live)],
            )
    return dict(decision="ask", value=None, evidence=[])
