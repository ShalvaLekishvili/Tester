#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
echo "Rebuilding this project with Python 3.12. Kali's system Python will not be changed."
exec ./install-linux.sh
