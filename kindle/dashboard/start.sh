#!/bin/sh
# Starter dashboardet (kalles fra KUAL).
DIR=/mnt/us/dashboard
mkdir -p "$DIR/logs" "$DIR/cache"
PID=$(cat "$DIR/cache/dash.pid" 2>/dev/null)
if [ -n "$PID" ] && grep -q "dash.sh" "/proc/$PID/cmdline" 2>/dev/null; then
  exit 0   # kjører allerede
fi
# Løsrevet fra KUAL, siden dash.sh stopper Kindle-grensesnittet som KUAL kjører i.
if command -v setsid >/dev/null 2>&1; then
  setsid sh "$DIR/dash.sh" >> "$DIR/logs/dash.log" 2>&1 < /dev/null &
else
  nohup sh "$DIR/dash.sh" >> "$DIR/logs/dash.log" 2>&1 < /dev/null &
fi
exit 0
