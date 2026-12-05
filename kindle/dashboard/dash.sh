#!/bin/sh
# Dashboard-løkke for Kindle Basic 2014 (KT2), firmware 5.12.x, jailbreaket.
#
# Dagtid  (DAY_START-DAY_END): dashboard, nytt bilde hentes ved :00 og :30,
#                              ett lokalt bilde vises fra :DAY_PHOTO_MINUTE til hel time.
# Kveld/natt:                  lokale bilder fra bilder/, byttes hvert NIGHT_PHOTO_MINUTES.
# Mellom visningene sover Kindle-en (suspend til RAM) og vekkes av RTC-klokka.
# Trykk på av/på-knappen for å avslutte og gå tilbake til vanlig Kindle.

DIR="$(cd "$(dirname "$0")" && pwd)"
. "$DIR/config.sh"

LOG="$DIR/logs/dash.log"
CACHE="$DIR/cache"
PHOTOS="$DIR/bilder"
mkdir -p "$DIR/logs" "$CACHE" "$PHOTOS"

log() { echo "$(date '+%Y-%m-%d %H:%M:%S') $*" >> "$LOG"; }

# Filer på USB-disken (/mnt/us) kan ikke kjøres direkte. Kopier xh til minnet.
XH=/var/tmp/dash-xh
if ! { cp "$DIR/xh" "$XH" && chmod 755 "$XH"; } 2>/dev/null; then
  XH=/tmp/dash-xh
  cp "$DIR/xh" "$XH" 2>/dev/null; chmod 755 "$XH" 2>/dev/null
fi

# Hold loggen kort.
if [ -f "$LOG" ] && [ "$(wc -c < "$LOG")" -gt 200000 ]; then
  tail -n 500 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
fi

# ------------------------------------------------------------------ planlegging
# plan <sekunder siden midnatt>  ->  setter MODE (dash|photo) og NEXT (sekunder siden midnatt)
plan() {
  p_sod=$1
  p_hour=$(( p_sod - p_sod % 3600 ))
  p_min=$(( (p_sod % 3600) / 60 ))
  p_h=$(( p_sod / 3600 ))
  if [ "$p_h" -ge "$DAY_START" ] && [ "$p_h" -lt "$DAY_END" ]; then
    if [ "$p_min" -ge "$DAY_PHOTO_MINUTE" ]; then
      MODE=photo; NEXT=$(( p_hour + 3600 ))
    elif [ "$p_min" -ge 30 ]; then
      MODE=dash; NEXT=$(( p_hour + DAY_PHOTO_MINUTE * 60 ))
      [ "$DAY_PHOTO_MINUTE" -le 30 ] && NEXT=$(( p_hour + 3600 ))
    else
      MODE=dash; NEXT=$(( p_hour + 1800 ))
      [ "$DAY_PHOTO_MINUTE" -lt 30 ] && NEXT=$(( p_hour + DAY_PHOTO_MINUTE * 60 ))
    fi
  else
    MODE=photo
    p_step=$(( NIGHT_PHOTO_MINUTES * 60 ))
    NEXT=$(( p_sod - p_sod % p_step + p_step ))
    # Ikke sov forbi starten av dagen.
    p_day0=$(( DAY_START * 3600 ))
    if [ "$p_sod" -lt "$p_day0" ] && [ "$NEXT" -gt "$p_day0" ]; then NEXT=$p_day0; fi
  fi
}

# Sekunder siden lokal midnatt. "08" må ikke tolkes som oktaltall.
num() { v=$(echo "$1" | sed 's/^0*//'); echo "${v:-0}"; }
now_sod() {
  set -- $(date '+%H %M %S')
  echo $(( $(num "$1") * 3600 + $(num "$2") * 60 + $(num "$3") ))
}

# ------------------------------------------------------------------ maskinvare
wifi_wait() {
  # Vent opptil $1 sekunder på Wi-Fi med nettforbindelse.
  i=0
  while [ $i -lt "$1" ]; do
    state=$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null)
    if [ "$state" = "CONNECTED" ] && ping -c 1 -W 2 1.1.1.1 >/dev/null 2>&1; then
      WIFI_SECS=$i
      return 0
    fi
    sleep 1; i=$(( i + 1 ))
  done
  return 1
}

GUI_STARTED=0
wifi_on() {
  lipc-set-prop com.lab126.cmd wirelessEnable 1 2>/dev/null
  if wifi_wait 45; then
    [ "$WIFI_SECS" -gt 5 ] && log "Wi-Fi oppe etter ${WIFI_SECS}s"
    return 0
  fi
  log "Wi-Fi ikke oppe etter 45s (cmState=$state); ber om ny tilkobling"
  # 1) Be wpa_supplicant koble til på nytt.
  if command -v wpa_cli >/dev/null 2>&1; then
    wpa_cli -i wlan0 reassociate >/dev/null 2>&1 || wpa_cli reassociate >/dev/null 2>&1
    if wifi_wait 30; then log "Wi-Fi oppe etter ny tilkobling"; return 0; fi
    log "Ny tilkobling hjalp ikke (cmState=$state)"
  fi
  # 2) Start Kindle-grensesnittet kort: da kobler Kindle-en seg til som normalt.
  if [ "$GUI_STARTED" = 0 ] && [ -n "$GUI_STOPPED" ]; then
    log "Starter Kindle-grensesnittet midlertidig for Wi-Fi"
    start lab126_gui >/dev/null 2>&1 || start framework >/dev/null 2>&1
    GUI_STARTED=1
    if wifi_wait 120; then log "Wi-Fi oppe via grensesnittet etter ${WIFI_SECS}s"; return 0; fi
  fi
  log "Wi-Fi kom ikke opp (cmState=$state)"
  return 1
}

# Stopp grensesnittet igjen hvis wifi_on måtte starte det.
gui_restore() {
  if [ "$GUI_STARTED" = 1 ]; then
    stop lab126_gui >/dev/null 2>&1 || stop framework >/dev/null 2>&1
    sleep 3
    eips -c >/dev/null 2>&1
    GUI_STARTED=0
    LAST_MODE=""   # tving full oppfrisking av neste bilde
  fi
}

wifi_off() { lipc-set-prop com.lab126.cmd wirelessEnable 0 2>/dev/null; }

battery() { lipc-get-prop com.lab126.powerd battLevel 2>/dev/null || gasgauge-info -c 2>/dev/null | tr -dc '0-9'; }

# Still klokka fra Date-headeren til GitHub (Kindle-klokka kan stå feil etter lang tid offline).
sync_clock() {
  d=$("$XH" --headers --timeout 20 head "$DASH_URL" 2>/dev/null | grep -i '^date:' | head -n 1)
  [ -z "$d" ] && return 1
  # "date: Thu, 03 Dec 2026 15:00:00 GMT"
  set -- $d
  day=$3; mon=$4; year=$5; time=$6
  m=$(echo "JanFebMarAprMayJunJulAugSepOctNovDec" | awk -v m="$mon" '{print int((index($0,m)+2)/3)}')
  [ "$m" -ge 1 ] 2>/dev/null || return 1
  date -u -s "$(printf '%04d-%02d-%02d %s' "$year" "$m" "$(num "$day")" "$time")" >/dev/null 2>&1 && \
    hwclock -u -w 2>/dev/null
  return 0
}

fetch_dashboard() {
  if ! wifi_on; then return 1; fi
  sync_clock || log "Klarte ikke å stille klokka"
  if "$XH" -d -q --timeout 30 -o "$CACHE/new.png" get "$DASH_URL" 2>>"$LOG"; then
    # PNG starter med \x89PNG
    if head -c 4 "$CACHE/new.png" | grep -q PNG; then
      mv "$CACHE/new.png" "$CACHE/dash.png"
      log "Hentet dashboard"
      return 0
    fi
    log "Nedlastet fil er ikke PNG"
  else
    log "Nedlasting feilet"
  fi
  rm -f "$CACHE/new.png"
  return 1
}

DASH_COUNT=0
LAST_MODE=""
show_dashboard() {
  if [ ! -f "$CACHE/dash.png" ]; then
    eips -c; eips 2 20 "Venter paa dashboard (ingen nettverk?)"; return
  fi
  DASH_COUNT=$(( DASH_COUNT + 1 ))
  if [ "$LAST_MODE" != dash ] || [ $(( DASH_COUNT % FULL_REFRESH_EVERY )) -eq 0 ]; then
    eips -f -g "$CACHE/dash.png" >/dev/null 2>&1
  else
    eips -g "$CACHE/dash.png" >/dev/null 2>&1
  fi
}

pick_photo() {
  last=$(cat "$CACHE/last_photo" 2>/dev/null)
  ls "$PHOTOS" 2>/dev/null | grep -i '\.png$' | grep -v '^\._' > "$CACHE/photos.txt"
  n=$(grep -c . "$CACHE/photos.txt")
  [ "$n" -eq 0 ] && return 1
  tries=0
  while :; do
    r=$(od -An -N2 -tu2 /dev/urandom | tr -d ' ')
    pick=$(sed -n "$(( r % n + 1 ))p" "$CACHE/photos.txt")
    tries=$(( tries + 1 ))
    if [ "$n" -eq 1 ] || [ "$pick" != "$last" ] || [ "$tries" -ge 10 ]; then break; fi
  done
  echo "$pick" > "$CACHE/last_photo"
  echo "$PHOTOS/$pick"
}

show_photo() {
  p=$(pick_photo)
  if [ -n "$p" ]; then
    eips -f -g "$p" >/dev/null 2>&1
    log "Viser bilde $(basename "$p")"
  else
    # Ingen bilder: vis dashboardet i stedet.
    show_dashboard
  fi
}

battery_warning() {
  b=$(battery)
  if [ -n "$b" ] && [ "$b" -lt "$LOW_BATTERY" ] 2>/dev/null; then
    eips 1 38 " Lavt batteri: ${b} %  "
  fi
}

charging() { lipc-get-prop com.lab126.powerd isCharging 2>/dev/null; }

# Sov til target_epoch. Returnerer 1 hvis av/på-knappen ble trykket.
sleep_until() {
  target_epoch=$1
  rtc=""
  for r in /sys/class/rtc/rtc1 /sys/class/rtc/rtc0; do
    [ -w "$r/wakealarm" ] && { rtc=$r; break; }
  done
  fails=0
  while :; do
    remaining=$(( target_epoch - $(date +%s) ))
    [ "$remaining" -le 5 ] && return 0
    if [ -z "$rtc" ] || [ "$fails" -ge 3 ]; then
      log "Suspend virker ikke (rtc=$rtc); vanlig sleep i ${remaining}s"
      sleep "$remaining"
      return 0
    fi
    ch0=$(charging)
    echo 0 > "$rtc/wakealarm"
    echo "+$remaining" > "$rtc/wakealarm"
    sync
    t0=$(date +%s)
    err=$( { echo mem > /sys/power/state; } 2>&1 )
    t1=$(date +%s)
    alarm=$(cat "$rtc/wakealarm" 2>/dev/null)
    left=$(( target_epoch - t1 ))
    if [ $(( t1 - t0 )) -lt 2 ] && [ "$left" -gt 5 ]; then
      # Dvale nektet mens kabelen står i: koblet til en datamaskin (en lader hindrer ikke dvale).
      if echo "$err" | grep -qi busy && [ "$(charging)" = 1 ]; then
        log "Koblet til datamaskin (USB): avslutter dashboardet"
        echo 0 > "$rtc/wakealarm"
        return 1
      fi
      [ -n "$err" ] && log "Dvale feilet: $err"
      # Kom tilbake med en gang; prøv igjen litt senere.
      fails=$(( fails + 1 )); sleep 2; continue
    fi
    fails=0
    if [ -n "$alarm" ] && [ "$left" -gt 5 ]; then
      # Alarmen har ikke gått: noe annet vekket Kindle-en.
      ch1=$(charging)
      if [ "$ch1" != "$ch0" ]; then
        if [ "$ch1" = 1 ]; then
          log "Kabel satt i (lader eller datamaskin): avslutter dashboardet"
          echo 0 > "$rtc/wakealarm"
          return 1
        fi
        log "Kabel tatt ut; sover videre"
        continue
      fi
      log "Vekket av av/på-knappen (${left}s før alarm)"
      echo 0 > "$rtc/wakealarm"
      return 1
    fi
    [ -f "$CACHE/debug" ] && log "Vekket av alarm (wakealarm='$alarm', ${left}s igjen)"
    return 0
  done
}

# ------------------------------------------------------------------ hovedløkke
echo $$ > "$DIR/cache/dash.pid"
log "Starter (batteri $(battery) %)"
lipc-set-prop com.lab126.powerd preventScreenSaver 1 2>/dev/null
# Koble til Wi-Fi, still klokka og hent dashboardet mens Kindle-grensesnittet
# fortsatt kjører: da kobler Kindle-en seg til nettet på vanlig måte.
LAST_FETCH=0
if fetch_dashboard; then LAST_FETCH=$(date +%s); fi
# Slå så av Kindle-grensesnittet mens dashboardet kjører.
stop lab126_gui >/dev/null 2>&1 || stop framework >/dev/null 2>&1
GUI_STOPPED=1
sleep 3
eips -c >/dev/null 2>&1

while true; do
  sod=$(now_sod)
  plan $(( sod + 20 ))   # 20 s slingringsmonn rundt grensene
  now=$(date +%s)
  target=$(( now + NEXT - sod ))

  if [ "$MODE" = dash ]; then
    if [ $(( now - LAST_FETCH )) -ge 300 ] || [ ! -f "$CACHE/dash.png" ]; then
      fetch_dashboard && LAST_FETCH=$(date +%s)
      gui_restore
      # Klokka kan ha blitt stilt; planlegg på nytt.
      sod=$(now_sod); plan $(( sod + 20 )); now=$(date +%s); target=$(( now + NEXT - sod ))
    fi
    show_dashboard
  else
    show_photo
  fi
  battery_warning
  LAST_MODE=$MODE
  log "Modus $MODE, neste vekking om $(( target - $(date +%s) ))s"

  if ! sleep_until "$target"; then
    break
  fi
done

log "Avslutter dashboard"
sh "$DIR/stop.sh" from-loop
