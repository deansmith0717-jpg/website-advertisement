# DS Digital — advertisement video

A 26-second promo for **dsdigitalia.com**, rendered straight from code: every frame is
drawn with Pillow, encoded with ffmpeg, and scored with the SFX library from the
`video-shotcraft` skill. No browser, no cloud render farm.

| Cut | File | Spec |
| --- | --- | --- |
| Landscape | `out/ds-digital-ad-16x9.mp4` | 1920×1080 · 30fps · 26.0s · H.264 + AAC |
| Vertical | `out/ds-digital-ad-9x16.mp4` | 1080×1920 · 30fps · 26.0s · H.264 + AAC |

Brand base colour `#05080F` is lifted from the DS Digital web manifest; the amber
accent is `#FFC53D`. Type is Sora (headlines), Inter (body) and Instrument Serif
Italic (accent words).

## Render it

```bash
python3 -m pip install --break-system-packages pillow     # one dependency
python3 build.py render 16x9        # → out/ds-digital-ad-16x9.mp4
python3 build.py render 9x16        # → out/ds-digital-ad-9x16.mp4
python3 build.py still 4.6          # single QA frame → out/still-16x9-4.60.png
python3 build.py still 5.2 9x16     # vertical QA frame
```

`FFMPEG=/path/to/ffmpeg` overrides the encoder path (defaults to the static build
used in the sandbox).

## Shot sheet

| # | Time | Scene | On screen |
| --- | --- | --- | --- |
| 1 | 0.0–3.0 | Brand open | DS mark stamps in, wordmark, "DS Technologies · Johannesburg" |
| 2 | 3.0–7.4 | Proposition | "Software that **moves** your business forward." + proof ticks |
| 3 | 7.4–11.4 | Capabilities | Build / Fix / Maintain cards |
| 4 | 11.4–15.4 | Numbers | 14 services, 45 packages, 7 products, 11 builds, 100% code ownership |
| 5 | 15.4–19.2 | Pricing | R4,490 · R18,000 (most requested) · R9,990 |
| 6 | 19.2–22.8 | Products | ScrapFlow (live) + Vigilora (in construction) + the rest of the range |
| 7 | 22.8–26.0 | Call to action | "Tell us what's **slowing** your business down." + contact + how it starts |

## Putting website screenshots in

The video is built from motion graphics only, so it stays sharp at any size. To cut
real screenshots of dsdigitalia.com into it:

1. On your own machine (which can reach the public web):

   ```bash
   npm i puppeteer
   node capture.mjs
   ```

   This writes 2× captures to `assets/shots/` — full pages for `/`, `/services`,
   `/packages`, `/work`, `/software`, a hero close-up, a phone-sized capture, and a
   `layout.json` of element boxes.

2. Tell me which shots you want as the "site reel" (or drop the PNGs straight into
   chat) and I'll add the scene — browser/phone frames, slow push-in, cut on the beat.

The capture script is deliberately standalone: it works against the live site, no
local build required.

## Re-theming

Everything visual is a token near the top of `build.py`:

```python
INK, INK_DEEP      # backgrounds
AMBER, AMBER_DEEP  # the accent that runs through the whole film
TEXT, SOFT, MUTED  # type colours
```

Scene copy lives in the `CAPS`, `STATS` and `PRICES` tables plus the scene functions,
so a copy change never means touching timing.

## Sound

`assets/sfx/` holds 11 Mixkit free-licence SFX (see `assets/sfx/ATTRIBUTION.md` for
the per-file source list). The cue sheet is `SFX_EVENTS` in `build.py`; every cut has a
whoosh, every arrival a pop or sparkle, and the outro lands on riser → impact →
sparkle. Music is deliberately absent — add a track you're licensed to use, or ask for
a built-in bed.
