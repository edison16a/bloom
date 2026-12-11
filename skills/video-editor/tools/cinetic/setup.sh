#!/usr/bin/env bash
# Fetch the cinetic kit for full 2D films (launch-video/references/2d.md), pinned so every film builds the same.
# cinetic is by Leonxlnx, MIT licence: https://github.com/Leonxlnx/cinetic
#
#   tools/cinetic/setup.sh            fetch the pinned version into tools/cinetic/upstream (once)
#   tools/cinetic/setup.sh --update   move to the pinned version again after this file changes
set -euo pipefail
PIN=95252313ff821e8c450455e13bdf013acb557369   # cinetic 2.0.0, 29 November 2026
HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="$HERE/upstream"

major=$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0)
if [ "$major" -lt 22 ]; then echo "cinetic needs Node 22 or newer (found ${major}); brew install node"; exit 1; fi
command -v ffmpeg >/dev/null || { echo "cinetic needs ffmpeg; brew install ffmpeg"; exit 1; }

if [ ! -d "$DEST/.git" ]; then
  git clone --quiet --filter=blob:none https://github.com/Leonxlnx/cinetic.git "$DEST"
fi
if [ "$(git -C "$DEST" rev-parse HEAD)" != "$PIN" ] || [ "${1:-}" = "--update" ]; then
  git -C "$DEST" fetch --quiet origin "$PIN" 2>/dev/null || git -C "$DEST" fetch --quiet origin
  git -C "$DEST" checkout --quiet "$PIN"
fi
echo "cinetic $(git -C "$DEST" rev-parse --short HEAD) ready in $DEST"
echo "start a film:  node $DEST/skills/cinetic/kit/scripts/new-film.mjs work/JOB/film --name \"Product\""
echo "its method:    $DEST/skills/cinetic/SKILL.md (with launch-video/references/2d.md on top)"
