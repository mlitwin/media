# Pitch and speed check: findings

From `scripts/pitch_check.py` (results in `classical-cylinders-pitch.md` and
`.json`). Run on the downloaded originals, not the published AAC copies.

## What the method can and can't tell

- **Tuning** (offset from the A440 grid) is measured reliably, but only within a
  semitone: −40 cents and +60 cents look the same.
- **Key** is the weak part. The key-profile estimate matches the written key for
  only 38 of 119 recordings; it often lands a fourth or fifth away, or on the
  relative major or minor. A final-chord estimate was added as a cross-check.
  The two agree on 63, and agree on the written key for 20. Agreement on a shift
  of a third, fourth or fifth is still often wrong, so only shifts of 0–2
  semitones are trusted.
- **Same performance or not** is reliable. Aligning two recordings and measuring
  the local speed ratio separates reissues (ratio steady within 0.003) from
  separate takes (0.04), and the ratio predicts the pitch difference, which the
  tuning measurement confirms independently.

So the check cannot correct speeds automatically. It finds reissues reliably and
gives a short list to check by ear.

## Confirmed

- **Parlow, Minuet in G:** Blue Amberol 28192 (Cylinder 7635, 1914) is the 1912
  Amberol performance (Cylinder 2271) reissued. Speed ratio 1.009, steady; the
  transfers differ by 15–19 cents.
- **Parlow, Chopin Nocturne:** Blue Amberol 28142 (Cylinder 6108, 1913) is the
  1912 Amberol 28033 performance (Cylinder 2274) reissued. Ratio 1.006, steady.
- **Spalding, Méditation** (control): Blue Amberol 28102 (Cylinder 1070) reissues
  Amberol 28010 (Cylinder 11206), as Edison's numbering says. The two **transfers
  run 2.4% apart in speed** (predicted +41 cents, measured +45): Cylinder 11206
  sounds at about A430, Cylinder 1070 at about A441. Both are near the A435
  standard of the time, so the data can't say which transfer is right, only that
  they disagree.

## To check by ear (against a piano or tuner)

| Recording | Measured | Possible explanation |
|---|---|---|
| Kreisler and Zimbalist, Bach Double Concerto, all three sides (loc-11983, 11986, 11988) | About 90 cents sharp of D minor, consistently | Transfer about 5% fast, or recorded slow. The consistency across three sides makes this the strongest candidate. |
| Kronold, Melody in F, 1905 (cyl-2855) | About 50 cents flat of F | Halfway between F and E: transfer about 3% slow, or low tuning. |
| Kindler, Träumerei, 1916 (loc-17733) | 50 cents flat of F | Same ambiguity. |
| Rachmaninoff, Prelude, Edison Diamond Disc (rachmaninoff-1919) | 37 cents flat (about A431) | Diamond Disc speed. Slightly below period pitch. |
| Van Rooy, Evening Star (cyl-4583) | 44 cents flat (about A429) | Slightly below period pitch. |

## Probably transposed arrangements, not speed

- Kronold's Chopin Nocturne in D (cyl-3435), a semitone below E♭: cello arrangements commonly use D.
- Samuel Gardner's Humoresque in G (cyl-0448), a semitone above G♭.
- Boston String Quartet's Träumerei in E (loc-817669).

## Not trusted

Shifts the two methods agree on but that are musically unlikely: Casals's
Sarabande "in D minor" (loc-751266), the Fifth Symphony's third movement in D
minor (loc-22219), and the noisy Asbury Park home recording (cyl-9982).

## Corrected

`scripts/speed_compare.py` then aligned the flagged recordings with modern
references where free ones exist (Advent Chamber Orchestra for the Bach, Bomsori
Kim for the Méditation): the Bach sides measure +81 to +83 cents against a
reference at A440, and Spalding's Cylinder 11206 −41 cents. The Träumerei
alignment against solo piano failed. Every resampled version was checked by ear
and found right, and the corrections in `speed/classical-cylinders.json` are
applied to the published copies: the Bach sides, Cylinder 11206, Kindler,
Kronold (both raised to the written F), Rachmaninoff and van Rooy.
