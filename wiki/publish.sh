#!/bin/sh
# Copy the pages in this folder to the GitHub wiki. Run it from a checkout of main.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
if [ "$(git -C "$here" symbolic-ref --quiet --short HEAD || true)" != main ]; then
  echo "Publish from a checkout of main." >&2
  exit 1
fi

wiki=${WIKI_URL:-https://github.com/Bombest-Audio/313-studio.wiki.git}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# Export committed pages only; local edits and unrelated files cannot go live.
git -C "$here/.." archive --format=tar --output="$work/source.tar" HEAD wiki
mkdir "$work/source"
tar -xf "$work/source.tar" -C "$work/source"
pages="$work/source/wiki"
if [ ! -f "$pages/Home.md" ]; then
  echo "The committed wiki is missing Home.md; nothing was published." >&2
  exit 1
fi

if ! git clone --quiet -- "$wiki" "$work/wiki"; then
  echo "Could not open the wiki. If it has no pages yet, create the first one on the Wiki tab, then run this again." >&2
  exit 1
fi

cd "$work/wiki"
git rm --quiet --ignore-unmatch -- '*.md'
cp "$pages"/*.md .
rm -f README.md
git add -A
if git diff --cached --quiet; then
  echo "The wiki already matches."
  exit 0
fi
git commit --quiet -m "Publish from $(git -C "$here" rev-parse --short HEAD)"
git push --quiet
echo "Published to $wiki."
