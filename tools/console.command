#!/bin/zsh
# Open the local console from Finder, reusing a running instance.
set -eu
cd "$(dirname "$0")/.."
url=http://127.0.0.1:8765/
if /usr/bin/curl --noproxy '*' --max-time 2 -fs "$url" | /usr/bin/grep -q 'name="qec-token"'; then
    exec /usr/bin/open "$url"
fi
python_bin=.venv/bin/python
if [[ ! -x "$python_bin" ]]; then
    python_bin=python3
fi
exec "$python_bin" -m qecgraph.console --open
