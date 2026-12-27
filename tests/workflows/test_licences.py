"""The package carries the licence of the plugin, the ports of enigma2 code say where they come from and under
which licence, and REUSE.toml gives every file a licence whose text is in LICENSES/."""
import io
import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "clients" / "common"))

import build_ipk  # noqa: E402

PORTS = ("dvbgen/namespace.py", "dvbgen/formats/enigma2.py", "dvbgen/formats/lamedb5.py")


def data_members(path):
	data = Path(path).read_bytes()
	pos, members = 8, {}
	while pos < len(data):
		name = data[pos:pos + 16].decode().strip().rstrip("/")
		size = int(data[pos + 48:pos + 58].decode().strip())
		members[name] = data[pos + 60:pos + 60 + size]
		pos += 60 + size + (size % 2)
	return tarfile.open(fileobj=io.BytesIO(members["data.tar.gz"]))


def test_the_package_carries_the_licence(tmp_path):
	tar = data_members(build_ipk.build(str(tmp_path), version="1.0"))
	base = "./" + build_ipk.TARGET + "/"
	assert tar.extractfile(base + "LICENSE").read() == (ROOT / "LICENSE").read_bytes()
	# the MIT text of the third-party QR code generator travels in its own file
	assert b"Permission is hereby granted, free of charge" in tar.extractfile(base + "qrcodegen.py").read()


def test_ports_of_enigma2_name_origin_and_licence():
	for name in PORTS:
		head = (ROOT / name).read_text(encoding="utf-8").split('"""', 2)[1]
		assert "enigma2" in head and "GPL-2.0" in head and "LICENSE" in head, name


def annotations():
	"""REUSE.toml: [(path globs, licence, copyright)], read without a TOML module (Python 3.9 has none)."""
	text = "\n".join(l for l in (ROOT / "REUSE.toml").read_text(encoding="utf-8").splitlines() if not l.startswith("#"))
	out = []
	for block in text.split("[[annotations]]")[1:]:
		def values(key):
			m = re.search(rf"^{key} = (\[.*?\]|\".*?\")$", block, re.M | re.S)
			assert m, (key, block)
			return re.findall(r'"([^"]*)"', m.group(1))
		out.append((values("path"), values("SPDX-License-Identifier"), values("SPDX-FileCopyrightText")))
	return out


def glob(pattern):
	"""A path of REUSE.toml as a regex: ** also matches "/", * does not."""
	return re.compile("".join({"**": ".*", "*": "[^/]*"}.get(p, re.escape(p)) for p in re.split(r"(\*\*|\*)", pattern)))


def licence(path, rules):
	found = None
	for paths, ids, holders in rules:
		if any(glob(p).fullmatch(path) for p in paths):
			assert len(ids) == 1 and holders
			found = ids[0]
	return found


def test_every_file_has_a_licence_in_reuse_toml():
	"""One central file, no line per file. Every glob matches something, every licence has
	its text and every text is used."""
	r = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, text=True)
	files = [f for f in r.stdout.split("\0") if f and not f.startswith("LICENSES/")]
	if r.returncode != 0 or not files:
		import pytest
		pytest.skip("not a git checkout")
	rules = annotations()
	assert not [f for f in files if licence(f, rules) is None]
	assert not [p for paths, _, _ in rules for p in paths if not any(glob(p).fullmatch(f) for f in files)]
	texts = {p.stem for p in (ROOT / "LICENSES").glob("*.txt")}
	assert texts == {i for _, ids, _ in rules for i in ids}


def test_reuse_toml_agrees_with_what_the_docs_say():
	rules = annotations()
	assert licence("dvbgen/combine.py", rules) == licence("scripts/results/compare.sh", rules) == "GPL-2.0-or-later"
	assert {licence(p, rules) for p in PORTS} == {"GPL-2.0-only"}
	assert licence("clients/enigma2/plugin/ChannelListsUpdate/qrcodegen.py", rules) == "MIT"
	assert licence("inputs/receivers/someone/box1.json", rules) == "CC0-1.0"
	assert licence("inputs/receivers/README.md", rules) == "GPL-2.0-or-later"
	assert licence("inputs/feeds/terrestrial/au-acma.json", rules) == "LicenseRef-Source-Terms"
	assert "REUSE.toml" in (ROOT / "docs" / "data" / "licences.md").read_text(encoding="utf-8")
