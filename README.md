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

## Licenses

Files keep the license of their source, listed per file in `manifest.json`:

- **UCSB Cylinder Audio Archive:** restored transfers © Regents of the University
  of California, licensed [CC BY-NC 2.5](https://creativecommons.org/licenses/by-nc/2.5/).
  Courtesy of the UC Santa Barbara Library. The files here are adapted:
  downmixed to mono, level-adjusted and re-encoded.
- **Library of Congress National Jukebox:** recorded 1925 or earlier; public domain in the US.
- **National Park Service, Thomas Edison NHP:** public domain.
- **Wikimedia Commons:** public domain; see each file page.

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
- `process.py` writes mono AAC (64 kbps, AudioToolbox encoder when available)
  normalized to −18 LUFS integrated loudness, two-pass `loudnorm` with linear
  gain where possible, so recordings from different archives play at matching
  levels. Input loudness and peak are kept in the manifest.

```
uv run scripts/pitch_check.py <collection> [--report]            # reports/<collection>-pitch.*
```

- `pitch_check.py` measures each original's tuning against A440 and its key
  against the written key in `keys/<collection>.json`, and tests suspected
  reissues by aligning the two recordings. It needs librosa; `uv run`
  installs it from the script's inline metadata. Findings are in
  `reports/<collection>-pitch-notes.md`.

In the post, each player lists the copy here first and the original URL as a
fallback `<source>`.
