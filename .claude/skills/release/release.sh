#!/bin/bash
# release.sh ship TAG   wait for CI on main, put TAG on the pushed commit, wait, then check
# release.sh check TAG  only compare the published files with the tag
set -u
mode=${1:?ship or check}; tag=${2:?tag}
case $mode in ship|check) ;; *) echo "ship or check"; exit 2;; esac
cd "$(dirname "$(realpath "$0")")/../../.." || exit 1
fail() { echo "FAILED: $*"; exit 1; }

wait_run() {  # REF SHA
  local id=
  for _ in $(seq 24); do
    # Newest first; a moved tag can have older runs, but of other commits.
    id=$(gh run list -b "$1" -c "$2" -L1 --json databaseId -q '.[0].databaseId')
    [ -n "$id" ] && break; sleep 5
  done
  [ -n "$id" ] || fail "no CI run for $1"
  timeout 1500 gh run watch "$id" --exit-status >/dev/null; local rc=$?
  gh run view "$id" --json conclusion,jobs -q '"'"$1"': "+.conclusion,(.jobs[]|"  "+.name+": "+.conclusion)'
  [ $rc = 0 ] || { gh run view "$id" --log-failed | cut -c1-220 | tail -50; fail "CI on $1"; }
}

git fetch -q || fail "git fetch"
if [ "$mode" = ship ]; then
  sha=$(git rev-parse HEAD)
  [ "$(git rev-parse origin/main)" = "$sha" ] || fail "HEAD is not what is pushed to main"
  git diff --quiet HEAD || fail "uncommitted changes"
  wait_run main "$sha"
  git fetch -q; [ "$(git rev-parse origin/main)" = "$sha" ] || fail "main has moved"
  git tag -f -a "$tag" -m "$tag" "$sha" && git push -q --force origin "refs/tags/$tag" || fail "tag"
  sleep 10
  wait_run "$tag" "$sha"
fi

sha=$(git ls-remote origin "refs/tags/$tag^{}" | cut -f1)
[ -n "$sha" ] || fail "no tag $tag on GitHub"
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
gh release download "$tag" -D "$work" || fail "download"
gh release view "$tag" --json name,assets -q '.name,(.assets[]|"  "+.name+" "+.updatedAt)'
mkdir "$work/zip" "$work/whl" "$work/src"
unzip -q "$work"/*-win.zip -d "$work/zip" && unzip -q "$work"/*.whl -d "$work/whl" || fail "unzip"
git archive "$sha" src/wf2_servergui launcher | tar -x -C "$work/src" || fail "git archive"
exe=$(find "$work/zip" -name wf2-servergui.exe | head -1)
installed=$(find "$work/zip" -type d -path '*site-packages/wf2_servergui' | head -1)
osslsigncode verify -in "$exe" 2>&1 | grep -q 'Signature verification: ok' || fail "signature"
echo "signature ok"
for copy in "$installed" "$work/whl/wf2_servergui"; do
  diff -rq -x __pycache__ "$work/src/src/wf2_servergui" "$copy" || fail "the files differ from ${sha:0:7}"
done
if [ -f "$work/src/launcher/wf2-servergui.exe" ]; then
  cmp "$exe" "$work/src/launcher/wf2-servergui.exe" || fail "not the committed launcher"
fi
echo "zip and wheel match ${sha:0:7}"
