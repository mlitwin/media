# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["librosa>=0.10", "numpy"]
# ///
"""Check each transfer's pitch (and so its playback speed) against the written key.

Usage: uv run scripts/pitch_check.py <collection> [--report]

--report rewrites the Markdown from the saved JSON without reanalyzing.

Reads originals/<collection>/ and keys/<collection>.json, which gives the written
key of each recording whose key is known ("D major", "G minor", ...), and the
pairs suspected to be one performance issued twice. Writes
reports/<collection>-pitch.json and reports/<collection>-pitch.md.

For each recording:
- tuning: offset of the music from the A440 equal-tempered grid, in cents
  (librosa.estimate_tuning on the harmonic part of the signal);
- shift: semitones between the written key and the key the recording sounds in,
  keeping the written mode (chroma correlated with Krumhansl-Kessler profiles);
- final_shift: the same, from the final chord (chroma of the last 4 s of music;
  pieces end on the tonic). Key estimates on these recordings are unreliable:
  the profile method often lands a fourth or fifth away. A shift is only
  trusted when both methods give it, and only when it is 0, 1 or 2 semitones:
  both methods also go wrong together by a third, fourth or fifth;
- deviation = 100 * shift + tuning: how far the transfer sounds from the written
  pitch at A440. Period pitch standards ran from about A435 to A452, roughly
  -35 to +50 cents. Outside that, either the transfer speed is off or the
  performers transposed; a whole-semitone shift with small tuning is more likely
  a transposed arrangement, an odd number of cents more likely speed.

For each pair: the two recordings' chroma are aligned by DTW, and the speed
ratio (seconds of b per second of a) is measured over 15 s windows along the
path. One performance issued twice keeps a constant ratio (interquartile spread
around 0.003 on the known reissue); two performances wander (0.04 for two takes
by one violinist). For one performance, the ratio also predicts the pitch
difference, -1200 log2(ratio) cents, which the tuning measurements can confirm.
"""
import json
import pathlib
import subprocess
import sys

import librosa
import numpy as np

SR = 22050
NOTES = ["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"]
NAMES = {n: i for i, n in enumerate(NOTES)} | {"C#": 1, "Db": 1, "D♭": 1, "D#": 3, "Eb": 3, "D♯": 3, "F#": 6, "Gb": 6,
                                                "G♭": 6, "G#": 8, "Ab": 8, "G♯": 8, "A#": 10, "Bb": 10, "A♯": 10}
# Krumhansl-Kessler key profiles, tonic first.
MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def load(path):
	pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
	                     capture_output=True, check=True).stdout
	return np.frombuffer(pcm, dtype=np.float32)


def analyze(y):
	harm = librosa.effects.harmonic(y)
	tuning = float(librosa.estimate_tuning(y=harm, sr=SR, resolution=0.01))  # fraction of a semitone
	chroma = librosa.feature.chroma_cqt(y=harm, sr=SR, tuning=tuning)
	return tuning, chroma


def key_shift(chroma, key):
	tonic, mode = key.split()
	profile = MAJOR if mode == "major" else MINOR
	mean = chroma.mean(axis=1)
	scores = [np.corrcoef(mean, np.roll(profile, (NAMES[tonic] + s) % 12))[0, 1] for s in range(12)]
	best = int(np.argmax(scores))
	shift = best if best <= 6 else best - 12
	return shift, float(scores[best]), float(scores[0])


def final_shift(y, tuning, key):
	tail = y[-40 * SR:]
	chroma = librosa.feature.chroma_cqt(y=tail, sr=SR, tuning=tuning)
	rms = librosa.feature.rms(y=tail)[0][:chroma.shape[1]]
	end = np.where(rms > 0.4 * np.percentile(rms, 95))[0][-1]
	tonic = int(np.argmax(chroma[:, max(end - int(4 * SR / 512), 0):end + 1].mean(axis=1)))
	shift = (tonic - NAMES[key.split()[0]]) % 12
	return shift - 12 if shift > 6 else shift


def best_key(chroma):
	mean = chroma.mean(axis=1)
	cands = [(np.corrcoef(mean, np.roll(p, t))[0, 1], f"{NOTES[t]} {m}")
	         for t in range(12) for p, m in ((MAJOR, "major"), (MINOR, "minor"))]
	return max(cands)[1]


def align(c1, c2):
	"""Seconds of c2 per second of c1 along the DTW path, and the RMS residual.

	The shorter recording is aligned as a subsequence of the longer, so a side
	that adds another piece (Parlow's 1914 Minuet adds a waltz) still aligns.
	"""
	hop = 512 / SR
	flip = c1.shape[1] > c2.shape[1]
	x, y = (c2, c1) if flip else (c1, c2)
	_, path = librosa.sequence.dtw(X=x, Y=y, metric="cosine", subseq=True)
	path = path[::-1] * hop
	local = []
	for t0 in np.arange(path[0, 0], path[-1, 0] - 15, 5):
		m = (path[:, 0] >= t0) & (path[:, 0] < t0 + 15)
		if m.sum() > 50:
			local.append(np.polyfit(path[m, 0], path[m, 1], 1)[0])
	local = np.array(local)
	ratio = float(np.median(local))
	spread = float(np.subtract(*np.percentile(local, [75, 25])))
	return (1 / ratio if flip else ratio), spread


collection = sys.argv[1]
out = pathlib.Path("reports")
out.mkdir(exist_ok=True)
report_json = out / f"{collection}-pitch.json"
keys = json.loads((pathlib.Path("keys") / f"{collection}.json").read_text())
sources = {e["id"]: e for e in json.loads((pathlib.Path("sources") / f"{collection}.json").read_text())}
orig = pathlib.Path("originals") / collection
results, chromas, pairs = {}, {}, []

for fid, e in ({} if "--report" in sys.argv else sources).items():
	if not (orig / e.get("original", "")).is_file():
		print(fid, "original missing; skipped", flush=True)
		continue
	y = load(orig / e["original"])
	tuning, chroma = analyze(y)
	chromas[fid] = chroma
	r = {"id": fid, "seconds": round(len(y) / SR, 1), "tuning_cents": round(100 * tuning), "sounds": best_key(chroma)}
	if fid in keys["written"]:
		key = keys["written"][fid]
		shift, score, score0 = key_shift(chroma, key)
		fshift = final_shift(y, tuning, key)
		r |= {"written": key, "shift": shift, "final_shift": fshift, "agreed": shift == fshift,
		      "fit": round(score, 2), "fit_unshifted": round(score0, 2),
		      "deviation_cents": round(100 * shift + 100 * tuning)}
	results[fid] = r
	print(fid, r, flush=True)

for a, b, note in [] if "--report" in sys.argv else keys["pairs"]:
	ratio, spread = align(chromas[a], chromas[b])
	pairs.append({"a": a, "b": b, "note": note, "speed_ratio": round(ratio, 3), "ratio_spread": round(spread, 3),
	              "same_performance": spread < 0.01,
	              "predicted_cents": round(-1200 * np.log2(ratio)) if 0.5 < ratio < 2 else None,
	              "tuning_diff_cents": results[b]["tuning_cents"] - results[a]["tuning_cents"],
	              "seconds": [results[a]["seconds"], results[b]["seconds"]]})
	print(pairs[-1], flush=True)

if "--report" in sys.argv:
	saved = json.loads(report_json.read_text())
	results, pairs = {r["id"]: r for r in saved["recordings"]}, saved["pairs"]
else:
	report_json.write_text(json.dumps({"recordings": list(results.values()), "pairs": pairs},
	                                  indent=1, ensure_ascii=False) + "\n")


def flag(r):
	if "deviation_cents" not in r:
		return ""
	if not r["agreed"] or abs(r["shift"]) > 2:
		return "key unclear"
	d = r["deviation_cents"]
	if -35 <= d <= 50:
		return "ok"
	if r["shift"] and abs(r["tuning_cents"]) <= 20:
		return "transposed?"
	return "speed?"


lines = ["# Pitch check: " + collection, "",
         "Deviation is how far the transfer sounds from the written key at A440, in cents.",
         "Period pitch (about A435 to A452) spans roughly -35 to +50 cents.", "",
         "Shift is trusted only where the key-profile and final-chord estimates agree.", "",
         "| id | written | sounds | shift | final-chord shift | tuning ¢ | deviation ¢ | fit | flag |",
         "|---|---|---|---|---|---|---|---|---|"]
for r in results.values():
	if "written" in r:
		lines.append(f"| {r['id']} | {r['written']} | {r['sounds']} | {r['shift']:+d} | {r['final_shift']:+d} | {r['tuning_cents']:+d} | "
		             f"{r['deviation_cents']:+d} | {r['fit']} | {flag(r)} |")
lines += ["", "## Same performance?", "",
          "Same performance when the local speed ratio is steady (spread < 0.01).", "",
          "| a | b | note | speed ratio | spread | same? | predicted ¢ | measured ¢ | seconds |",
          "|---|---|---|---|---|---|---|---|---|"]
for p in pairs:
	pred = "" if p["predicted_cents"] is None else f"{p['predicted_cents']:+d}"
	lines.append(f"| {p['a']} | {p['b']} | {p['note']} | {p['speed_ratio']} | {p['ratio_spread']} | "
	             f"{'yes' if p['same_performance'] else 'no'} | {pred} | {p['tuning_diff_cents']:+d} | "
	             f"{p['seconds'][0]} / {p['seconds'][1]} |")
(out / f"{collection}-pitch.md").write_text("\n".join(lines) + "\n")
