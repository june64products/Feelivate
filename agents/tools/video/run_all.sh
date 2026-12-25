#!/bin/zsh
cd "$(dirname "$0")"
for n in pro skills founders habits exam; do
  echo "=== $n ==="; ./make_aud.sh "$n" 2>&1 | grep -vE "^frame [0-9]+ " | grep -E "render|events|wrote|⚠|slid|Duration|delivered|failed|Error" ; echo "=== $n done $(date +%H:%M) ==="
done
