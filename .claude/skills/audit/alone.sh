#!/bin/bash
# alone.sh: each test file by itself, with only the font DejaVu, as on GitHub's Ubuntu. Finds tests that pass only
# after another one, or only with this computer's fonts.
repo=$(realpath "$(dirname "$(realpath "$0")")/../../..")
cd "$repo" || exit 1
font=$(fc-list | grep '/DejaVuSans\.ttf' | cut -d: -f1 | head -1)
[ -n "$font" ] || { echo "The font DejaVu Sans is not installed."; exit 1; }
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
mkdir "$work/fonts" "$work/home"
cp "$(dirname "$font")"/DejaVuSans{,-Bold}.ttf "$work/fonts/"
echo "<?xml version=\"1.0\"?><fontconfig><dir>$work/fonts</dir><cachedir>$work/cache</cachedir></fontconfig>" > "$work/fonts.conf"
one() {
  name=$(basename "$1" .py)
  if ! env -i PATH="$PATH" HOME="$work/home" LANG=C.UTF-8 QT_QPA_PLATFORM=offscreen FONTCONFIG_FILE="$work/fonts.conf" \
      .venv/bin/python -m pytest -q -p no:cacheprovider --basetemp="$work/$name" "$1" > "$work/$name.txt" 2>&1; then
    grep '^FAILED\|^ERROR\| failed' "$work/$name.txt" || tail -5 "$work/$name.txt"
    return 1
  fi
}
export -f one; export work
printf '%s\n' tests/test_*.py | xargs -P 6 -I{} bash -c 'one {}' && echo "All files passed alone."
