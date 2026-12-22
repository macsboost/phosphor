#!/bin/sh
set -eu
cd -P "$(dirname "$0")"
if [ ! -f Phosphor.html ]; then
    echo "Extract the entire ZIP before starting Phosphor." >&2
    exit 1
fi
for app in "Google Chrome" "Microsoft Edge"; do
    if /usr/bin/open -a "$app" "$PWD/Phosphor.html" 2>/dev/null; then
        exit 0
    fi
done
echo "Open Phosphor.html in desktop Chrome or Edge." >&2
exit 1
