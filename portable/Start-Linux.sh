#!/bin/sh
set -eu
cd -P "$(dirname "$0")"
if [ ! -f Phosphor.html ]; then
    echo "Extract the entire ZIP before starting Phosphor." >&2
    exit 1
fi
for browser in google-chrome google-chrome-stable microsoft-edge microsoft-edge-stable chromium chromium-browser; do
    if command -v "$browser" >/dev/null; then
        exec "$browser" "$PWD/Phosphor.html"
    fi
done
echo "Open Phosphor.html in desktop Chrome or Edge." >&2
exit 1
