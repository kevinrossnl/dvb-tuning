"""A user's own satellites.xml (cables.xml, terrestrial.xml) in /etc/enigma2 survives updates: the first
installation over it keeps it once as <file>.own (never overwritten), Restore offers "Put your own <file> back", and
that gives the original bytes after any number of updates."""
import json
import os

import pytest

from test_channel_lists_update import PLI, paths, up
from test_network_files import cables, paths as net_paths, terrestrial

OWN = PLI.replace(b"<satellites>", b"<satellites>\n<!-- my own list -->", 1)


def newer(data, n):
	return data.replace(b"<satellites>", b"<satellites>" + b"\n" * n, 1)


def test_an_own_satellites_xml_is_kept_after_two_updates(tmp_path):
	target, work, state, image = paths(tmp_path)
	with open(target, "wb") as f:
		f.write(OWN)
	up.install_satellites(newer(PLI, 1), target, work, state, image=image)
	up.install_satellites(newer(PLI, 2), target, work, state, image=image)
	up.install_satellites(newer(PLI, 3), target, work, state, image=image)
	own = os.path.join(work, "satellites.xml.own")
	assert open(own, "rb").read() == OWN
	assert open(os.path.join(work, "satellites.xml.previous"), "rb").read() == newer(PLI, 2)
	assert "restored" in up.restore_satellites("own", target, work, state)
	assert open(target, "rb").read() == OWN and open(own, "rb").read() == OWN
	assert open(os.path.join(work, "satellites.xml.previous"), "rb").read() == newer(PLI, 3)
	assert json.load(open(state))["satellites"]["active"] is False
	# the next update keeps the own copy as it is
	up.install_satellites(newer(PLI, 4), target, work, state, image=image)
	assert open(own, "rb").read() == OWN


def test_without_an_own_file_there_is_nothing_to_put_back(tmp_path):
	target, work, state, image = paths(tmp_path)
	up.install_satellites(newer(PLI, 1), target, work, state, image=image)
	up.install_satellites(newer(PLI, 2), target, work, state, image=image)
	assert not os.path.exists(os.path.join(work, "satellites.xml.own"))
	with pytest.raises(up.UploadError, match="no satellites.xml.own"):
		up.restore_satellites("own", target, work, state)


@pytest.mark.parametrize("kind,make", [("cables", cables), ("terrestrial", terrestrial)])
def test_an_own_network_file_is_kept(tmp_path, kind, make):
	p = net_paths(tmp_path, kind)
	own = make(count=13)
	with open(p["target"], "wb") as f:
		f.write(own)
	up.install_network(kind, make(), force=True, **p)
	up.install_network(kind, make(per=4), force=True, **p)
	name = up.NETWORK_FILES[kind]["file"]
	assert open(os.path.join(p["workdir"], name + ".own"), "rb").read() == own
	kw = {k: p[k] for k in ("target", "workdir", "state_path")}
	assert "restored" in up.restore_network(kind, "own", **kw)
	assert open(p["target"], "rb").read() == own


KINDS = ["satellites", "cables", "terrestrial"]


@pytest.fixture(params=KINDS)
def lists(request, tmp_path):
	"""The same steps for every kind of list: ours(n), mine(n), update(n), restore(which), read(name)."""
	kind = request.param

	class Lists:
		name = kind + ".xml"
		if kind == "satellites":
			target, work, state, image = paths(tmp_path)
			where = {"target": target, "workdir": work, "state_path": state}
		else:
			where = net_paths(tmp_path, kind)
			image = where.pop("image")
			target, work, state = where["target"], where["workdir"], where["state_path"]

		def ours(self, n):
			data = PLI if kind == "satellites" else {"cables": cables, "terrestrial": terrestrial}[kind]()
			return data.replace(b"\n\t<", b"\n<!-- ours %d -->\n\t<" % n, 1)

		def mine(self, n):
			return self.ours(1).replace(b"<!-- ours 1 -->", b"<!-- mine %d -->" % n)

		def put(self, data):
			with open(self.target, "wb") as f:
				f.write(data)

		def update(self, n):
			if kind == "satellites":
				return up.install_satellites(self.ours(n), image=self.image, **self.where)
			return up.install_network(kind, self.ours(n), image=self.image, force=True, **self.where)

		def restore(self, which):
			if kind == "satellites":
				return up.restore_satellites(which, **self.where)
			return up.restore_network(kind, which, **self.where)

		def read(self, suffix=None):
			path = self.target if suffix is None else os.path.join(self.work, self.name + suffix)
			if not os.path.exists(path):
				return None
			with open(path, "rb") as f:
				return f.read()

		def entry(self):
			with open(self.state) as f:
				return json.load(f)[kind]
	return Lists()


def test_an_own_list_put_there_after_our_first_one_is_kept(lists):
	"""A settings package that was put back later: nothing kept its list, and the second update after it threw it away."""
	assert not lists.update(1)["own_kept"]
	lists.put(lists.mine(1))
	assert lists.update(2)["own_kept"] is True
	assert not lists.update(3)["own_kept"]
	assert lists.read(".own") == lists.mine(1)
	assert "restored" in lists.restore("own") and lists.read() == lists.mine(1)


def test_the_first_and_the_last_own_list_are_kept(lists):
	lists.put(lists.mine(1))
	lists.update(1)
	for n in (2, 3):
		lists.put(lists.mine(n))
		lists.update(2 * n)
		lists.update(2 * n + 1)
	assert (lists.read(".own"), lists.read(".own-later")) == (lists.mine(1), lists.mine(3))
	for n in (3, 1, 3):  # the last one first; asked again: the other one
		lists.restore("own")
		assert lists.read() == lists.mine(n)
	lists.update(8)
	assert (lists.read(".own"), lists.read(".own-later")) == (lists.mine(1), lists.mine(3))


@pytest.mark.parametrize("which", ["previous", "image", "own"])
def test_going_back_keeps_an_own_list_as_well(lists, which):
	lists.put(lists.mine(1))
	lists.update(1)
	lists.update(2)
	lists.put(lists.mine(2))
	lists.restore(which)
	assert lists.read(".own-later") == lists.mine(2)


def test_our_list_of_a_run_that_was_cut_off_is_no_own_list(lists):
	"""The list was moved into place, but the state was not saved (a full flash, a power cut)."""
	lists.update(1)
	with open(lists.state) as f:
		before = f.read()
	lists.update(2)
	with open(lists.state, "w") as f:
		f.write(before)
	assert not lists.update(3)["own_kept"] and lists.read(".own") is None


@pytest.mark.parametrize("which", ["own", "previous"])
@pytest.mark.parametrize("odd", ["values", "unreadable"])
def test_the_users_list_goes_back_whatever_is_in_it(lists, which, odd):
	"""Its values may be outside the limits of a download: it was put in place and then an error came, without a restart
	of the GUI, or it was refused."""
	mine = b"not a list\n" if odd == "unreadable" else lists.mine(1).replace(b'"\n\t', b'" extra="1"\n\t', 1)
	if odd == "values":
		key = b"frequency=" if lists.name != "terrestrial.xml" else b"centre_frequency="
		mine = mine.replace(key + b'"', key + b'"99999999', 1)
		with pytest.raises(up.UploadError):
			up.validate_satellites(mine) if lists.name == "satellites.xml" else up.validate_network(mine, lists.name[:-4])
	lists.put(mine)
	lists.update(1)
	text = lists.restore(which)
	assert "restored" in text and ("could not be read" in text) == (odd == "unreadable")
	entry = lists.entry()
	assert lists.read() == mine and entry["ok"] is True and entry["active"] is False
	assert entry["message"] == lists.name + "." + which + " restored" and entry["installed_sha"] == up.sha1_checksum(mine).hexdigest()
	assert (entry["transponders"] > 0) == (odd == "values")


def test_restore_offers_the_own_file(tmp_path):
	import sys
	sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "clients", "enigma2", "plugin", "ChannelListsUpdate"))
	import layout
	choices = dict(layout.restore_choices({"previous_exists": True, "ours_exists": True, "own_exists": True,
		"tuners": ("satellite", "cable"), "cables_own_exists": True}))
	assert choices["sat_own"] == "Put your own satellites.xml back"
	assert choices["cables_own"] == "Put your own cables.xml back"
	assert "sat_own" not in dict(layout.restore_choices({"previous_exists": True}))
