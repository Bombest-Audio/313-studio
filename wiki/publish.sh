#!/bin/sh
# Copy the pages in this folder to the GitHub wiki. Run it from a checkout of main.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
wiki=${WIKI_URL:-https://github.com/Bombest-Audio/313-studio.wiki.git}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

if ! git clone --quiet "$wiki" "$work/wiki"; then
  echo "Could not open the wiki. If it has no pages yet, create the first one on the Wiki tab, then run this again." >&2
  exit 1
fi

cd "$work/wiki"
git rm --quiet --ignore-unmatch -- '*.md'
cp "$here"/*.md .
rm -f README.md
git add -A
if git diff --cached --quiet; then
  echo "The wiki already matches."
  exit 0
fi
git commit --quiet -m "Publish from $(git -C "$here" rev-parse --short HEAD)"
git push --quiet
echo "Published. See https://github.com/Bombest-Audio/313-studio/wiki"
