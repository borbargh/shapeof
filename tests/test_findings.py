"""Step 8: cycles and rule violations (SPEC FR-3.2, FR-3.3; docs/format.md, Findings), SO-2 and
SO-3.

The expected cycles and closing edges are worked out by hand: a depth-first search inside the
cycle, started from the members in sorted order, visiting neighbours in sorted order; an edge to
a module still on the search path closes the cycle.
"""

import json
import random
import textwrap
from pathlib import Path

from shapeof import config, discover, facts, findings
from shapeof.discover import SourceFile

ROOT = Path(__file__).resolve().parents[1]


def module(name, imports=(), component=None, tags=(), path=None, external=()):
    """A data-format module entry with what findings read: name, path, component, tags, imports."""
    entries = [{"module": m, "line": n, "internal": True} for n, m in enumerate(imports, 1)]
    entries += [{"module": m, "line": n, "internal": False} for n, m in enumerate(external, len(entries) + 1)]
    return {
        "name": name, "path": path or name.replace(".", "/") + ".py", "component": component,
        "tags": sorted(tags), "imports": entries,
    }


def rule(from_, to, reason="r", except_=()):
    return {"from": from_, "to": to, "reason": reason, "except": list(except_)}


def cycle(level, members, *closing):
    return {"level": level, "members": list(members),
            "closing": [{"from": a, "to": b} for a, b in closing]}


def violation(module_name, line, imports, from_, to, reason="r"):
    return {"module": module_name, "line": line, "imports": imports, "from": from_, "to": to,
            "reason": reason}


# --- SO-2: cycles ------------------------------------------------------------------------------


def test_so_2_a_three_module_cycle_and_its_closing_edge():
    """a -> b -> c -> a, with d hanging off it: from a, the edge c -> a closes the cycle."""
    mods = [module("a", ["b"]), module("b", ["c"]), module("c", ["a"]), module("d", ["a"])]
    assert findings.cycles(mods) == [cycle("module", "abc", ("c", "a"))]


def test_two_separate_cycles():
    mods = [module("a", ["b"]), module("b", ["a"]), module("x", ["y"]), module("y", ["z"]),
            module("z", ["x"]), module("lone", ["a", "x"])]
    assert findings.cycles(mods) == [
        cycle("module", "ab", ("b", "a")),
        cycle("module", "xyz", ("z", "x")),
    ]


def test_cycles_are_sorted_by_members_not_found_order():
    """a <-> b reaches x <-> y, so Tarjan's search finishes x, y first."""
    mods = [module("a", ["b"]), module("b", ["a", "x"]), module("x", ["y"]), module("y", ["x"])]
    assert findings.cycles(mods) == [
        cycle("module", "ab", ("b", "a")),
        cycle("module", "xy", ("y", "x")),
    ]


def test_nested_cycles_are_one_entry_with_every_closing_edge():
    """A <-> B inside A -> B -> C -> A: one strongly connected set, two back edges."""
    mods = [module("A", ["B"]), module("B", ["A", "C"]), module("C", ["A"])]
    assert findings.cycles(mods) == [cycle("module", "ABC", ("B", "A"), ("C", "A"))]


def test_neighbours_are_visited_in_sorted_order():
    """From a: a -> b, b -> c, then c -> a and c -> b both reach the path. Visiting c before b
    would give b -> c and c -> a instead."""
    mods = [module("a", ["c", "b"]), module("b", ["c"]), module("c", ["b", "a"])]
    assert findings.cycles(mods) == [cycle("module", "abc", ("c", "a"), ("c", "b"))]


def test_the_search_starts_from_the_first_member():
    """Started from b, the closing edge would be a -> b."""
    mods = [module("b", ["c"]), module("c", ["a"]), module("a", ["b"])]
    assert findings.cycles(mods) == [cycle("module", "abc", ("c", "a"))]


def test_component_cycles_ignore_unassigned_modules_and_edges_inside_a_component():
    """x (p) -> u (none) -> y (q) -> x: a module cycle, but no component cycle, since u is in no
    component; from u, the search goes u -> y -> x, and x -> u closes it. x -> p2 stays inside p."""
    mods = [module("x", ["u", "p2"], "p"), module("p2", [], "p"), module("u", ["y"]),
            module("y", ["x"], "q")]
    assert findings.cycles(mods) == [cycle("module", "uxy", ("x", "u"))]


def test_a_component_cycle_lists_component_names():
    mods = [module("s.one", ["t.one"], "s"), module("t.one", ["s.two"], "t"), module("s.two", [], "s")]
    assert findings.cycles(mods) == [cycle("component", "st", ("t", "s"))]


def test_component_cycles_come_before_module_cycles():
    mods = [module("m1", ["m2"], "p"), module("m2", ["m1"], "q")]
    assert [c["level"] for c in findings.cycles(mods)] == ["component", "module"]


def test_external_missing_and_self_imports_make_no_cycle():
    mods = [module("a", ["a", "gone"], external=["b"]), module("b", ["a"])]
    assert findings.cycles(mods) == []


def test_a_long_chain_does_not_recurse():
    """The search is iterative: a 5000-module cycle is far deeper than Python's recursion limit."""
    n = 5000
    mods = [module(f"m{i:05}", [f"m{(i + 1) % n:05}"]) for i in range(n)]
    (found,) = findings.cycles(mods)
    assert len(found["members"]) == n and found["closing"] == [{"from": f"m{n - 1:05}", "to": "m00000"}]


# --- SO-3: rule violations ---------------------------------------------------------------------


def from_source(folder: str):
    """A fixture project as data-format module entries, and its rules as data-format entries."""
    cfg = config.load(ROOT / "tests" / "fixtures" / folder / "shapeof.toml")
    found = discover.discover(cfg)
    assert found.errors == ()
    internal = frozenset(m.name for m in found.modules)
    mods = []
    for source in found.modules:
        result, errors = facts.analyze(source, internal)
        assert errors == []
        mods.append({"name": source.name, "path": source.path, "component": source.component,
                     "tags": list(source.tags), "imports": result.imports})
    rules = [rule(r.from_, r.to, r.reason, r.except_) for r in cfg.rules]
    return mods, rules


def test_so_3_one_offending_import_with_its_line_and_reason():
    """shop.core.order imports shop.adapters.mail on line 6. shop.core.wiring does too, but the
    rule leaves it out; mail importing the core is the allowed direction."""
    mods, rules = from_source("so3")
    assert findings.violations(mods, rules) == [
        violation("shop.core.order", 6, "shop.adapters.mail", "core", "adapter",
                  "Ports and adapters: the core does no I/O."),
    ]


def test_rule_ends_match_a_component_or_a_tag():
    mods = [module("w.app", ["s.db", "lib"], "web", ["ui"]), module("s.db", [], "store", ["io"]),
            module("lib", [])]
    assert findings.violations(mods, [rule("web", "store")]) == [violation("w.app", 1, "s.db", "web", "store")]
    assert findings.violations(mods, [rule("ui", "io")]) == [violation("w.app", 1, "s.db", "ui", "io")]
    assert findings.violations(mods, [rule("web", "io"), rule("ui", "store")]) == [
        violation("w.app", 1, "s.db", "ui", "store"),
        violation("w.app", 1, "s.db", "web", "io"),
    ]
    assert findings.violations(mods, [rule("store", "web")]) == []


def test_except_globs_match_the_importing_module_path_only():
    mods = [module("c.boot", ["a.out"], tags=["core"], path="src/c/boot.py"),
            module("c.calc", ["a.out"], tags=["core"], path="src/c/calc.py"),
            module("a.out", [], tags=["adapter"], path="src/a/out.py")]
    assert findings.violations(mods, [rule("core", "adapter", except_=["src/c/boot.py"])]) == [
        violation("c.calc", 1, "a.out", "core", "adapter"),
    ]
    # A glob on the imported module's path leaves nothing out.
    assert len(findings.violations(mods, [rule("core", "adapter", except_=["src/a/**"])])) == 2
    assert findings.violations(mods, [rule("core", "adapter", except_=["src/c/*.py"])]) == []


def test_an_import_under_type_checking_still_violates():
    text = textwrap.dedent("""\
        from typing import TYPE_CHECKING

        if TYPE_CHECKING:
            from shop.adapters import mail
        """)
    internal = frozenset({"shop.core.order", "shop.adapters.mail"})
    result, errors = facts.analyze(SourceFile("shop.core.order", "shop/core/order.py", None, ("core",), text), internal)
    assert errors == []
    mods = [{"name": "shop.core.order", "path": "shop/core/order.py", "component": None, "tags": ["core"],
             "imports": result.imports},
            module("shop.adapters.mail", tags=["adapter"])]
    assert findings.violations(mods, [rule("core", "adapter")]) == [
        violation("shop.core.order", 4, "shop.adapters.mail", "core", "adapter"),
    ]


def test_a_rule_from_a_name_to_itself():
    """Plugins do not import each other; a plugin importing the host is fine."""
    mods = [module("p.one", ["p.two", "host"], tags=["plugin"]), module("p.two", [], tags=["plugin"]),
            module("host", ["p.one"])]
    assert findings.violations(mods, [rule("plugin", "plugin")]) == [
        violation("p.one", 1, "p.two", "plugin", "plugin"),
    ]


def test_external_imports_and_targets_without_an_entry_never_violate():
    mods = [module("c", ["gone"], tags=["core"], external=["a"]), module("a", [], tags=["adapter"])]
    assert findings.violations(mods, [rule("core", "adapter")]) == []


def test_every_offending_line_is_listed_in_order():
    mods = [module("c", ["a2", "a1", "a1"], tags=["core"]), module("b", ["a1"], tags=["core"]),
            module("a1", [], tags=["adapter"]), module("a2", [], tags=["adapter"])]
    assert findings.violations(mods, [rule("core", "adapter")]) == [
        violation("b", 1, "a1", "core", "adapter"),
        violation("c", 1, "a2", "core", "adapter"),
        violation("c", 2, "a1", "core", "adapter"),
        violation("c", 3, "a1", "core", "adapter"),
    ]


# --- Determinism (SPEC FR-1.6) -----------------------------------------------------------------


def test_the_order_of_the_input_does_not_change_the_findings():
    mods = [module("A", ["B", "x.out"], "p", ["core"]), module("B", ["A", "C"], "q"),
            module("C", ["A", "x.out"], "q", ["core"]), module("x.out", ["A"], "r", ["adapter"]),
            module("lone", ["C"])]
    rules = [rule("core", "adapter", "one"), rule("q", "p", "two"), rule("core", "core", "three")]
    expected = (findings.cycles(mods), findings.violations(mods, rules))
    assert expected[0] and expected[1]
    shuffle = random.Random(8)
    for _ in range(50):
        mixed = [dict(m, imports=shuffle.sample(m["imports"], len(m["imports"]))) for m in mods]
        shuffle.shuffle(mixed)
        mixed_rules = shuffle.sample(rules, len(rules))
        assert (findings.cycles(mixed), findings.violations(mixed, mixed_rules)) == expected


# --- The example data agrees -------------------------------------------------------------------


def test_the_lending_example_findings_agree():
    """lending.json was worked by hand in step 2; the code gives the same findings."""
    doc = json.loads((ROOT / "examples" / "data" / "lending.json").read_text(encoding="utf-8"))
    assert findings.cycles(doc["modules"]) == doc["findings"]["cycles"]
    assert findings.violations(doc["modules"], doc["rules"]) == doc["findings"]["violations"]
