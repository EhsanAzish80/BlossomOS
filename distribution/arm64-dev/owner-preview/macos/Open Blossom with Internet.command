#!/bin/zsh
set -eu
cd -- "$(dirname -- "$0")"
exec /usr/bin/python3 -B ./support/launch.py --network
