"""The archive of a format folder (dvbgen/formats/packing.py): what it packs it unpacks again, and nothing of an archive is
ever written outside the target folder."""
import io
import tarfile

import pytest

from dvbgen.formats import packing


def archive(path, *members):
	"""members: (name, type, link target)."""
	with tarfile.open(path, "w:gz") as tar:
		for name, kind, link in members:
			info = tarfile.TarInfo(name)
			info.type, info.linkname = kind, link
			info.size = 4 if kind == tarfile.REGTYPE else 0
			tar.addfile(info, io.BytesIO(b"evil"))
	return str(path)


@pytest.fixture
def target(tmp_path):
	folder = tmp_path / "here" / "target"
	folder.mkdir(parents=True)
	return folder


def test_pack_and_unpack(tmp_path, target):
	(tmp_path / "vdr").mkdir()
	for name in ("README.md", "channels.conf"):
		(tmp_path / "vdr" / name).write_text(name)
	path = packing.pack(str(tmp_path / "vdr"), "vdr", "vdr.tar.gz")
	assert packing.unpack(path, "vdr", str(target), 1000) == ["README.md", "channels.conf"]
	assert {p.name: p.read_text() for p in target.iterdir()} == {n: n for n in ("README.md", "channels.conf")}
	with pytest.raises(ValueError, match="more than 20 bytes"):
		packing.unpack(path, "vdr", str(target), 20)


@pytest.mark.parametrize("name", ["../evil", "/tmp/evil", "//evil", "evil", "vdr", "vdr/../evil", "vdr/../../evil", "vdr//evil", "vdr/./evil",
	"vdr/sub/evil", "vdr/..", "vdr/.evil", "other/evil", "./vdr/evil", "vdr/..\\evil", "vdr/C:\\evil", "vdr\\evil"])
def test_a_name_outside_the_folder_is_refused(tmp_path, target, name):
	path = archive(tmp_path / "a.tar.gz", (name, tarfile.REGTYPE, ""))
	with pytest.raises(ValueError, match="does not belong in the archive"):
		packing.unpack(path, "vdr", str(target), 1000)
	assert sorted(p.name for p in tmp_path.rglob("*")) == ["a.tar.gz", "here", "target"]


@pytest.mark.parametrize("kind", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.DIRTYPE, tarfile.FIFOTYPE, tarfile.CHRTYPE],
	ids=["symlink", "hardlink", "folder", "fifo", "device"])
def test_only_regular_files_are_unpacked(tmp_path, target, kind):
	"""A link would make the next member of the same name write through it."""
	outside = tmp_path / "outside"
	outside.write_text("mine")
	path = archive(tmp_path / "a.tar.gz", ("vdr/x", kind, str(outside)), ("vdr/x", tarfile.REGTYPE, ""))
	with pytest.raises(ValueError, match="does not belong in the archive"):
		packing.unpack(path, "vdr", str(target), 1000)
	assert outside.read_text() == "mine" and list(target.iterdir()) == []
