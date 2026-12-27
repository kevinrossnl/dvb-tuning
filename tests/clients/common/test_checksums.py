"""Hashes without a security purpose (git blob ids, the change detection of installed files, the md5 list of the
backup before a scan) are marked so: they also work where SHA-1 and MD5 are blocked for security (FIPS), and code
analysis does not take them for weak cryptography."""
import hashlib
import os
import re

from test_receiver import PLUGIN, RECEIVER, load

up = load("channel_lists_update_checksums", os.path.join(RECEIVER, "channel_lists_update.py"))
sl = load("scanlogic_checksums", os.path.join(PLUGIN, "scanlogic.py"))


def strict(name):
	"""hashlib.<name> as on a FIPS system: refused unless usedforsecurity=False."""
	real = getattr(hashlib, name)

	def make(*args, **kwargs):
		if kwargs.get("usedforsecurity", True):
			raise ValueError(f"[digital envelope routines] unsupported: {name} for security")
		return real(*args, **kwargs)
	return make


def test_sha1_checksums_work_where_sha1_is_blocked_for_security(monkeypatch):
	monkeypatch.setattr(hashlib, "sha1", strict("sha1"))
	assert up.blob_sha(b"abc\n") == "8baef1b4abc478178b004d62031cf7fe6db6f903"  # git hash-object of "abc\n"
	assert up.tuner_fingerprint("config.Nims.0.configMode=simple\n") == up.tuner_fingerprint("config.Nims.0.configMode=simple")


def test_md5_of_the_backup_works_where_md5_is_blocked_for_security(monkeypatch, tmp_path):
	monkeypatch.setattr(hashlib, "md5", strict("md5"))
	path = tmp_path / "lamedb5"
	path.write_bytes(b"eDVB services /5/\n")
	assert sl.md5_of(str(path)) == hashlib.new("md5", b"eDVB services /5/\n", usedforsecurity=False).hexdigest()


def test_no_bare_sha1_or_md5_in_the_clients():
	for path in (os.path.join(RECEIVER, "channel_lists_update.py"), os.path.join(PLUGIN, "scanlogic.py")):
		with open(path, encoding="utf-8") as f:
			bare = [line for line in f if re.search(r"hashlib\.(sha1|md5)\((?![^)]*usedforsecurity=False)", line)
				and "except TypeError" not in line and "# Python before 3.9" not in line]
		assert bare == [], path
