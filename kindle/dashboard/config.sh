# Innstillinger for dashboardet på Kindle-en.

# Adressen til dashboard-bildet på GitHub Pages.
DASH_URL="https://shift-loc.github.io/kindle-dashboard/DIN_HEMMELIGE_TOKEN.png"

# Dashboard vises fra DAY_START til DAY_END (hele timer, lokal tid).
# Utenfor dette tidsrommet vises bilder.
DAY_START=8
DAY_END=20

# På dagtid vises ett bilde hver time fra dette minuttet og ut timen (55 = 5 minutter).
DAY_PHOTO_MINUTE=55

# Om kvelden og natten byttes bildet hvert NIGHT_PHOTO_MINUTES minutt.
NIGHT_PHOTO_MINUTES=60

# Full skjermoppfrisking (blink) for hver N-te dashboard-oppdatering, mot skyggebilder.
FULL_REFRESH_EVERY=4

# Varsle om lavt batteri på skjermen under denne prosenten.
LOW_BATTERY=15

# Norsk tid med sommertid (POSIX-format, krever ingen tidssonefiler).
TZ="CET-1CEST,M3.5.0,M10.5.0/3"
export TZ
