#!/bin/sh
# Stopper dashboardet og starter vanlig Kindle-grensesnitt igjen.
DIR=/mnt/us/dashboard
if [ "$1" != from-loop ] && [ -f "$DIR/cache/dash.pid" ]; then
  kill "$(cat "$DIR/cache/dash.pid")" 2>/dev/null
fi
rm -f "$DIR/cache/dash.pid"
lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null
eips -c >/dev/null 2>&1
eips 2 20 "Starter Kindle igjen ..." >/dev/null 2>&1
start lab126_gui >/dev/null 2>&1 || start framework >/dev/null 2>&1
exit 0
