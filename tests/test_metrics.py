"""Step 7: metrics (SPEC FR-3.1, FR-3.4; docs/format.md, Components and metrics), SO-1.

The SO-1 numbers below are worked out by hand from tests/fixtures/so1, never computed by the
code under test. Its import graph, internal edges only:

    core.model   <- core.rules, store.files, store.net, scripts.tool
    core.rules   <- store.files, app.main
    store.files  <- store.net, app.main
    store.net    <- app.main
    app.main     <- scripts.tool        (scripts.tool is in no component)
"""

import json
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

import pytest

from shapeof import config, discover, facts, metrics

ROOT = Path(__file__).resolve().parents[1]


def so1():
    """The SO-1 fixture as data-format lists (modules without metrics, classes, functions)."""
    cfg = config.load(ROOT / "tests" / "fixtures" / "so1" / "shapeof.toml")
    found = discover.discover(cfg)
    assert found.errors == ()
    internal = frozenset(m.name for m in found.modules)
    modules, classes, functions = [], [], []
    for source in found.modules:
        result, errors = facts.analyze(source, internal)
        assert errors == []
        modules.append({
            "name": source.name, "component": source.component, "lines": result.lines,
            "imports": result.imports, "classes": [c["id"] for c in result.classes],
            "functions": [f["id"] for f in result.functions],
        })
        classes += result.classes
        functions += result.functions
    return modules, classes, functions, [c.name for c in cfg.components], cfg.complexity_threshold


def coupling(ca, ce, i, a, d):
    return {"ca": ca, "ce": ce, "i": i, "a": a, "d": d}


# --- SO-1 --------------------------------------------------------------------------------------


def test_so_1_component_metrics():
    result = metrics.compute(*so1())
    got = {name: {k: m[k] for k in ("ca", "ce", "i", "a", "d")} for name, m in result.components.items()}
    assert got == {
        # Ca: store.files, store.net, app.main, scripts.tool import it. Ce: rules -> model stays inside.
        # A: Entity (ABC) and Rule (Protocol) of Entity, Value, Rule, Limit, Window.
        "core": coupling(ca=4, ce=0, i=0.0, a=0.4, d=0.6),
        # Ca: app.main. Ce: core.model and core.rules (net imports core.model twice: once).
        "store": coupling(ca=1, ce=2, i=0.667, a=0.0, d=0.333),
        # Ca: scripts.tool, which is unassigned but outside the unit. Ce: rules, files, net; json is external.
        "app": coupling(ca=1, ce=3, i=0.75, a=0.0, d=0.25),
    }


def test_so_1_module_metrics():
    result = metrics.compute(*so1())
    assert result.modules == {
        "core.model": coupling(4, 0, 0.0, 0.5, 0.5),
        "core.rules": coupling(2, 1, 0.333, 0.333, 0.333),
        "store.files": coupling(2, 2, 0.5, 0.0, 0.5),
        "store.net": coupling(1, 2, 0.667, 0.0, 0.333),
        "app.main": coupling(1, 3, 0.75, 0.0, 0.25),
        "scripts.tool": coupling(0, 2, 1.0, 0.0, 0.0),
    }


def test_so_1_component_totals():
    result = metrics.compute(*so1())
    totals = {
        name: {k: m[k] for k in ("loc", "modules", "classes", "functions", "complexity_mean", "complexity_max")}
        for name, m in result.components.items()
    }
    assert totals == {
        "core": {"loc": 14, "modules": 2, "classes": 5, "functions": 2, "complexity_mean": 1.0, "complexity_max": 1},
        "store": {"loc": 10, "modules": 2, "classes": 1, "functions": 2, "complexity_mean": 1.0, "complexity_max": 1},
        "app": {"loc": 27, "modules": 1, "classes": 0, "functions": 2, "complexity_mean": 11.0, "complexity_max": 12},
    }


def test_so_1_complex_is_strictly_above_the_threshold():
    """busy has 12, edge has exactly 10: only busy is above the threshold of 10."""
    assert metrics.compute(*so1()).complex == ["app.main:busy"]


# --- Rules on small hand-made inputs -----------------------------------------------------------


def module(name, component=None, imports=(), classes=(), functions=(), code=0):
    return {
        "name": name, "component": component, "lines": {"code": code},
        "imports": [{"module": m, "line": n, "internal": True} for n, m in enumerate(imports, 1)],
        "classes": list(classes), "functions": list(functions),
    }


def test_zero_rules_and_an_empty_component():
    result = metrics.compute([module("lonely", "a")], [], [], ["a", "empty"], 10)
    assert result.modules["lonely"] == coupling(0, 0, 0.0, 0.0, 1.0)
    assert result.components["empty"] == {
        "ca": 0, "ce": 0, "i": 0.0, "a": 0.0, "d": 1.0, "loc": 0, "modules": 0, "classes": 0,
        "functions": 0, "complexity_mean": 0.0, "complexity_max": 0,
    }


def test_rounding_is_pythons_round_half_to_even():
    """A = 1/16 = 0.0625 rounds to 0.062 (not 0.063); D = 0.9375 rounds to 0.938."""
    ids = [f"m:C{i:02}" for i in range(16)]
    classes = [{"id": c, "abstract": c == "m:C00"} for c in ids]
    result = metrics.compute([module("m", "a", classes=ids)], classes, [], ["a"], 10)
    assert (result.modules["m"]["a"], result.modules["m"]["d"]) == (0.062, 0.938)


@pytest.mark.parametrize(("twos", "expected", "decimal_tie"), [
    (7, 1.087, 1.088),  # 87 / 80 is stored as 1.08749999...: below the tie
    (9, 1.113, 1.112),  # 89 / 80 is stored as 1.11250000...04: above the tie
])
def test_complexity_mean_rounds_the_stored_double_not_the_decimal(twos, expected, decimal_tie):
    """80 functions, `twos` of complexity 2 and the rest 1: the mean is 1 + twos/80, a tie in
    decimal but not as a double. Python's round, and Java's BigDecimal(double) with HALF_EVEN,
    round the double; rounding the decimal text would give the other digit."""
    functions = [{"id": f"m:f{i:02}", "complexity": 2 if i < twos else 1} for i in range(80)]
    mods = [{"name": "m", "component": "a", "lines": {"code": 0}, "imports": [], "classes": [],
             "functions": [f["id"] for f in functions]}]
    mean = metrics.compute(mods, [], functions, ["a"], 10).components["a"]["complexity_mean"]
    exact = (80 + twos) / 80
    assert mean == expected
    assert float(Decimal(exact).quantize(Decimal("0.001"), ROUND_HALF_EVEN)) == expected  # the BigDecimal(double) way
    assert float(Decimal(repr(exact)).quantize(Decimal("0.001"), ROUND_HALF_EVEN)) == decimal_tie  # the valueOf way


def test_d_is_computed_before_rounding():
    """I = 1/3 and A = 1/3 give D = 1/3, so 0.333; from the rounded values it would be
    |0.333 + 0.333 - 1| = 0.334."""
    classes = [{"id": "x:A", "abstract": True}, {"id": "x:B", "abstract": False}, {"id": "x:C", "abstract": False}]
    mods = [module("x", "a", imports=["y"], classes=["x:A", "x:B", "x:C"]), module("y", "b"), module("z", "c", imports=["x", "x"]),
            module("w", "d", imports=["x"])]
    result = metrics.compute(mods, classes, [], ["a", "b", "c", "d"], 10)
    assert result.modules["x"] == coupling(2, 1, 0.333, 0.333, 0.333)


def test_unassigned_modules_count_on_both_sides():
    mods = [module("app", "a", imports=["loose"]), module("loose", None, imports=["lib"]), module("lib", "b")]
    result = metrics.compute(mods, [], [], ["a", "b"], 10)
    assert (result.components["a"]["ce"], result.components["b"]["ca"]) == (1, 1)


def test_external_and_missing_modules_never_count():
    mods = [module("app", "a")]
    mods[0]["imports"] = [
        {"module": "json", "line": 1, "internal": False},
        {"module": "broken", "line": 2, "internal": True},  # internal, but no entry: it did not parse
    ]
    result = metrics.compute(mods, [], [], ["a"], 10)
    assert result.components["a"]["ce"] == 0 and result.modules["app"]["ce"] == 0


def test_ratios_are_floats():
    result = metrics.compute(*so1())
    values = [v for m in [*result.modules.values(), *result.components.values()]
              for k, v in m.items() if k in ("i", "a", "d", "complexity_mean")]
    assert values and all(type(v) is float for v in values)


def test_complex_is_sorted_by_id():
    functions = [{"id": f"m:{n}", "complexity": 11} for n in ("zeta", "alpha", "mid")]
    result = metrics.compute([module("m", "a", functions=[f["id"] for f in functions])], [], functions, ["a"], 10)
    assert result.complex == ["m:alpha", "m:mid", "m:zeta"]


# --- The example data agrees -------------------------------------------------------------------


def test_the_lending_example_metrics_agree():
    """lending.json was worked by hand in step 2; the code gives the same numbers."""
    doc = json.loads((ROOT / "examples" / "data" / "lending.json").read_text(encoding="utf-8"))
    result = metrics.compute(
        doc["modules"], doc["classes"], doc["functions"], [c["name"] for c in doc["components"]],
        doc["findings"]["complexity_threshold"],
    )
    assert result.modules == {m["name"]: m["metrics"] for m in doc["modules"]}
    assert result.components == {c["name"]: c["metrics"] for c in doc["components"]}
    assert result.complex == doc["findings"]["complex"]


@pytest.mark.parametrize("bad", [{"component": "nope"}], ids=["unknown-component"])
def test_a_module_in_an_unknown_component_is_refused(bad):
    mods = [module("m", "a") | bad]
    with pytest.raises(ValueError, match="nope"):
        metrics.compute(mods, [], [], ["a"], 10)
