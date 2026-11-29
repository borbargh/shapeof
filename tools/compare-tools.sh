#!/usr/bin/env bash
# Reproduces the runs in docs/tool-comparison.md (SPEC FR-6): radon, pydeps and emerge on the
# golden fixture, next to shapeof's own data file. The tools go into a throwaway virtual
# environment outside the repository; they are never shapeof dependencies, and no test runs this.
# It needs the network (to install the tools) and Python 3.11 or later.
#
#   tools/compare-tools.sh [output folder]      # default: a new temporary folder
set -euo pipefail

repo="$(cd "$(dirname "$0")/.." && pwd)"
out="${1:-$(mktemp -d "${TMPDIR:-/tmp}/shapeof-compare.XXXXXX")}"
venv="$out/venv"
src="$repo/tests/fixtures/golden/src"
mkdir -p "$out"

python3 -m venv "$venv"
# emerge 2.0.7 imports pkg_resources, which setuptools 81 and later no longer ship.
"$venv/bin/pip" install -q "radon==6.0.1" "pydeps==3.0.9" "emerge-viz==2.0.7" "setuptools<81"
"$venv/bin/pip" freeze | grep -iE "^(radon|pydeps|emerge-viz|setuptools)==" > "$out/versions.txt"

# shapeof, from a copy outside git so the data file's commit is null, as in golden.json.
cp -R "$repo/tests/fixtures/golden" "$out/golden"
python3 -m venv "$out/shapeof-venv"
"$out/shapeof-venv/bin/pip" install -q "$repo"
"$out/shapeof-venv/bin/shapeof" extract --config "$out/golden/shapeof.toml" --out "$out/shapeof.json" || true

# radon: complexity per function, line kinds per file, maintainability index.
(cd "$repo/tests/fixtures/golden" && "$venv/bin/radon" cc -s -j src > "$out/radon-cc.json")
(cd "$repo/tests/fixtures/golden" && "$venv/bin/radon" raw -j src > "$out/radon-raw.json")
(cd "$repo/tests/fixtures/golden" && "$venv/bin/radon" mi -s src > "$out/radon-mi.txt" || true)

# pydeps: the import graph as JSON, and the cycles as Graphviz text (no Graphviz needed).
(cd "$src" && "$venv/bin/pydeps" sprout --show-deps --no-output --no-show --max-bacon=0 > "$out/pydeps-deps.json")
(cd "$src" && "$venv/bin/pydeps" sprout --show-cycles --show-dot --no-output --no-show > "$out/pydeps-cycles.dot")

# emerge: its metrics and file dependency graph as JSON, and its web app.
mkdir -p "$out/emerge"  # emerge refuses an export folder that does not exist yet
cat > "$out/emerge.yaml" <<EOF
---
project_name: sprout
loglevel: error
analyses:
- analysis_name: sprout
  source_directory: $src
  only_permit_languages:
  - py
  only_permit_file_extensions:
  - .py
  file_scan:
  - number_of_methods
  - source_lines_of_code
  - dependency_graph
  - fan_in_out
  - louvain_modularity
  - tfidf
  export:
  - directory: $out/emerge
  - json
  - d3
EOF
"$venv/bin/emerge" -c "$out/emerge.yaml"

# pydeps and emerge can leave bytecode caches next to the fixture; remove them.
find "$repo/tests/fixtures/golden" -name __pycache__ -type d -prune -exec rm -rf {} +
echo "results in $out"
