# media

Audio (and later video) for [antoninus.org](https://antoninus.org), served by
GitHub Pages at `https://antoninus.org/media/`. Kept out of the site repo so its
history stays small; this repo's history can be squashed when files are
reprocessed.

Each collection is a directory of published files plus a `manifest.json`
saying where every file came from, its license, and how it was processed.

## Collections

- `classical-cylinders/`: recordings for the post
  [Classical Music: Cylinders and Early Discs](https://antoninus.org/blog/classical-music-cylinders-and-early-discs/).
- `portraits/`: small head-and-shoulders photographs of performers (160×200 JPEG),
  cropped from public domain photographs on Wikimedia Commons. `manifest.json`
  gives each one's Commons page, author, date, credit, license and crop.

## Licenses

Files keep the license of their source, listed per file in `manifest.json`:

- **UCSB Cylinder Audio Archive:** restored transfers © Regents of the University
  of California, licensed [CC BY-NC 2.5](https://creativecommons.org/licenses/by-nc/2.5/).
  Courtesy of the UC Santa Barbara Library. The files here are adapted:
  downmixed to mono, level-adjusted and re-encoded.
- **Library of Congress National Jukebox:** recorded 1925 or earlier; public domain in the US.
- **National Park Service, Thomas Edison NHP:** public domain.
- **Wikimedia Commons:** public domain; see each file page.
- **Internet Archive 78rpm collections** (Gramophone & Typewriter, 1902–04): public domain.

Where no license is stated for a transfer (UCSB's Edison Diamond Discs via DAHR or the Internet
Archive's `edison-recordings` mirror; DogintheManger's restorations), the post marks the figure
`data-no-copy` and plays it from its source. Those recordings are still listed in `sources/` with
`"copy": false`, fetched and pitch-checked, but not published here. DAHR refuses scripted
downloads: fetch its originals in a browser and place them in `originals/` by id.

## Workflow

Requires Python 3 and ffmpeg.

```
python3 -I scripts/extract_sources.py <post-dir> <collection>   # sources/<collection>.json
python3 -I scripts/fetch.py <collection>                         # originals/<collection>/ (gitignored)
python3 -I scripts/process.py <collection> [id ...]              # <collection>/*.m4a + manifest.json
```

- `extract_sources.py` reads a post's `<figure class="recording" id="…">`
  players and records each one's original URL, record page and license.
- `fetch.py` downloads each original once and records its sha256 and size.
  Originals are not committed.
- `process.py` writes mono AAC (64 kbps, AudioToolbox encoder when available),
  moved by one fixed gain to −23 LUFS integrated loudness (EBU R128) so
  recordings from different archives play at matching levels. A fast limiter
  catches click peaks, capped at 6 dB; a file that would need more gets less
  gain. Recordings listed in `speed/<collection>.json` are resampled to correct
  the transfer speed (speed and pitch together), each with its reason. Nothing
  else changes: no noise reduction. Input loudness, peak, gain, limiting and any
  speed correction are kept in the manifest.

```
uv run scripts/pitch_check.py <collection> [--report]            # reports/<collection>-pitch.*
```

- `pitch_check.py` measures each original's tuning against A440 and its key
  against the written key in `keys/<collection>.json`, and tests suspected
  reissues by aligning the two recordings. It needs librosa; `uv run`
  installs it from the script's inline metadata. Findings are in
  `reports/<collection>-pitch-notes.md`.

```
uv run scripts/speed_compare.py <collection> <out-dir>          # a local listening page
```

- `speed_compare.py` aligns flagged recordings with modern references listed in
  `compare/<collection>.json`, measures the pitch difference, and writes
  resampled versions, tempo-matched references and a page that switches between
  them at the same point in the music, for checking corrections by ear.

```
uv run scripts/portraits.py [id ...]                            # portraits/*.jpg + manifest.json
```

- `portraits.py` reads `sources/portraits.json` (id, name, page link, Commons
  file), fetches a 1200px rendering of each file into `originals/portraits/`,
  finds the face with OpenCV's frontal-face detector and crops 4:5 head and
  shoulders around it. An entry's `"crop"` (`[x, y, w, h]` as fractions) or
  `"crop": "full"` overrides the detector, for photographs where it finds
  wallpaper instead. Check `originals/portraits/contact.jpg`, a sheet of every
  crop, after a run.

In the post, each player lists the copy here first and the original URL as a
fallback `<source>`.
