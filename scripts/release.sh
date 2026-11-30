#!/bin/bash
# Make a release of the Python package, based on the latest SplitsTree release on GitHub.
#
#   scripts/release.sh --dry-run    do everything except commit, tag and push; undo the edits
#                                   (the jars in splitstree/jars, not in git, are replaced)
#   scripts/release.sh --rc         release candidate: goes to TestPyPI only
#   scripts/release.sh              final release: goes to TestPyPI and then to PyPI
#
# The version is X.Y.Z.N: X.Y.Z is the SplitsTree release, N counts the Python releases
# based on it. The pushed tag starts .github/workflows/release.yml, which publishes.
#
# Options:     --splitstree vX.Y.Z   use this SplitsTree tag, rather than the latest release
# Environment: PYTHON (default .venv/bin/python), MVN (default mvn, or ~/external/apache-maven-*), JAVA_HOME
set -euo pipefail

die() { echo "error: $*" >&2; exit 1; }
step() { printf '\n== %s\n' "$*"; }

rc=no; dry=no; st_tag=
while [ $# -gt 0 ]; do
	case $1 in
		--rc) rc=yes ;;
		--dry-run) dry=yes ;;
		--splitstree) [ $# -ge 2 ] || die "--splitstree needs a tag"; st_tag=$2; shift ;;
		-h|--help) sed -n '2,15s/^# \{0,1\}//p' "$0"; exit 0 ;;
		*) die "unknown option $1" ;;
	esac
	shift
done

cd "$(dirname "$0")/.."
root=$PWD
python=${PYTHON:-$root/.venv/bin/python}
mvn=${MVN:-mvn}
# in an interactive shell mvn may be an alias, which a script does not see
command -v "$mvn" > /dev/null || mvn=$(ls -d "$HOME"/external/apache-maven-*/bin/mvn 2> /dev/null | tail -1)
unset SPLITSTREE_JARS          # use the jars in splitstree/jars, which are replaced below
export PYTHONPATH=$root
[ -n "$mvn" ] || die "mvn not found: set MVN"
for tool in git gh "$mvn" "$python"; do
	command -v "$tool" > /dev/null || die "$tool not found (see PYTHON and MVN in $0)"
done

step "Checking this repository"
[ "$(git branch --show-current)" = main ] || die "not on branch main"
[ -z "$(git status --porcelain --untracked-files=no)" ] || die "there are uncommitted changes"
git fetch -q --tags origin
[ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] || die "main and origin/main differ: push or pull first"
head=$(git rev-parse HEAD)

[ -n "$st_tag" ] || st_tag=$(gh release view -R husonlab/splitstree6 --json tagName --jq .tagName)
[[ $st_tag =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "'$st_tag' is not a SplitsTree release tag"

# never go back to an older SplitsTree; choose N and, for a candidate, the rc number
version=$("$python" - "$st_tag" "$rc" <<'PY'
import re, subprocess, sys
tag, rc = sys.argv[1], sys.argv[2] == "yes"
key = lambda t: tuple(map(int, t.lstrip("v").split(".")))
pin = re.search(r'^splitstree6 = "(v[\d.]+)"', open("pyproject.toml").read(), re.M).group(1)
if key(tag) < key(pin):
    sys.exit(f"error: SplitsTree {tag} is older than {pin}, which pyproject.toml names; has {pin} been released yet?")
done = [m.groups() for m in (re.fullmatch(re.escape(tag) + r"\.(\d+)(?:rc(\d+))?", t)
        for t in subprocess.check_output(["git", "tag"], text=True).split()) if m]
n = max((int(a) for a, b in done if b is None), default=-1) + 1
v = f"{tag[1:]}.{n}"
if rc:
    v += f"rc{max((int(b) for a, b in done if b and int(a) == n), default=0) + 1}"
print(v)
PY
)
jloda=$(git ls-remote https://github.com/husonlab/jloda3.git refs/heads/main | cut -f1)
[ -n "$jloda" ] || die "cannot find the main branch of jloda3"
echo "SplitsTree $st_tag, jloda3 ${jloda:0:10} -> splitstree $version"

# From here on tracked files are edited. They were clean, so undoing that loses nothing.
work=$root/build/release
edited="pyproject.toml CHANGELOG.md splitstree/__init__.py splitstree/algorithms.py docs/algorithms.md"
committed=no
undo() { [ $committed = yes ] || { git checkout -q -- $edited; echo "edits undone, nothing was committed"; }; }
trap undo EXIT
trap 'exit 130' INT TERM

step "Building SplitsTree and jloda3 from GitHub (own Maven repository: $work/m2)"
rm -rf "$work/src"
mkdir -p "$work/src"
git clone -q https://github.com/husonlab/jloda3.git "$work/src/jloda3"
git -C "$work/src/jloda3" checkout -q "$jloda"
git -c advice.detachedHead=false clone -q --depth 1 --branch "$st_tag" https://github.com/husonlab/splitstree6.git "$work/src/splitstree6"
(cd "$work/src/jloda3" && "$mvn" -B -q -DskipTests -Dmaven.repo.local="$work/m2" install)
(cd "$work/src/splitstree6" && "$mvn" -B -q -DskipTests -Dmaven.repo.local="$work/m2" package)
"$python" tools/sync_jars.py "$work/src/splitstree6" --jloda3 "$work/src/jloda3"
grep -q "\"version\": \"${st_tag#v}\"" splitstree/jars/build.json || die "the jars are not SplitsTree $st_tag"

step "Setting the version and regenerating the algorithms"
"$python" - "$version" "$st_tag" "$jloda" "$rc" <<'PY'
import datetime, pathlib, re, sys
version, tag, jloda, rc = sys.argv[1:]
f = pathlib.Path("pyproject.toml"); t = f.read_text(encoding="utf-8")
for key, value in (("version", version), ("splitstree6", tag), ("jloda3", jloda)):
    t, n = re.subn(rf'^{key} = ".*"$', f'{key} = "{value}"', t, flags=re.M)
    if n != 1:
        sys.exit(f"error: {key} occurs {n} times in pyproject.toml")
f.write_text(t, encoding="utf-8")
f = pathlib.Path("splitstree/__init__.py"); t = f.read_text(encoding="utf-8")
t, n = re.subn(r'^__version__ = ".*"$', f'__version__ = "{version}"', t, flags=re.M)
if n != 1:
    sys.exit(f"error: __version__ occurs {n} times in splitstree/__init__.py")
f.write_text(t, encoding="utf-8")
if rc == "no":
    f = pathlib.Path("CHANGELOG.md"); t = f.read_text(encoding="utf-8")
    if "## Unreleased\n" not in t:
        sys.exit("error: CHANGELOG.md has no section '## Unreleased': describe the release there")
    f.write_text(t.replace("## Unreleased\n", f"## {version} ({datetime.date.today()})\n", 1), encoding="utf-8")
PY
"$python" tools/generate.py

step "Running the tests"
"$python" -m pytest -q || die "tests failed. If SplitsTree's answers changed on purpose, update the golden answers first (docs/development.md)"

step "What will be committed"
git --no-pager diff --stat
git --no-pager diff -U0 -- pyproject.toml
others=$(git diff --name-only -- . $(printf ':!%s ' $edited))
[ -z "$others" ] || die "unexpected changes in: $others"

if [ $dry = yes ]; then
	echo "dry run: v$version not released"
	exit 0
fi

where="TestPyPI and then PyPI, which cannot be undone"
[ $rc = no ] || where="TestPyPI"
read -r -p "Commit, push and tag v$version, publishing it to $where? Type the version to confirm: " answer
[ "$answer" = "$version" ] || die "not confirmed"
[ "$(git rev-parse HEAD)" = "$head" ] || die "HEAD has moved meanwhile"

git commit -q -m "Release $version (SplitsTree ${st_tag#v})" -- $edited
committed=yes
git tag "v$version"
git push --atomic origin main "refs/tags/v$version" ||
	die "push failed; the commit and the tag v$version exist locally only"
echo "Pushed. Progress: gh run list -R husonlab/splitstree-py --workflow release.yml"
