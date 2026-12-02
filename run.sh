#!/bin/sh
# Launch the FreezeTag screen with settings from ~/.config/freezetag.env
cd "$(dirname "$0")"
set -a
[ -f "$HOME/.config/freezetag.env" ] && . "$HOME/.config/freezetag.env"
set +a
exec ./venv/bin/python -m freezetag_pi
