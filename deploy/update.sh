#!/bin/sh
# Update the FreezeTag screen to the latest main and restart it.
# Installed as `freezetag-update` (see README). Run as the Pi user, over SSH or on the Pi.
set -e
cd "$(dirname "$(readlink -f "$0")")/.."

before=$(git rev-parse HEAD)
reqs_before=$(cat requirements*.txt | sha256sum)
git fetch -q origin main
if [ "$(git rev-parse --abbrev-ref HEAD)" != main ]; then
  git checkout -q -B main origin/main
  git branch -q --set-upstream-to=origin/main main
else
  git merge -q --ff-only origin/main
fi
after=$(git rev-parse HEAD)

if [ "$(cat requirements*.txt | sha256sum)" != "$reqs_before" ]; then
  echo "Requirements changed; installing"
  venv/bin/pip install -q -r requirements-pi.txt
fi

if [ "$before" = "$after" ]; then
  echo "Already up to date ($(git log -1 --format='%h %s'))"
else
  echo "Updated to $(git log -1 --format='%h %s')"
fi

# The kiosk's ~/.xinitrc loop restarts the app within a few seconds.
if pkill -f "python -m freezetag_pi"; then
  sleep 5
  if pgrep -f "python -m freezetag_pi" >/dev/null; then
    echo "Restarted the app"
  else
    echo "The app didn't come back. Check the screen, or run ./run.sh to see the error." >&2
    exit 1
  fi
else
  echo "The app wasn't running; it will use the new code next time it starts"
fi
