# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["librosa>=0.10", "numpy"]
# ///
"""Build a listening page for checking transfer speeds by ear.

Usage: uv run scripts/speed_compare.py <collection> <out-dir>

Reads compare/<collection>.json. For each item writes, under <out-dir>/audio/:
- the published copy of the recording (<collection>/<id>.m4a);
- the recording resampled by each "adjust" amount in cents, speed and pitch
  together, as a turntable or cylinder machine would play it faster or slower;
- each reference recording, time-stretched (pitch kept) to the recording's tempo.
Then <out-dir>/data.json and <out-dir>/index.html (from compare/page.html).

References are aligned to the recording by DTW on chroma, trying all twelve
transpositions. The best one, with the two tunings, gives the recording's pitch
relative to the reference in cents: a direct measurement where the key-profile
estimates in pitch_check.py are not reliable. The alignment also gives a time
map, so the page can switch tracks at the same point in the music.

References are downloaded once to originals/references/.
"""
import json
import pathlib
import re
import subprocess
import sys
import urllib.parse
import urllib.request

import librosa
import numpy as np

SR = 22050
HOP = 512
POOL = 4  # chroma frames averaged per DTW step, about 93 ms
UA = "antoninus.org-media/1.0 (https://antoninus.org; reference recording for a listening comparison)"
TARGET_LUFS = -23
NOTES = {"C": 0, "C♯": 1, "D": 2, "E♭": 3, "E": 4, "F": 5, "F♯": 6, "G": 7, "A♭": 8, "A": 9, "B♭": 10, "B": 11}

collection, out = sys.argv[1], pathlib.Path(sys.argv[2])
config = json.loads((pathlib.Path("compare") / f"{collection}.json").read_text())
audio = out / "audio"
audio.mkdir(parents=True, exist_ok=True)
refdir = pathlib.Path("originals") / "references"
refdir.mkdir(parents=True, exist_ok=True)


def ffmpeg(*args):
	return subprocess.run(["ffmpeg", "-v", "error", "-y", *args], capture_output=True, check=True, text=True)


def load(path):
	pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
	                     capture_output=True, check=True).stdout
	return np.frombuffer(pcm, dtype=np.float32)


def loudness(path, filters):
	err = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", filters + ",loudnorm=print_format=json",
	                      "-f", "null", "-"], capture_output=True, text=True).stderr
	m = json.loads(re.findall(r"\{[^{}]*\}", err)[-1])
	return float(m["input_i"]), float(m["input_tp"])


def encode(src, dst, filters):
	"""Mono AAC at the collection's loudness; one fixed gain, kept 1 dB under full scale."""
	filters = "aformat=channel_layouts=mono," + filters
	i, tp = loudness(src, filters)
	gain = min(TARGET_LUFS - i, -1 - tp)
	ffmpeg("-i", str(src), "-af", f"{filters},volume={gain:.2f}dB", "-ar", "44100", "-c:a", "aac", "-b:a", "128k",
	       "-movflags", "+faststart", str(dst))


def atempo(factor):
	parts = []
	while factor > 2:
		parts.append(2.0)
		factor /= 2
	while factor < 0.5:
		parts.append(0.5)
		factor /= 0.5
	return ",".join(f"atempo={f:.5f}" for f in parts + [factor])


def fetch(name, ref):
	ext = pathlib.Path(urllib.parse.urlparse(ref["url"]).path).suffix
	path = refdir / f"{name}{ext}"
	if not path.exists():
		req = urllib.request.Request(ref["url"], headers={"User-Agent": UA})
		with urllib.request.urlopen(req) as r:
			path.write_bytes(r.read())
	return path


def analyze(y):
	harm = librosa.effects.harmonic(y)
	tuning = float(librosa.estimate_tuning(y=harm, sr=SR, resolution=0.01))
	chroma = librosa.feature.chroma_cqt(y=harm, sr=SR, tuning=tuning, hop_length=HOP)
	n = chroma.shape[1] // POOL
	return tuning, chroma[:, :n * POOL].reshape(12, n, POOL).mean(axis=2)


def align(ca, cb):
	"""Best transposition of a against b, and the time map (seconds of a, seconds of b).

	Rolling a's chroma by -k to match b means a sounds k semitones above b. The
	shorter recording is aligned as a subsequence of the longer.
	"""
	step = HOP * POOL / SR
	results = []
	for k in range(12):
		x = np.roll(ca, -k, axis=0)
		flip = x.shape[1] > cb.shape[1]
		q, r = (cb, x) if flip else (x, cb)
		# Steps of (1,1), (1,2), (2,1) keep the local tempo ratio between 1/2 and 2: with the
		# default unit steps one recording can collapse onto a few seconds of the other.
		D, wp = librosa.sequence.dtw(X=q, Y=r, metric="cosine", subseq=True,
		                             step_sizes_sigma=np.array([[1, 1], [1, 2], [2, 1]]))
		cost = D[wp[0, 0], wp[0, 1]] / len(wp)
		wp = wp[::-1][:, ::-1] if flip else wp[::-1]
		results.append((cost, k, wp))
	results.sort(key=lambda t: t[0])
	cost, k, wp = results[0]
	k = k - 12 if k > 6 else k
	ta, tb = wp[:, 0] * step, wp[:, 1] * step
	# One b time per a time, then monotonic, sampled every half second.
	grid = np.arange(ta[0], ta[-1], 0.5)
	tmap = np.maximum.accumulate(np.interp(grid, ta, tb))
	tempo = float((tb[-1] - tb[0]) / (ta[-1] - ta[0]))
	margin = float(results[1][0] / cost)
	return k, tempo, margin, grid, tmap


items = []
for item in config["items"]:
	pid = item["primary"]
	src = pathlib.Path(collection) / f"{pid}.m4a"
	y = load(src)
	t_p, c_p = analyze(y)
	tonic = NOTES[item["key"].split()[0]]
	tracks = [{"label": f"Published transfer ({pid})", "file": f"audio/{pid}.m4a", "map": None}]
	ffmpeg("-i", str(src), "-c", "copy", str(audio / f"{pid}.m4a"))
	for cents in item["adjust"]:
		r = 2 ** (cents / 1200)
		name = f"{pid}_{cents:+d}c.m4a"
		encode(src, audio / name, f"aresample=44100,asetrate={44100 * r:.3f},aresample=44100")
		# Resampled by r: it plays r times as fast, so its time t is primary time t * r.
		tracks.append({"label": f"Speed {(r - 1) * 100:+.1f}% ({cents:+d} cents)", "file": f"audio/{name}",
		               "map": {"linear": 1 / r}})
	measures = []
	for oid in item.get("others", []):
		osrc = pathlib.Path(collection) / f"{oid}.m4a"
		t_o, c_o = analyze(load(osrc))
		k, tempo, margin, grid, tmap = align(c_p, c_o)
		ffmpeg("-i", str(osrc), "-c", "copy", str(audio / f"{oid}.m4a"))
		tracks.append({"label": f"Published transfer ({oid})", "file": f"audio/{oid}.m4a",
		               "map": {"t": grid.round(2).tolist(), "u": tmap.round(2).tolist()}})
		measures.append({"against": oid, "cents": round(100 * (k + t_p - t_o)), "tempo": round(tempo, 3),
		                 "margin": round(margin, 3)})
	for name in item["refs"]:
		ref = config["references"][name]
		path = fetch(name, ref)
		t_r, c_r = analyze(load(path))
		k, tempo, margin, grid, tmap = align(c_p, c_r)
		# tempo = reference seconds per primary second; atempo by it brings the reference to the primary's pace.
		# Outside 1/2..2 the alignment has failed: keep the reference as recorded.
		if not 0.5 <= tempo <= 2:
			print(item["slug"], name, "alignment failed, tempo", round(tempo, 3), flush=True)
			tempo = 1.0
		encode(path, audio / f"{name}.m4a", atempo(tempo))
		tracks.append({"label": f"Reference, tempo matched: {ref['label']}", "file": f"audio/{name}.m4a",
		               "license": ref["license"], "record": ref["record"],
		               "map": {"t": grid.round(2).tolist(), "u": (tmap / tempo).round(2).tolist()}})
		measures.append({"against": ref["label"], "cents": round(100 * (k + t_p - t_r)), "tempo": round(tempo, 3),
		                 "margin": round(margin, 3), "ref_tuning": round(100 * t_r)})
	items.append({"slug": item["slug"], "title": item["title"], "key": item["key"], "tonic": tonic,
	              "tuning": round(100 * t_p), "measures": measures, "tracks": tracks})
	print(item["slug"], round(100 * t_p), measures, flush=True)

(out / "data.json").write_text(json.dumps({"items": items}, ensure_ascii=False, indent=1) + "\n")
(out / "index.html").write_text((pathlib.Path("compare") / "page.html").read_text())
