"""Receiver accounts are known by their GitHub account id, not by their login. A renamed account (same id,
another folder) is one account; a login that was freed and taken by someone else (another id) is not trusted; the
trusted list and the denylist hold ids, with the login only to show who it is."""
import json
import sys
from pathlib import Path

import pytest

from dvbgen import __main__ as cli
from dvbgen.combine import Config, account, combine
from dvbgen.model import Observation, Transponder

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "checks"))
import denylist  # noqa: E402

LISTS = {"list-a": 1.5, "list-b": 1.0}


def obs(source, sr=27500000):
	return Observation(source, 192, "19.2E", Transponder(frequency=11700000, polarization=0, symbol_rate=sr))


def test_folders_of_one_id_are_one_account():
	cfg = Config(accounts={"old": "id:7", "new": "id:7"})
	assert account("old/box", cfg) == account("New/box", cfg) == "id:7"
	assert account("other/box", cfg) == "other" and account("old/box") == "old"


def test_a_renamed_account_does_not_vote_twice():
	"""Two folders of one id agree with each other: one account, so no vote (one account that is not trusted)."""
	receivers = ["old/box", "new/box"]
	cfg = Config(weights=dict(LISTS, **{r: 3.0 for r in receivers}), groups={r: "receivers" for r in receivers},
		accounts={"old": "id:7", "new": "id:7"})
	c = combine([obs("list-a"), obs("list-b")] + [obs(r, sr=30000000) for r in receivers], cfg).clusters[0]
	assert c.transponder.symbol_rate == 27500000 and "symbol_rate" in c.proposals
	cfg.accounts = {"old": "id:7", "new": "id:8"}  # two real accounts: two thirds of the weight (2) beat OpenPLi (1)
	c = combine([obs("list-b")] + [obs(r, sr=30000000) for r in receivers], cfg).clusters[0]
	assert c.transponder.symbol_rate == 30000000


def write_scan(folder, name="box", account_id=None, login=None):
	folder.mkdir(parents=True, exist_ok=True)
	(folder / f"{name}.lamedb5").write_text("eDVB services /5/\nt:011a0000:0001:0001,s:11597000:23000000:1:3:282:2:0\n")
	(folder / f"{name}.json").write_text(json.dumps({"scanned": __import__("datetime").date.today().isoformat()}))
	if account_id is not None:
		(folder / "account.json").write_text(json.dumps({"id": account_id, "login": login or folder.name}))


def run(tmp_path, trusted):
	lists = tmp_path / "lists.xml"
	lists.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<satellites>\n\t<sat name="28.2E Astra" flags="0" position="282">\n'
		'\t\t<transponder frequency="11595000" symbol_rate="30000000" polarization="1" fec_inner="3" system="0" modulation="1"/>\n'
		'\t</sat>\n</satellites>\n')
	(tmp_path / "trusted.json").write_text(json.dumps({"accounts": trusted}))
	out = tmp_path / "out.xml"
	cli.main(["combine", "--source", f"a={lists}:1.5", "--source", f"b={lists}:1", "--source",
		f"lamedb:tester2/box={tmp_path / 'r' / 'tester2' / 'box.lamedb5'}:3", "--min-sources", "99",
		"--single-source-weight", "2", "--out", str(out), "--report", str(tmp_path / "r.md"),
		"--trusted", str(tmp_path / "trusted.json")])
	return 'frequency="11597000"' in out.read_text()


def test_trust_goes_by_id(tmp_path):
	write_scan(tmp_path / "r" / "tester2", account_id=5550001)
	assert run(tmp_path, [{"id": 5550001, "login": "tester2"}])
	# The same login with another id (a freed login taken by someone else): not trusted
	(tmp_path / "r" / "tester2" / "account.json").write_text(json.dumps({"id": 5, "login": "tester2"}))
	assert not run(tmp_path, [{"id": 5550001, "login": "tester2"}])
	# No account.json: the id is unknown, so the folder is never trusted
	(tmp_path / "r" / "tester2" / "account.json").unlink()
	assert not run(tmp_path, [{"id": 5550001, "login": "tester2"}])


def test_the_trusted_list_holds_ids_and_logins():
	with pytest.raises(ValueError):
		cli.trusted_accounts_data({"accounts": ["tester2"]})
	assert cli.trusted_accounts_data({"accounts": [{"id": 5550001, "login": "tester2"}]}) == {"id:5550001"}
	data = json.loads((ROOT / "curated" / "trusted-receivers.json").read_text())
	# the maintainer's own accounts; each entry is the account.json of its receiver folder
	assert len(data["accounts"]) == 2 and data["accounts"][0] == {"id": 116282141, "login": "kevinrossnl"}
	for entry in data["accounts"]:
		assert json.loads((ROOT / "inputs" / "receivers" / entry["login"] / "account.json").read_text()) == entry


def test_existing_folders_have_their_account_id():
	for folder in (ROOT / "inputs" / "receivers").iterdir():
		if folder.is_dir():
			data = json.loads((folder / "account.json").read_text())
			assert set(data) == {"id", "login"} and isinstance(data["id"], int) and data["login"].lower() == folder.name.lower()


def test_the_denylist_blocks_ids(tmp_path):
	deny = denylist.Denylist({"accounts": {"7": {"login": "old", "since": "2026-12-18", "reason": "x"}},
		"receivers": {"8/box": {"login": "other", "since": "2026-12-18", "reason": "x"}}})
	assert deny.blocked("new", account_id=7)  # renamed: still blocked
	assert not deny.blocked("old", account_id=9)  # the freed login, now someone else
	assert deny.blocked("x", "box", account_id=8) and not deny.blocked("x", "other", account_id=8)
	with pytest.raises(ValueError):
		denylist.Denylist({"accounts": {"old": {}}})  # logins are no keys any more
	write_scan(tmp_path / "receivers" / "renamed", account_id=7)
	write_scan(tmp_path / "receivers" / "fine", account_id=9)
	assert deny.blocked_file(tmp_path / "receivers" / "renamed" / "box.lamedb5")
	assert not deny.blocked_file(tmp_path / "receivers" / "fine" / "box.lamedb5")


def test_the_denylist_file_is_valid():
	denylist.Denylist.load()
