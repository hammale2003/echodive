#!/bin/bash
# Installs Echodive inside this folder only (.venv).
#   bash install.sh           without voice
#   bash install.sh voice     with hold-to-talk
#   bash install.sh dev       with the test tools
set -e
cd "$(dirname "$0")"
what="."
[ -n "$1" ] && what=".[$1]"
if command -v uv >/dev/null; then
  [ -d .venv ] || uv venv --python 3.12 .venv
  uv pip install --python .venv/bin/python -e "$what"
else
  if [ ! -d .venv ]; then
    for c in python3.13 python3.12 python3.11 python3; do
      if command -v $c >/dev/null && $c -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
        $c -m venv .venv
        break
      fi
    done
    [ -d .venv ] || { echo "Python 3.11 or later is needed: brew install python@3.12"; exit 1; }
  fi
  .venv/bin/pip install -q -e "$what"
fi
echo
echo "Installed. Test it now:  .venv/bin/echodive check"
