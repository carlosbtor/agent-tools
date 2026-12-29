#!/usr/bin/env bash
# Uploads every local file referenced in an MR description to the GitLab project
# and rewrites the references in place with the returned /uploads/... URL.
#   sh upload-evidence.sh "$TMPDIR/mr/mr-body.md"
# Run from the repository root (glab resolves :fullpath from the git remote).
set -euo pipefail

BODY="${1:?usage: upload-evidence.sh <mr-body.md>}"
[ -f "$BODY" ] || { echo "Missing $BODY" >&2; exit 1; }

# Absolute local paths inside Markdown links/images: ](/path/file.ext)
paths=$(grep -oE '\]\((/[^)[:space:]]+\.(png|jpe?g|gif|webp|mp4|mov|webm))\)' "$BODY" \
  | sed -E 's/^\]\((.*)\)$/\1/' | grep -v '^/uploads/' | sort -u || true)

[ -n "$paths" ] || { echo "No local files referenced in $BODY"; exit 0; }

failed=0
while IFS= read -r path; do
  if [ ! -f "$path" ]; then
    echo "Missing file: $path" >&2; failed=1; continue
  fi
  url=$(glab api --method POST "projects/:fullpath/uploads" --form "file=@$path" | jq -r '.url // empty')
  if [ -z "$url" ]; then
    echo "Upload failed: $path" >&2; failed=1; continue
  fi
  # Replace the exact path (escape characters that are special for sed)
  esc_path=$(printf '%s' "$path" | sed -e 's/[]\/$*.^[]/\\&/g')
  esc_url=$(printf '%s' "$url" | sed -e 's/[\/&]/\\&/g')
  sed -i '' -e "s/($esc_path)/($esc_url)/g" "$BODY" 2>/dev/null \
    || sed -i -e "s/($esc_path)/($esc_url)/g" "$BODY"
  echo "Uploaded $path -> $url"
done <<< "$paths"

if grep -qE '\]\(/(Users|private|var|tmp)/' "$BODY"; then
  echo "Local paths remain in $BODY" >&2; failed=1
fi
exit $failed
