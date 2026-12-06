"""Download each recording's original once, into originals/ (not in git).

Usage: python3 -I scripts/fetch.py <collection>

Skips files already downloaded. Records each original's sha256 and size in
sources/<collection>.json, so the committed list documents exactly which
bytes the published files were made from.
"""
import hashlib
import json
import pathlib
import subprocess
import sys
import time

collection = sys.argv[1]
UA = "antoninus.org-media/1.0 (https://antoninus.org; one-time copy for a blog post)"
src = pathlib.Path("sources") / f"{collection}.json"
entries = json.loads(src.read_text())
outdir = pathlib.Path("originals") / collection
outdir.mkdir(parents=True, exist_ok=True)


def ext(url):
	return pathlib.PurePosixPath(url.split("?")[0]).suffix.lower()


for e in entries:
	path = outdir / (e["id"] + ext(e["url"]))
	e["original"] = path.name
	if not path.exists():
		tmp = path.with_suffix(path.suffix + ".part")
		r = subprocess.run(["curl", "-sSfL", "--retry", "4", "--retry-delay", "5", "--max-time", "300",
		                    "-A", UA, "-o", str(tmp), e["url"]])
		if r.returncode:
			print("FAILED", e["id"], e["url"])
			continue
		tmp.rename(path)
		time.sleep(0.5)
	data = path.read_bytes()
	e["sha256"] = hashlib.sha256(data).hexdigest()
	e["bytes"] = len(data)
	print(e["id"], len(data))

src.write_text(json.dumps(entries, indent=1, ensure_ascii=False) + "\n")
