"""Cycles and rule violations (SPEC FR-3.2, FR-3.3; docs/format.md, Cycles and violations).

Both read data-format module entries (name, path, component, tags, imports) and return
data-format finding entries, sorted, so the order of the input never shows in the output."""

from shapeof.config import glob_matches


def cycles(modules: list[dict]) -> list[dict]:
    """The cycles of the module graph and of the component graph, component level first."""
    names = {m["name"] for m in modules}
    module_edges = {
        (m["name"], i["module"])
        for m in modules
        for i in m["imports"]
        if i["internal"] and i["module"] in names and i["module"] != m["name"]
    }
    component = {m["name"]: m["component"] for m in modules}
    component_edges = {
        (component[a], component[b])
        for a, b in module_edges
        if component[a] is not None and component[b] is not None and component[a] != component[b]
    }
    found = [
        {"level": level, "members": members, "closing": _closing(members, graph)}
        for level, edges in (("component", component_edges), ("module", module_edges))
        for graph in [_graph(edges)]
        for members in _strongly_connected(graph)
    ]
    return sorted(found, key=lambda c: (c["level"], c["members"]))


def violations(modules: list[dict], rules: list[dict]) -> list[dict]:
    """Each import that breaks a rule, once per rule it breaks.

    An import of a module that has no entry (external, or it did not parse) never violates: its
    component and tags are unknown."""
    by_name = {m["name"]: m for m in modules}
    found = []
    for rule in rules:
        for m in modules:
            if not _named(m, rule["from"]) or any(glob_matches(g, m["path"]) for g in rule["except"]):
                continue
            for i in m["imports"]:
                target = by_name.get(i["module"]) if i["internal"] else None
                if target is not None and _named(target, rule["to"]):
                    found.append({"module": m["name"], "line": i["line"], "imports": i["module"],
                                  "from": rule["from"], "to": rule["to"], "reason": rule["reason"]})
    return sorted(found, key=lambda v: (v["module"], v["line"], v["imports"], v["from"], v["to"]))


def _named(module: dict, name: str) -> bool:
    """Whether a module is in the component, or has the tag, called name."""
    return module["component"] == name or name in module["tags"]


def _graph(edges: set[tuple[str, str]]) -> dict[str, list[str]]:
    """Each node's neighbours, sorted, so every search below visits them in one order."""
    graph = {node: [] for edge in edges for node in edge}
    for a, b in sorted(edges):
        graph[a].append(b)
    return graph


def _strongly_connected(graph: dict[str, list[str]]) -> list[list[str]]:
    """Tarjan's strongly connected sets of 2 or more nodes, each sorted. Iterative, so a long
    chain of imports cannot reach the recursion limit."""
    index, low, on_stack, stack, found = {}, {}, set(), [], []

    def enter(node):
        index[node] = low[node] = len(index)
        stack.append(node)
        on_stack.add(node)
        return node, iter(graph[node])

    for root in sorted(graph):
        if root in index:
            continue
        work = [enter(root)]
        while work:
            node, neighbours = work[-1]
            for nxt in neighbours:
                if nxt not in index:
                    work.append(enter(nxt))
                    break
                if nxt in on_stack:
                    low[node] = min(low[node], index[nxt])
            else:
                work.pop()
                if work:
                    parent = work[-1][0]
                    low[parent] = min(low[parent], low[node])
                if low[node] == index[node]:
                    members = []
                    while not members or members[-1] != node:
                        members.append(stack.pop())
                        on_stack.discard(members[-1])
                    if len(members) > 1:
                        found.append(sorted(members))
    return found


def _closing(members: list[str], graph: dict[str, list[str]]) -> list[dict]:
    """The back edges of a depth-first search inside the set, started from the members in sorted
    order and visiting neighbours in sorted order: the edges that reach a node still on the path."""
    inside = set(members)
    on_path, done, closing = set(), set(), []

    def enter(node):
        on_path.add(node)
        return node, iter([n for n in graph[node] if n in inside])

    for root in members:
        if root in on_path or root in done:
            continue
        work = [enter(root)]
        while work:
            node, neighbours = work[-1]
            for nxt in neighbours:
                if nxt in on_path:
                    closing.append({"from": node, "to": nxt})
                elif nxt not in done:
                    work.append(enter(nxt))
                    break
            else:
                work.pop()
                on_path.discard(node)
                done.add(node)
    return sorted(closing, key=lambda e: (e["from"], e["to"]))
