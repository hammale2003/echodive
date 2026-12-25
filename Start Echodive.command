#!/bin/bash
# Double-click to start. Installs Echodive the first time.
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/echodive ] || bash install.sh || exit 1
exec .venv/bin/echodive app
