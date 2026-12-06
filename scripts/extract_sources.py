"""List the recordings in a blog post, with their original audio URLs.

Usage: python3 -I scripts/extract_sources.py <post-dir> <collection>

Reads every index.html under <post-dir>, finds each
<figure class="recording" id="..."> and writes sources/<collection>.json:
one entry per recording id with the original URL to fetch, the record page
(the caption's link) and the license. Sources already pointing at antoninus.org/media/ are
our own copies and are skipped, so this can be rerun after the post switches. Figures marked
data-no-copy (no license stated for the transfer) play from their source: they are listed
with "copy": false, so they are fetched and checked but not published here.
"""
import json
import pathlib
import re
import sys

post, collection = pathlib.Path(sys.argv[1]), sys.argv[2]

UCSB_EDISON = ("Recorded 1925 or earlier (US public domain); UCSB Library transfer, no license stated, "
               "used on the same terms as the UCSB cylinders (CC BY-NC 2.5, courtesy of the UC Santa Barbara Library)")
# Longest matching URL prefix (after the scheme) wins.
LICENSES = {
	"cylinders.s3-us-west-2.amazonaws.com/": "CC BY-NC 2.5 (UC Regents; UCSB Cylinder Audio Archive)",
	"tile.loc.gov/": "Public domain (Library of Congress National Jukebox, recorded 1925 or earlier)",
	"www.nps.gov/": "Public domain (National Park Service, Thomas Edison NHP)",
	"upload.wikimedia.org/": "Public domain (Wikimedia Commons; see the file page)",
	"adp-assets.library.ucsb.edu/": UCSB_EDISON,
	"archive.org/download/edison-": UCSB_EDISON,
	"archive.org/download/78_": "Public domain (Internet Archive 78rpm collections; recorded 1925 or earlier)",
}


def license_for(url):
	rest = url.split("://", 1)[1]
	return LICENSES[max((k for k in LICENSES if rest.startswith(k)), key=len)]


entries = {}
for page in sorted(post.rglob("index.html")):
	html = page.read_text()
	for m in re.finditer(r'<figure class="recording"([^>]*)>(.*?)</figure>', html, re.S):
		attrs, body = m.groups()
		copy = "data-no-copy" not in attrs
		fid = re.search(r'\bid="([^"]+)"', attrs).group(1)
		srcs = [s for s in re.findall(r'<source src="([^"]+)"', body) if "antoninus.org/media/" not in s]
		# Commons: prefer the uploaded original over the MP3 transcode.
		originals = [s for s in srcs if "/transcoded/" not in s]
		url = originals[0] if "upload.wikimedia.org" in srcs[0] and originals else srcs[0]
		links = re.findall(r'<a href="([^"]+)"', re.search(r"<figcaption>.*?</figcaption>", body, re.S).group(0))
		entries[fid] = {
			"id": fid,
			"page": str(page.parent.relative_to(post)) if page.parent != post else "",
			"url": url,
			"record": links[-1].replace("&amp;", "&") if links else None,
			"license": license_for(url) if copy else "Not copied: played from the source (no license stated for the transfer)",
			"copy": copy,
		}

out = pathlib.Path("sources") / f"{collection}.json"
out.parent.mkdir(exist_ok=True)
old = {e["id"]: e for e in json.loads(out.read_text())} if out.exists() else {}
for fid, e in entries.items():
	for k in ("original", "sha256", "bytes"):
		if k in old.get(fid, {}) and old[fid]["url"] == e["url"]:
			e[k] = old[fid][k]
out.write_text(json.dumps(sorted(entries.values(), key=lambda e: e["id"]), indent=1, ensure_ascii=False) + "\n")
print(f"{len(entries)} recordings -> {out}")
