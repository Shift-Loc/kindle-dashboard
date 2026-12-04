#!/bin/bash
# Oppdater Kindle-bilder
# Dobbeltklikk når Kindle-en er koblet til Mac-en.
# Konverterer bildene i "bilder-inn" på Kindle-en til 600x800 i 16 gråtoner,
# legger dem i dashboard/bilder, og flytter originalene til Mac-en.

KINDLE="${KINDLE_ROOT:-/Volumes/Kindle}"
INN="$KINDLE/bilder-inn"
UT="$KINDLE/dashboard/bilder"
APP="${KINDLE_APPDIR:-$HOME/Library/Application Support/Kindle-bilder}"
ORIG="${KINDLE_ORIGDIR:-$HOME/Pictures/Kindle-bilder originaler}"

slutt() { echo; echo "$1"; echo; echo "Du kan lukke dette vinduet."; exit "${2:-0}"; }

clear
echo "Oppdater Kindle-bilder"
echo "======================"
[ -d "$KINDLE" ] || slutt "Fant ikke Kindle-en. Koble den til med kabel og prøv igjen." 1
mkdir -p "$INN" "$UT"

antall=$(find "$INN" -type f ! -name '._*' \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' -o -iname '*.tif' -o -iname '*.tiff' -o -iname '*.heic' -o -iname '*.heif' -o -iname '*.webp' \) | wc -l | tr -d ' ')
if [ "$antall" = 0 ]; then
  slutt "Ingen nye bilder i bilder-inn. Dra JPG-er dit i Finder og dobbeltklikk meg igjen.
Kindle-en har nå $(ls "$UT" 2>/dev/null | grep -i '\.png$' | grep -vc '^\._') bilder."
fi
echo "Fant $antall nye bilder."

# Python med Pillow i et eget miljø på Mac-en (opprettes første gang, trenger nett).
if ! python3 -c 'import sys' >/dev/null 2>&1; then
  slutt "Python 3 mangler. Kjør  xcode-select --install  i Terminal, og prøv igjen etterpå." 1
fi
if [ ! -x "$APP/venv/bin/python" ] || ! "$APP/venv/bin/python" -c 'import PIL' >/dev/null 2>&1; then
  echo "Første gang: installerer bildeverktøy (tar et minutt) ..."
  mkdir -p "$APP"
  python3 -m venv "$APP/venv" || slutt "Klarte ikke å lage Python-miljø." 1
  "$APP/venv/bin/python" -m pip install --quiet --upgrade pip >/dev/null 2>&1
  "$APP/venv/bin/python" -m pip install --quiet pillow || slutt "Klarte ikke å installere Pillow. Er Mac-en på nett?" 1
  "$APP/venv/bin/python" -m pip install --quiet pillow-heif >/dev/null 2>&1 || true
fi

cat > "$APP/lag_kindlebilder.py" <<'KINDLE_PY_EOF'
#!/usr/bin/env python3
"""
Gjør vanlige bilder klare for Kindle-skjermen: 600x800, 16 gråtoner, Floyd-Steinberg-dithering.

Bruk:
  python3 lag_kindlebilder.py INNMAPPE UTMAPPE [--fyll] [--roter] [--gamma 0.9] [--bakgrunn hvit|svart]

  --fyll      Beskjær slik at bildet fyller hele skjermen (standard: hele bildet vises, med kant).
  --roter     Snu liggende bilder 90 grader så de blir større på skjermen.
  --gamma     Under 1 gjør mellomtonene lysere (e-ink gjengir dem ofte litt mørkt). Standard 1.0.
  --bakgrunn  Kantfarge når bildet ikke fyller skjermen. Standard hvit.
  --flytt-til Flytt originalene hit etter vellykket konvertering (ellers blir de liggende).
"""
import argparse
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageOps

EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp", ".heic", ".heif"}


def palette16() -> Image.Image:
    pal = Image.new("P", (1, 1))
    levels = [round(i * 255 / 15) for i in range(16)]
    flat = []
    for v in levels:
        flat += [v, v, v]
    flat += [0, 0, 0] * (256 - 16)
    pal.putpalette(flat)
    return pal


def convert(src: Path, dst: Path, size=(600, 800), fill=False, rotate=False, gamma=1.0, bg=255):
    im = Image.open(src)
    im = ImageOps.exif_transpose(im).convert("L")
    if rotate and im.width > im.height:
        im = im.rotate(90, expand=True)
    if gamma != 1.0:
        lut = [round(255 * ((i / 255) ** gamma)) for i in range(256)]
        im = im.point(lut)
    if fill:
        im = ImageOps.fit(im, size, Image.LANCZOS)
    else:
        im = ImageOps.contain(im, size, Image.LANCZOS)
        canvas = Image.new("L", size, bg)
        canvas.paste(im, ((size[0] - im.width) // 2, (size[1] - im.height) // 2))
        im = canvas
    q = im.convert("RGB").quantize(palette=palette16(), dither=Image.Dither.FLOYDSTEINBERG)
    q.convert("L").save(dst, optimize=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("inn")
    ap.add_argument("ut")
    ap.add_argument("--fyll", action="store_true")
    ap.add_argument("--roter", action="store_true")
    ap.add_argument("--gamma", type=float, default=1.0)
    ap.add_argument("--bakgrunn", choices=["hvit", "svart"], default="hvit")
    ap.add_argument("--flytt-til", dest="flytt", default=None)
    a = ap.parse_args()
    try:
        import pillow_heif  # type: ignore
        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    inn, ut = Path(a.inn), Path(a.ut)
    ut.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in inn.rglob("*") if p.suffix.lower() in EXT and not p.name.startswith("._"))
    ok = 0
    for p in files:
        # Filnavn uten mellomrom og spesialtegn, så Kindle-skriptet håndterer dem trygt.
        stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in p.stem)
        try:
            convert(p, ut / f"{stem}.png", fill=a.fyll, rotate=a.roter, gamma=a.gamma,
                    bg=255 if a.bakgrunn == "hvit" else 0)
            ok += 1
            print(f"  {p.name}")
            if a.flytt:
                dest_dir = Path(a.flytt)
                dest_dir.mkdir(parents=True, exist_ok=True)
                dest = dest_dir / p.name
                n = 1
                while dest.exists():
                    dest = dest_dir / f"{p.stem}-{n}{p.suffix}"
                    n += 1
                shutil.move(str(p), str(dest))
        except Exception as e:  # noqa: BLE001
            print(f"Hoppet over {p.name}: {e}", file=sys.stderr)
    print(f"Konverterte {ok} av {len(files)} bilder til {ut}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
KINDLE_PY_EOF

echo
echo "Konverterer:"
# Valgfrie innstillinger i dashboard/bildevalg.txt, f.eks.:  --fyll --gamma 0.9
VALG=$(grep -v '^#' "$KINDLE/dashboard/bildevalg.txt" 2>/dev/null | tr '\n' ' ')
"$APP/venv/bin/python" "$APP/lag_kindlebilder.py" "$INN" "$UT" --flytt-til "$ORIG" $VALG

# Fjern macOS-skyggefiler (._) som Kindle-en ellers ville sett som bilder.
command -v dot_clean >/dev/null 2>&1 && dot_clean -m "$UT" 2>/dev/null
find "$UT" "$INN" -name '._*' -delete 2>/dev/null
sync

totalt=$(ls "$UT" 2>/dev/null | grep -i '\.png$' | grep -vc '^\._')
slutt "Ferdig. Kindle-en har nå $totalt bilder.
Originalene ligger i: $ORIG
Husk å løse ut Kindle-en i Finder før du kobler fra kabelen."
