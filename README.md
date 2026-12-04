# Kindle-dashboard for Holmefjord

**Nå:** bildet lages av Vercel i det øyeblikket Kindle-en henter det (`api/dash.py`, adresse `https://<prosjekt>.vercel.app/api/dash?token=DASH_TOKEN`). Innstillingene `DASH_TOKEN` og `CAL_ICS_URLS` ligger som Environment Variables i Vercel. GitHub Actions-oppsettet under er beholdt som reserve.

Gjør en gammel Kindle om til en tavle med dato, kalender, værvarsel fra Yr og overskrifter fra NRK.

Oppsettet har to deler:

1. **Dashboard-bildet** lages av `dashboard/generate.py`. GitHub Actions kjører skriptet hvert 15. minutt på dagtid og publiserer resultatet som ett PNG på GitHub Pages.
2. **Kindle-en** kjører `kindle/dashboard/dash.sh`:
   - **08–20:** dashboard. Nytt bilde hentes ved :00 og :30. Fra :55 til hel time vises et tilfeldig bilde fra `bilder/`.
   - **20–08:** bilder fra `bilder/`, nytt bilde hver hele time.
   - Mellom visningene sover Kindle-en, og Wi-Fi er bare på mens dashboardet hentes.
   - **Trykk på av/på-knappen** for å avslutte og gå tilbake til vanlig Kindle.

Repoet inneholder ingen personlige data. Kalenderadressen ligger som en hemmelighet i GitHub, og bildet publiseres under en tilfeldig adresse som bare Kindle-en kjenner. Bildene dine ligger bare på Kindle-en.

## Del 1: GitHub

1. Lag et **offentlig** repo på GitHub, for eksempel `kindle-dashboard`. (Offentlig fordi GitHub Pages og ubegrensede Actions-minutter er gratis der.)
2. Last opp alt i denne mappen. Mappen `.github` er skjult i Finder; trykk `Cmd + Shift + .` for å vise den, eller lag filen `.github/workflows/dashboard.yml` via *Add file → Create new file* og lim inn innholdet.
3. *Settings → Secrets and variables → Actions → New repository secret*:
   - `DASH_TOKEN`: en lang, tilfeldig tekst som bare du og Kindle-en kjenner (samme som i `dashboard/config.sh` på Kindle-en). Ikke skriv den inn i noen fil i repoet.
   - `CAL_ICS_URLS`: den hemmelige iCal-adressen til kalenderen (se under). Flere kalendere skilles med mellomrom.
4. Valgfritt, under fanen *Variables*:
   - `DASH_SIZE`: standard er `600x800` (Kindle Basic 2014, 7. generasjon). Bruk `1072x1448` for Paperwhite 3, Voyage eller Oasis.
   - `NEWS_FEEDS`: RSS-adresser, f.eks. `https://www.nrk.no/toppsaker.rss https://www.nrk.no/vestland/toppsaker.rss`
   - `NEWS_COUNT`: antall overskrifter (standard 3 på 600x800, 5 på større skjermer).
5. *Settings → Pages → Build and deployment → Source*: velg **GitHub Actions**.
6. *Actions → Kindle-dashboard → Run workflow*. Når den er grønn, ligger bildet på
   `https://BRUKERNAVN.github.io/REPO/DIN_HEMMELIGE_TOKEN.png`

### Hemmelig iCal-adresse fra Google Kalender

Google Kalender på nett → tannhjulet → *Innstillinger* → velg kalenderen under *Innstillinger for mine kalendere* → *Integrer kalender* → **Hemmelig adresse i iCal-format**. Del aldri denne adressen; den gir lesetilgang til hele kalenderen. Lekker den, kan du nullstille den samme sted.

iCloud og Outlook fungerer også, så lenge du har en ICS-lenke (`webcal://` blir gjort om til `https://` automatisk).

## Del 2: Kindle

Krever at Kindle-en er jailbreaket og har KUAL installert.

1. **Slå av automatiske oppdateringer** før Wi-Fi slås på: KUAL → Rename OTA Binaries → Rename.
2. Kopier `kindle/dashboard` til Kindle-ens rot som `dashboard`, og `kindle/extensions/dashboard` til `extensions/dashboard`.
3. Legg `xh` (HTTPS-klient for ARM, fra [kindle-dash-utgivelsen](https://github.com/pascalw/kindle-dash/releases)) i `dashboard/`. Kindle-ens egen nettstøtte er for gammel for dagens HTTPS.
4. Sett riktig `DASH_URL` i `dashboard/config.sh`. Tider og bilderytme stilles også der.
5. Kopier `kindle/Oppdater Kindle-bilder.command` til Kindle-ens rot. **Bilder:** dra vanlige JPG-er inn i mappen `bilder-inn` på Kindle-en og dobbeltklikk *Oppdater Kindle-bilder*. Bildene blir 600x800 i 16 gråtoner, havner i `dashboard/bilder`, og originalene flyttes til `~/Pictures/Kindle-bilder originaler` på Mac-en. Vil du beskjære til full skjerm eller lysne mellomtonene, skriv f.eks. `--fyll --gamma 0.9` i `dashboard/bildevalg.txt`.
6. Slå av flymodus og koble Kindle-en til Wi-Fi én gang. Skriptet slår deretter Wi-Fi av og på selv.
7. KUAL → Dashboard → **Start dashboard**.

Loggen ligger i `dashboard/logs/dash.log` og kan leses når Kindle-en er koblet til Mac-en.

## Test lokalt

```sh
pip install -r requirements.txt
CAL_ICS_FILE=preview/eksempel.ics python dashboard/generate.py   # lager dash.png
DASH_SIZE=600x800 python dashboard/generate.py
```

Værdata: MET Norway (CC BY 4.0). Nyheter: NRK. Skrift: Inter (SIL Open Font License, se `dashboard/fonts/OFL.txt`). `xh` er fra kindle-dash (MIT).
