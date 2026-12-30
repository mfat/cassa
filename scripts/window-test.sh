#!/bin/bash
# Start Cassa with the given command and check that its window opens and
# stays, with its icons. Needs an X display (xvfb-run) and xdotool; see test-package.sh.
log=$(mktemp)
"$@" > "$log" 2>&1 &
app=$!
for _ in $(seq 120); do
    # Only windows on screen: GTK also has invisible helper windows.
    if xdotool search --onlyvisible --name '^Cassa$' >/dev/null 2>&1; then
        sleep 3   # a crash just after the window opens counts too
        kill -0 "$app" 2>/dev/null || continue
        kill "$app"
        grep -q "Failed to load icon" "$log" && { echo "icons do not load"; break; }
        echo "window OK"; exit 0
    fi
    kill -0 "$app" 2>/dev/null || { echo "Cassa exited before opening its window"; break; }
    sleep 0.5
done
echo "--- output:"; cat "$log"
exit 1
