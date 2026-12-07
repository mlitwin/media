# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["opencv-python-headless>=4.8,<5", "numpy", "pillow>=10"]
# ///
"""Make small head-and-shoulders portraits of performers from Wikimedia Commons.

Usage: uv run scripts/portraits.py [id ...]

Reads sources/portraits.json: for each performer an id, name, a link to their
page (Wikipedia, else Wikidata; may be empty) and a Commons file name. Fetches
a 1200px rendering of each file into originals/portraits/ (not in git; Commons
renders TIFFs as JPEG), with the file's license, author, date and credit from
its Commons page.

Crops 4:5 around the face found by OpenCV's frontal-face detector, so a
full-length studio photograph becomes head and shoulders. An entry's "crop"
([x, y, w, h] as fractions of the image) overrides the detector; "crop": "full"
keeps the whole image, center-cropped to 4:5. Writes portraits/<id>.jpg at
160x200 and portraits/manifest.json, and originals/portraits/contact.jpg, a
sheet of every crop with its id, for checking by eye.
"""
import json
import pathlib
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import re

import cv2
from PIL import Image, ImageDraw

UA = "antoninus.org-media/1.0 (https://antoninus.org; one-time copy for a blog post)"
API = "https://commons.wikimedia.org/w/api.php"
SIZE = (160, 200)
src = pathlib.Path("sources/portraits.json")
entries = json.loads(src.read_text())
only = set(sys.argv[1:])
orig = pathlib.Path("originals/portraits")
orig.mkdir(parents=True, exist_ok=True)
out = pathlib.Path("portraits")
out.mkdir(exist_ok=True)
cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")


def commons(name):
	query = dict(action="query", titles="File:" + name, prop="imageinfo", iiprop="url|size|extmetadata",
	             iiurlwidth=1200, format="json", redirects=1)
	req = urllib.request.Request(API + "?" + urllib.parse.urlencode(query), headers={"User-Agent": UA})
	page = next(iter(json.load(urllib.request.urlopen(req))["query"]["pages"].values()))
	info = page["imageinfo"][0]
	meta = info["extmetadata"]

	def text(key):
		return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", meta.get(key, {}).get("value", ""))).strip()

	# Small originals have no larger rendering; use the file itself.
	url = info["thumburl"] if info["width"] > 1200 else info["url"]
	return url, dict(page=info["descriptionurl"], license=text("LicenseShortName"), author=text("Artist"),
	                 date=text("DateTimeOriginal"), credit=text("Credit")[:300])


def face_box(img):
	gray = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
	h, w = gray.shape
	faces = cascade.detectMultiScale(gray, 1.1, 6, minSize=(max(12, w // 30), max(12, w // 30)))
	if len(faces) == 0:
		return None
	# The largest face is the sitter; small hits are usually wallpaper or lace.
	return max(faces, key=lambda f: f[2] * f[3])


def crop_box(img, e):
	h, w = img.shape[:2]
	spec = e.get("crop")
	if spec == "full":
		box = (0, 0, w, h)
	elif spec:
		box = (spec[0] * w, spec[1] * h, spec[2] * w, spec[3] * h)
	else:
		f = face_box(img)
		if f is None:
			print("NO FACE", e["id"], "- add a crop")
			box = (0, 0, w, h * 0.6)
		else:
			fx, fy, fw, fh = f
			# Head and shoulders: about 2.6 face-heights tall, face in the upper third.
			ch = fh * 2.6
			box = (fx + fw / 2 - ch * 0.4, fy - fh * 0.55, ch * 0.8, ch)
	# Fit 4:5 inside the box, then keep it inside the image.
	x, y, bw, bh = box
	if bw / bh > 0.8:
		x += (bw - bh * 0.8) / 2
		bw = bh * 0.8
	else:
		y += (bh - bw / 0.8) / 4
		bh = bw / 0.8
	if bw > w:
		bw, bh = w, w / 0.8
	if bh > h:
		bw, bh = h * 0.8, h
	x = min(max(x, 0), w - bw)
	y = min(max(y, 0), h - bh)
	return int(x), int(y), int(x + bw), int(y + bh)


manifest_path = out / "manifest.json"
manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
sheet = []
for e in entries:
	if only and e["id"] not in only:
		continue
	path = orig / (e["id"] + ".jpg")
	url, meta = commons(e["file"])
	if not path.exists():
		tmp = path.with_suffix(".part")
		subprocess.run(["curl", "-sSfL", "--retry", "4", "--retry-delay", "5", "-A", UA, "-o", str(tmp), url], check=True)
		tmp.rename(path)
		time.sleep(1)
	# Read through Pillow: some originals are PNG or GIF despite the .jpg name.
	pil = Image.open(path).convert("RGB")
	img = cv2.cvtColor(__import__("numpy").asarray(pil), cv2.COLOR_RGB2BGR)
	box = crop_box(img, e)
	pil.crop(box).resize(SIZE, Image.LANCZOS).save(out / (e["id"] + ".jpg"), quality=82, optimize=True, progressive=True)
	manifest[e["id"]] = dict(name=e["name"], link=e["link"], file=e["file"], **meta, crop=list(box),
	                         source_size=list(pil.size), output=f"{e['id']}.jpg")
	sheet.append(e["id"])
	print(e["id"], box, meta["license"])

manifest_path.write_text(json.dumps(dict(sorted(manifest.items())), indent=1, ensure_ascii=False) + "\n")

cols = 10
rows = -(-len(sheet) // cols)
contact = Image.new("RGB", (cols * SIZE[0], rows * (SIZE[1] + 16)), "white")
draw = ImageDraw.Draw(contact)
for i, pid in enumerate(sheet):
	x, y = (i % cols) * SIZE[0], (i // cols) * (SIZE[1] + 16)
	contact.paste(Image.open(out / f"{pid}.jpg"), (x, y))
	draw.text((x + 4, y + SIZE[1] + 2), pid, fill="black")
contact.save(orig / "contact.jpg", quality=85)
