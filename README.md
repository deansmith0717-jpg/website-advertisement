# DS Digital — advertisement page

A single-page advertisement for **www.dsdigitalia.com**, built as a static site
(no build step, no framework) so it can be previewed instantly and deployed anywhere.

## Run it

```bash
python3 -m http.server 8000
# → http://localhost:8000
```

## Brand tokens

Colours live in one place — the top of `assets/css/styles.css`:

| Token | Value | What it is |
| --- | --- | --- |
| `--ink` | `#05080F` | DS Digital's own theme colour (taken from the live site's web manifest) |
| `--brand` | `#FFC53D` | Accent used across the page and in the DS mark |
| `--brand-deep` | `#E9A62A` | Accent shadow / depth |
| `--text` | `#EEF1F7` | Primary text |
| `--muted` | `#94A0B8` | Secondary text |

Change `--brand` and `--brand-deep` to swap the whole palette.
The mark itself (`assets/img/ds-mark.svg`) has its own gradient stops — update
`#FFD26B`, `#FFC53D` and `#EDA424` there to match a supplied logo file exactly.

## Screenshots

The device frames currently hold **crisp, resolution-independent rebuilds** of the
live pages (homepage, `/services`, `/packages`, mobile) — every word, price and
label is the real content from dsdigitalia.com, so they stay sharp at any size.

To drop in real captures instead, put PNGs in `assets/img/shots/` and replace the
inner `<div class="mini …">…</div>` of the matching `figure.shot` with:

```html
<img src="assets/img/shots/home.png" alt="dsdigitalia.com homepage" />
```

`.shot__viewport` already clips to the frame, so any 16:10 capture sits correctly.

## Structure

```
index.html            all sections, semantic headings (h1 → h2 → h3)
assets/css/styles.css design system + device frames
assets/js/main.js     sticky header, mobile nav, reveals, stat counters
assets/img/ds-mark.svg
vercel.json           static deploy config + cache headers
```
