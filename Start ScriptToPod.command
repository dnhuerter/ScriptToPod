#!/bin/zsh
# Double-click to start ScriptToPod. Keep this window open while working.
cd "${0:A:h}" || exit 1
exec /usr/bin/python3 server/scripttopod.py
