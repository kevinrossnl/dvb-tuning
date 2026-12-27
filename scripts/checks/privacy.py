#!/usr/bin/env python3
"""Privacy check: no personal details in the repository.

Four rules, over every tracked (and new, not ignored) text file and every file name:

1. Forbidden words. scripts/checks/privacy-hashes.txt holds SHA-256 hashes of SALT + word (lower case), never the words.
   Every token of a file (a run of letters and digits; a domain name also as a whole, besides its labels) is hashed the
   same way; a hit is reported as "forbidden word no. N" with file:line, never the word itself. Whole tokens only: a
   longer token that contains a forbidden word is not a hit. A hash can also be of a phrase of two or three words
   (outside channel data; also across a line break or an underscore): "forbidden phrase no. N". A hash line can
   carry the scope "text": that word is not checked in channel data (feeds, lamedb files, receiver uploads), where
   real channel names may contain it.
2. Private IPv4 addresses (10/8, 172.16/12, 192.168/16). Use the documentation ranges 192.0.2.0/24, 198.51.100.0/24 or
   203.0.113.0/24 in examples.
3. E-mail addresses, except @users.noreply.github.com, @example.org/.com/.net, the reserved test domains (.invalid,
   .test, .example, .localhost) and bot addresses.
4. Public test overview (docs/maintainers/testing-matrix.json, when the repository has it): a need is "needed",
   "waiting" or "available"; whether something was bought or ordered (or when it arrives) is not published.

Deliberate exceptions go in scripts/checks/privacy-allowlist.txt (path glob, rule, value glob, reason).

    python3 scripts/checks/privacy.py              check the repository (exit code 1 on a finding)
    python3 scripts/checks/privacy.py --hash WORD  print the hash line for a new word (add it to privacy-hashes.txt)
    python3 scripts/checks/privacy.py --root DIR   check another directory (the tests use this)

Note: the salt is public, so the hashes keep the words out of sight and out of search results, but anyone who guesses
a word can confirm it. The words themselves must never be written in the repository, a commit message or a log.
"""
import argparse
import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys

SALT = "dvb-xml-privacy-v1:"
HERE = os.path.dirname(os.path.abspath(__file__))
HASHES = os.path.join(HERE, "privacy-hashes.txt")
ALLOWLIST = os.path.join(HERE, "privacy-allowlist.txt")

# Channel data: words with the scope "text" are not checked here (real channel and place names).
DATA_GLOBS = ("inputs/feeds/*", "inputs/receivers/*", "*.lamedb", "*.lamedb5", "*/lamedb", "*/lamedb5", "lamedb",
	"lamedb5", "*/bouquets.*", "*/userbouquet.*")

TOKEN = re.compile(r"[^\W_]+(?:\.[^\W_]+)*")
WORD = re.compile(r"[^\W_]+")
PHRASE = (2, 3)  # phrases of two and three words are checked too (not in channel data)
IPV4 = re.compile(r"(?<![\d.])(?:10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}(?![\d]|\.\d)")
EMAIL = re.compile(r"(?<![\w.%+:/@-])([a-z0-9][a-z0-9._%+\[\]-]*)@([a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,})", re.I)
EMAIL_OK_DOMAINS = ("users.noreply.github.com", "example.org", "example.com", "example.net")
EMAIL_OK_TLDS = (".invalid", ".test", ".example", ".localhost")
EMAIL_OK_ADDRESSES = ("noreply@github.com", "github-actions@github.com", "git@github.com", "git@gitlab.com")


def normal(word):
	"""A word or a phrase as it is hashed: lower case, its runs of letters and digits joined by one space."""
	return " ".join(WORD.findall(word.lower())) if " " in word.strip() or not TOKEN.fullmatch(word) else word.lower()


def word_hash(word):
	return hashlib.sha256((SALT + normal(word)).encode("utf-8")).hexdigest()


def load_hashes(path=HASHES):
	"""{hash: (number, scope)}; the number is the line of the hash among the hash lines, from 1."""
	result = {}
	if not os.path.exists(path):
		return result
	with open(path, encoding="utf-8") as f:
		for line in f:
			line = line.split("#", 1)[0].strip()
			if not line:
				continue
			parts = line.split()
			if not re.fullmatch(r"[0-9a-f]{64}", parts[0]):
				raise SystemExit("privacy-hashes.txt: not a SHA-256 hash: " + parts[0][:8] + "...")
			result[parts[0]] = (len(result) + 1, parts[1] if len(parts) > 1 else "all")
	return result


def load_allowlist(path=ALLOWLIST):
	"""[(path glob, rule, value glob)]; lines: path-glob  rule  value-glob  reason..."""
	result = []
	if not os.path.exists(path):
		return result
	with open(path, encoding="utf-8") as f:
		for n, line in enumerate(f, 1):
			if not line.strip() or line.lstrip().startswith("#"):
				continue
			parts = line.split(None, 3)
			if len(parts) < 4 or parts[1] not in ("ip", "email", "word"):
				raise SystemExit("privacy-allowlist.txt:%d: expected: path-glob ip|email|word value-glob reason" % n)
			result.append(tuple(parts[:3]))
	return result


def allowed(allowlist, path, rule, value):
	return any(fnmatch.fnmatch(path, p) and r == rule and fnmatch.fnmatch(value, v) for p, r, v in allowlist)


def is_data(path):
	return any(fnmatch.fnmatch(path, g) for g in DATA_GLOBS)


def email_ok(local, domain):
	address = (local + "@" + domain).lower()
	domain = domain.lower()
	return (address in EMAIL_OK_ADDRESSES or domain in EMAIL_OK_DOMAINS or domain.endswith(EMAIL_OK_TLDS)
		or local.lower().endswith("[bot]") or local.lower().endswith("-bot"))


MATRIX = "docs/maintainers/testing-matrix.json"
NEED_STATES = ("needed", "waiting", "available")
PURCHASE = re.compile(r"\b(bought|ordered|purchased?|on its way|arriv(es|ing)|besteld|gekocht)\b", re.I)


def purchases(root):
	"""Findings for the needs of the public test overview that say something was bought or ordered."""
	path = os.path.join(root, MATRIX)
	if not os.path.exists(path):
		return []
	with open(path, encoding="utf-8") as f:
		text = f.read()
	try:
		needs = json.loads(text).get("needs", {})
	except ValueError:
		return []
	lines = text.splitlines()
	out = []
	for key, item in needs.items():
		line = next((i for i, l in enumerate(lines, 1) if l.lstrip().startswith('"%s":' % key)), 0)
		if not isinstance(item, dict):
			continue
		if item.get("state") not in NEED_STATES:
			out.append((MATRIX, line, "need %s: state must be needed, waiting or available (no purchases in public)" % key))
		if any(PURCHASE.search(str(v)) for k, v in item.items() if k != "state"):
			out.append((MATRIX, line, "need %s: says that something was bought or ordered; write \"needed\"" % key))
	return out


def tokens(text):
	"""Every token, lower case: the runs of letters and digits, and dotted names as a whole."""
	result = set()
	for m in TOKEN.finditer(text):
		t = m.group(0).lower()
		result.add(t)
		if "." in t:
			result.update(t.split("."))
	return result


def files(root):
	try:
		out = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],  # NOSONAR - git -C takes the next argument as the folder; no shell
			check=True, capture_output=True).stdout.decode("utf-8", "surrogateescape")
		names = sorted({n for n in out.split("\0") if n})
	except (OSError, subprocess.CalledProcessError):
		names = []
		for d, dirs, fs in os.walk(root):
			dirs[:] = [x for x in dirs if x != ".git"]
			names += [os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/") for f in fs]
		names.sort()
	return [n for n in names if os.path.isfile(os.path.join(root, n))]


def check(root, hashes=None, allowlist=None):
	"""A list of findings: (path, line, message). The messages never contain a forbidden word."""
	hashes = load_hashes() if hashes is None else hashes
	allowlist = load_allowlist() if allowlist is None else allowlist
	cache = {}

	def hit(token, data):
		if token not in cache:
			cache[token] = hashes.get(word_hash(token))
		h = cache[token]
		if h is None or (data and h[1] == "text"):
			return None
		return h[0]

	findings = []
	for path in files(root):
		data = is_data(path)
		# every finding shows the path with every forbidden token masked, so no word ends up in a log
		shown = re.sub(r"[^\W_]+", lambda m: "***" if hit(m.group(0).lower(), data) else m.group(0), path)
		for token in sorted(tokens(path)):
			n = hit(token, data)
			if n and not allowed(allowlist, path, "word", str(n)):
				findings.append((shown, 0, "forbidden word no. %d in the file name" % n))
		with open(os.path.join(root, path), "rb") as f:
			raw = f.read()
		if b"\0" in raw[:8192]:
			continue
		text = raw.decode("utf-8", "replace")
		numbers = {}
		for token in tokens(text):
			n = hit(token, data)
			if n and not allowed(allowlist, path, "word", str(n)):
				numbers[n] = True
		if numbers:
			for i, line in enumerate(text.splitlines(), 1):
				for n in sorted({hit(t, data) for t in tokens(line)} & set(numbers)):
					findings.append((shown, i, "forbidden word no. %d" % n))
		if not data:
			seq = [(w, i) for i, line in enumerate(text.lower().splitlines(), 1) for w in WORD.findall(line)]
			seen = set()
			for i in range(len(seq)):
				for size in PHRASE:
					if i + size <= len(seq):
						n = hit(" ".join(w for w, _ in seq[i:i + size]), data)
						if n and (n, seq[i][1]) not in seen and not allowed(allowlist, path, "word", str(n)):
							seen.add((n, seq[i][1]))
							findings.append((shown, seq[i][1], "forbidden phrase no. %d" % n))
		if IPV4.search(text) or "@" in text:
			for i, line in enumerate(text.splitlines(), 1):
				for m in IPV4.finditer(line):
					if not allowed(allowlist, path, "ip", m.group(0)):
						findings.append((shown, i, "private IPv4 address (use 192.0.2.x or 198.51.100.x in examples)"))
				for m in EMAIL.finditer(line):
					if not email_ok(m.group(1), m.group(2)) and not allowed(allowlist, path, "email", m.group(0).lower()):
						findings.append((shown, i, "e-mail address (use name@example.org in examples)"))
	return findings + purchases(root)


def main(argv=None):
	ap = argparse.ArgumentParser(description="Privacy check: no personal details in the repository.")
	ap.add_argument("--hash", metavar="WORD", help="print the hash line for WORD and stop")
	ap.add_argument("--root", default=os.path.dirname(os.path.dirname(HERE)), help="directory to check")
	args = ap.parse_args(argv)
	if args.hash is not None:
		print(word_hash(args.hash.strip()))
		return 0
	findings = check(args.root)
	for path, line, message in findings:
		print("%s:%d: %s" % (path, line, message))
	if findings:
		print("privacy check: %d finding(s); see the privacy page of the maintainer docs" % len(findings), file=sys.stderr)
		return 1
	print("privacy check: no personal details found")
	return 0


if __name__ == "__main__":
	sys.exit(main())
