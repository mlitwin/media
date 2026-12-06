"""Make the published files from the originals: mono, loudness-normalized AAC.

Usage: python3 -I scripts/process.py <collection> [id ...]

For each original in originals/<collection>/ writes <collection>/<id>.m4a:
- downmixed to mono (all sources are mono recordings);
- raised or lowered by one fixed gain to TARGET_LUFS integrated loudness
  (EBU R128, measured by ffmpeg loudnorm), so players on one page match.
  loudnorm's own second pass is not used: when the gain would push peaks past
  its limit it switches to dynamic mode, which compresses the music. Instead,
  a fast peak limiter at PEAK_DB catches the instants that would clip; on these
  records they are mostly clicks, 15-20 dB above the music. Limiting is capped
  at MAX_LIMIT_DB; a file that would need more gets less gain and ends below
  the target. Gain and limiting are recorded per file;
- for recordings listed in speed/<collection>.json, resampled by the given
  number of cents: speed and pitch change together, correcting a transfer made
  at the wrong speed. Each correction is checked by ear (see
  scripts/speed_compare.py) and recorded with its reason;
- encoded as AAC at BITRATE (AudioToolbox when available).
Measurements go to <collection>/manifest.json with each file's source and license.
Sources listed with "copy": false play from their source: any old copy and manifest entry
for them is removed.
"""
import json
import pathlib
import re
import subprocess
import sys

# -23 LUFS is EBU R128's broadcast target and close to the sources' median.
TARGET_LUFS, TRUE_PEAK, LRA = -23.0, -1.5, 18.0
PEAK_DB, MAX_LIMIT_DB = -2.0, 6.0
LIMITER = "attack=1:release=10:level=disabled"
# Downmix first, inside the filter chain, so loudness is measured on the mono
# signal we publish (`-ac 1` would downmix after the filters).
MONO = "aformat=channel_layouts=mono"
BITRATE = "64k"
RATE = "44100"

collection, only = sys.argv[1], set(sys.argv[2:])
sources = {e["id"]: e for e in json.loads((pathlib.Path("sources") / f"{collection}.json").read_text())}
outdir = pathlib.Path(collection)
outdir.mkdir(exist_ok=True)
manifest_path = outdir / "manifest.json"
manifest = {e["id"]: e for e in json.loads(manifest_path.read_text())} if manifest_path.exists() else {}
speed_path = pathlib.Path("speed") / f"{collection}.json"
speeds = json.loads(speed_path.read_text()) if speed_path.exists() else {}

encoders = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
CODEC = "aac_at" if " aac_at " in encoders else "aac"


def loudnorm(extra=""):
	return f"loudnorm=I={TARGET_LUFS}:TP={TRUE_PEAK}:LRA={LRA}{extra}"


def measure(path):
	err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
	                      "-af", MONO + "," + loudnorm(":print_format=json"), "-f", "null", "-"],
	                     capture_output=True, text=True).stderr
	return json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", err).group(0))


for fid, e in sources.items():
	if not e.get("copy", True):
		if manifest.pop(fid, None):
			(outdir / f"{fid}.m4a").unlink(missing_ok=True)
			print(fid, "not copied; removed")
		continue
	if only and fid not in only:
		continue
	src = pathlib.Path("originals") / collection / e["original"]
	out = outdir / f"{fid}.m4a"
	m = measure(src)
	gain = TARGET_LUFS - float(m["input_i"])
	gain = min(gain, PEAK_DB + MAX_LIMIT_DB - float(m["input_tp"]))
	over = float(m["input_tp"]) + gain - PEAK_DB
	chain = f"{MONO},volume={gain:.2f}dB,alimiter=limit={10 ** (PEAK_DB / 20):.4f}:{LIMITER}"
	speed = speeds.get(fid)
	if speed:
		# Play RATE * ratio samples a second as RATE: faster (and higher) by ratio.
		ratio = 2 ** (speed["cents"] / 1200)
		chain = f"aresample={RATE},asetrate={int(RATE) * ratio:.3f},aresample={RATE}," + chain
	r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-y", "-i", str(src), "-af", chain,
	                    "-ar", RATE, "-c:a", CODEC, "-b:a", BITRATE, "-movflags", "+faststart", str(out)],
	                   capture_output=True, text=True)
	if r.returncode:
		print("FAILED", fid, r.stderr[-500:])
		continue
	manifest[fid] = {
		"id": fid, "file": out.name, "source": e["url"], "record": e["record"], "license": e["license"],
		"original_sha256": e["sha256"],
		"processing": (f"speed {(ratio - 1) * 100:+.1f}% ({speed['cents']:+d} cents), " if speed else "")
		              + f"mono, {gain:+.1f} dB to {TARGET_LUFS} LUFS, peaks limited at {PEAK_DB} dBFS, AAC {BITRATE}",
		"input_lufs": float(m["input_i"]), "input_true_peak": float(m["input_tp"]),
		"gain_db": round(gain, 2), "limited_db": round(max(over, 0), 2),
		"output_lufs_est": round(float(m["input_i"]) + gain, 2),
		"bytes": out.stat().st_size,
	}
	if speed:
		manifest[fid] |= {"speed_cents": speed["cents"], "speed_ratio": round(ratio, 5), "speed_reason": speed["reason"]}
	print(fid, m["input_i"], "LUFS", f"gain {gain:+.1f} dB, limited {max(over, 0):.1f} dB", out.stat().st_size)

manifest_path.write_text(json.dumps(sorted(manifest.values(), key=lambda e: e["id"]), indent=1, ensure_ascii=False) + "\n")
