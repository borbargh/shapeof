"""Martin's metrics and the per-component totals (SPEC FR-3.1, FR-3.4; docs/format.md,
Components and metrics).

Everything is counted in modules: a unit's Ca is the number of modules outside it that import a
module in it, and its Ce the number of modules outside it that a module in it imports. Only
internal imports between modules present in the data count."""

from dataclasses import dataclass

DECIMALS = 3


@dataclass(frozen=True)
class Metrics:
    modules: dict  # module name -> {ca, ce, i, a, d}
    components: dict  # component name -> {ca, ce, i, a, d, loc, modules, classes, functions, ...}
    complex: list  # ids of the functions above the threshold, sorted


def compute(modules: list[dict], classes: list[dict], functions: list[dict],
            components: list[str], threshold: int) -> Metrics:
    """Metrics from data-format module, class and function entries (module metrics not needed).

    components lists every component name, so one with no modules still gets its metrics."""
    names = {m["name"] for m in modules}
    edges = {
        (m["name"], i["module"])
        for m in modules
        for i in m["imports"]
        if i["internal"] and i["module"] in names
    }  # an edge inside a unit, a self-import included, never counts: both ends are in it
    abstract = {c["id"]: c["abstract"] for c in classes}
    complexity = {f["id"]: f["complexity"] for f in functions}
    for m in modules:
        if m["component"] is not None and m["component"] not in components:
            raise ValueError(f"module {m['name']} is in an unknown component {m['component']!r}")

    module_metrics = {
        m["name"]: _coupling({m["name"]}, edges, [abstract[c] for c in m["classes"]])
        for m in modules
    }
    component_metrics = {}
    for name in components:
        members = [m for m in modules if m["component"] == name]
        unit = {m["name"] for m in members}
        scores = [complexity[f] for m in members for f in m["functions"]]
        component_metrics[name] = {
            **_coupling(unit, edges, [abstract[c] for m in members for c in m["classes"]]),
            "loc": sum(m["lines"]["code"] for m in members),
            "modules": len(members),
            "classes": sum(len(m["classes"]) for m in members),
            "functions": len(scores),
            "complexity_mean": round(sum(scores) / len(scores), DECIMALS) if scores else 0.0,
            "complexity_max": max(scores, default=0),
        }
    complex_ids = sorted(f["id"] for f in functions if f["complexity"] > threshold)
    return Metrics(module_metrics, component_metrics, complex_ids)


def _coupling(unit: set[str], edges: set[tuple[str, str]], abstract: list[bool]) -> dict:
    ca = len({a for a, b in edges if b in unit and a not in unit})
    ce = len({b for a, b in edges if a in unit and b not in unit})
    i = ce / (ca + ce) if ca + ce else 0.0
    a = sum(abstract) / len(abstract) if abstract else 0.0
    d = abs(a + i - 1)  # from the unrounded values; only the results are rounded
    return {"ca": ca, "ce": ce, "i": _round(i), "a": _round(a), "d": _round(d)}


def _round(value: float) -> float:
    """Python's round, half to even (0.0625 -> 0.062), always a float."""
    return float(round(value, DECIMALS))
