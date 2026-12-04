#!/bin/sh
# Leser av systeminformasjon (endrer ingenting) og lagrer den i logs/systemsjekk.txt.
OUT=/mnt/us/dashboard/logs/systemsjekk.txt
mkdir -p /mnt/us/dashboard/logs
{
  echo "== tid";      date; date -u
  echo "== firmware"; cat /etc/prettyversion.txt 2>&1
  echo "== ota (skal hete .bck etter Rename)"; ls -la /usr/bin/otaupd* /usr/bin/otav3* 2>&1
  echo "== rtc"
  ls -la /sys/class/rtc/ 2>&1
  for r in /sys/class/rtc/rtc*; do
    w=nei; [ -w "$r/wakealarm" ] && w=ja
    echo "$r: navn=$(cat "$r/name" 2>/dev/null) wakealarm=$(cat "$r/wakealarm" 2>/dev/null) skrivbar=$w"
  done
  ls -la /sys/devices/platform/mxc_rtc.0/ 2>&1 | head -5
  echo "== mount"; mount 2>&1 | grep -E " /mnt/| /var/tmp| /tmp" 
  echo "== power/state"; cat /sys/power/state 2>&1
  echo "== wifi"
  echo "wirelessEnable=$(lipc-get-prop com.lab126.cmd wirelessEnable 2>&1)"
  echo "cmState=$(lipc-get-prop com.lab126.wifid cmState 2>&1)"
  echo "== batteri"
  echo "battLevel=$(lipc-get-prop com.lab126.powerd battLevel 2>&1)"
  echo "isCharging=$(lipc-get-prop com.lab126.powerd isCharging 2>&1)"
  lipc-get-prop com.lab126.powerd status 2>&1 | head -15
  echo "== verktøy"
  for c in eips fbink setsid nohup hwclock awk ping sqlite3 initctl; do
    printf '%s: ' "$c"; command -v "$c" 2>/dev/null || echo mangler
  done
  ls -la /mnt/us/libkh/bin/ 2>&1
  echo "== oppstartsjobber"
  ls /etc/upstart 2>&1 | grep -iE "framework|gui|powerd|webreader"
  ls -la /etc/init.d/framework 2>&1
  initctl list 2>&1 | grep -iE "framework|powerd|gui" | head
  echo "== skjerm"; eips -i 2>&1 | head -25
  echo "== maskin"; id; uname -a; grep -iE "model|hardware|processor" /proc/cpuinfo 2>&1 | head -5; free 2>&1
} > "$OUT" 2>&1
eips 2 36 "Systemsjekk lagret i dashboard/logs" >/dev/null 2>&1
exit 0
