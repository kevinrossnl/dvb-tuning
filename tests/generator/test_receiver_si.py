"""What providers broadcast, as receivers read it (dvbgen/receiver_si.py): one confirming source, one vote with sat-si."""
import json

import pytest

from dvbgen import receiver_si
from dvbgen.__main__ import main, receiver_texts
from dvbgen.combine import Config, combine
from dvbgen.model import Observation, Transponder

ROW = {"type": "s", "pos": 192, "tsid": 1002, "onid": 1, "nid": 1, "freq": 11229000, "pol": 1, "sr": 22000000, "fec": 2, "sys": 1, "mod": 2}
OTHER = dict(ROW, fec=3)


def fecs(scans, **kw):
	return [o.transponder.fec_inner for o in receiver_si.observations(scans, **kw)]


def test_the_same_text_from_more_receivers_is_one():
	assert fecs([("a", "2026-12-20", [ROW]), ("b", "2026-12-21", [ROW]), ("a", "2026-12-22", [ROW])]) == [2]


def test_one_unknown_account_does_not_count():
	assert fecs([("a", "2026-12-20", [ROW]), ("a", "2026-12-21", [ROW])]) == []
	assert fecs([("a", "2026-12-20", [ROW])], trusted={"a"}) == [2]


def test_the_text_most_accounts_saw_then_the_newest():
	three = [("a", "2026-12-01", [ROW]), ("b", "2026-12-01", [ROW]), ("c", "2026-12-20", [OTHER])]
	assert fecs(three) == [2]
	assert fecs([("a", "2026-12-01", [ROW]), ("b", "2026-12-20", [OTHER])], trusted={"a", "b"}) == [3]


def test_the_text_of_a_trusted_account_goes_first():
	many = [("a", "2026-12-20", [ROW]), ("b", "2026-12-20", [ROW]), ("c", "2026-12-01", [OTHER])]
	assert fecs(many) == [2] and fecs(many, trusted={"c"}) == [3]


def test_other_accounts_do_not_decide_between_the_texts_of_trusted_accounts():
	texts = [("t1", "2026-12-10", [ROW]), ("t2", "2026-12-20", [OTHER])]
	assert fecs(texts, trusted={"t1", "t2"}) == [3]  # the newest
	assert fecs(texts + [("a", "2026-12-22", [ROW]), ("b", "2026-12-22", [ROW])], trusted={"t1", "t2"}) == [3]


@pytest.mark.parametrize("changed", [{"freq": 11233000}, {"freq": 11228000, "tsid": 7}])
def test_texts_of_other_accounts_near_a_trusted_one_do_not_take_its_place(changed):
	"""A line of one source with the text of a trusted account stays in, whatever two other accounts send."""
	others = [(a, "2026-12-22", [dict(ROW, **changed)]) for a in ("u1", "u2")]
	for more in ([], others):
		texts = receiver_si.observations([("t", "2026-12-20", [ROW])] + more, trusted={"t"})
		found = combine([obs("kingofsat")] + texts, Config(weights={"kingofsat": 1.0, "receiver-si": 1.5}, min_sources=99,
			single_source_weight=2, confirm_only={"receiver-si"}))
		assert [t.frequency for s in found.satellites for t in s.transponders] == [11229000], more


def test_two_transponders_with_the_same_network_ids_are_two_texts():
	far = dict(ROW, freq=11929000)
	found = receiver_si.observations([("a", "2026-12-20", [ROW, far])], trusted={"a"})
	assert [o.transponder.frequency for o in found] == [11229000, 11929000]


def test_cable_and_terrestrial_are_no_satellite_lines():
	assert fecs([("a", "", [{"type": "c", "tsid": 1, "onid": 1, "nid": 1, "freq": 346000, "sr": 6900000, "fec": 0, "mod": 5}])], trusted={"a"}) == []


def test_streams():
	o = receiver_si.observations([("a", "", [dict(ROW, isid=5, pls=9)])], trusted={"a"})[0]
	assert (o.transponder.is_id, o.transponder.pls_mode, o.transponder.pls_code, o.tsid) == (5, 1, 9, 1002)


def obs(source, fec=2, freq=11229000):
	return Observation(source=source, position=192, satellite="Astra", transponder=Transponder(freq, 1, 22000000, fec, 1, 2))


def one(sources, **kw):
	config = Config(weights={"kingofsat": 1.0, "sat-si": 1.5, "receiver-si": 1.5}, min_sources=99, single_source_weight=kw.pop("least", 2),
		joint={"sat-si": "signal-text", "receiver-si": "signal-text"}, confirm_only={"sat-si", "receiver-si"})
	return combine(sources, config).clusters[0]


def test_one_vote_with_sat_si_that_only_confirms():
	c = one([obs("sat-si"), obs("receiver-si")], least=1)
	assert not c.included and c.reason == "only receiver-si, sat-si, which only confirm"
	assert one([obs("kingofsat"), obs("receiver-si")]).included
	assert not one([obs("kingofsat"), obs("receiver-si"), obs("sat-si")], least=2.6).included  # 1 + 1.5, not 1 + 3
	both = one([obs("kingofsat", fec=3), obs("sat-si"), obs("receiver-si")])
	assert both.transponder.fec_inner == 3  # a value only the texts give does not win


def upload(folder, account, name, rows, scanned):
	where = folder / account
	where.mkdir(exist_ok=True)
	(where / (name + ".lamedb5")).write_text("eDVB services /5/\nt:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2\n")
	(where / (name + ".json")).write_text(json.dumps({"scanned": scanned, "si": rows}))
	return f"lamedb:{account}/{name}={where / name}.lamedb5:3"


@pytest.mark.parametrize("scanned,found", [("2026-12-20", 1), ("2026-01-01", 0), ("", 0)])
def test_only_scans_that_are_not_too_old(tmp_path, scanned, found):
	from datetime import date
	sources = [upload(tmp_path, a, "box", [ROW, {"type": "s"}], scanned) for a in ("anna", "bob")]
	assert len(receiver_texts(sources + ["openpli=x.xml"], None, today=date(2026, 12, 22))) == found


def test_the_command_line(tmp_path):
	from datetime import date
	sources = [upload(tmp_path, a, "box", [ROW], date.today().isoformat()) for a in ("anna", "bob")]
	report = tmp_path / "r.md"
	args = ["combine", "--receiver-si", "1.5", "--joint", "signal-text=sat-si,receiver-si", "--out", str(tmp_path / "s.xml"), "--report", str(report)]
	for s in sources:
		args += ["--source", s]
	assert main(args) == 0
	assert 'frequency="11229000"' in (tmp_path / "s.xml").read_text() and "receiver-si" in report.read_text()


def test_two_joint_texts_are_one_vote_on_a_value():
	"""sat-si and receiver-si both say 2, as kingofsat does: 1 + 1.5, not 1 + 1.5 + 1.5, against 3 for the other value."""
	def fec(*texts):
		config = Config(weights={"kingofsat": 1.0, "lyngsat": 1.5, "oe-alliance": 1.5, "sat-si": 1.5, "receiver-si": 1.5},
			min_sources=99, single_source_weight=2, joint={"sat-si": "signal-text", "receiver-si": "signal-text"},
			confirm_only={"sat-si", "receiver-si"})
		found = [obs("lyngsat", fec=3), obs("oe-alliance", fec=3), obs("kingofsat")] + [obs(t) for t in texts]
		return combine(found, config).clusters[0].transponder.fec_inner
	assert fec("sat-si") == 3 == fec("receiver-si")
	assert fec("sat-si", "receiver-si") == 3


# --- the text of accounts that are not trusted (proposal) ---------------------------------------------------------------

def values(lines, texts=(), trusted=()):
	"""The combined transponder: lines [(source, fec)], accounts as "name/box"; texts: [(account, fec)] of their scans."""
	scans = [(a, "2026-12-20", [dict(ROW, fec=fec)]) for a, fec in texts]
	found = [obs(s, fec=fec) for s, fec in lines] + receiver_si.observations(scans, trusted=set(trusted))
	receivers = {s for s, _ in lines if "/" in s}
	config = Config(weights={"kingofsat": 1.0, "oe-alliance": 1.5, "sat-si": 1.5, "receiver-si": 1.5, **dict.fromkeys(receivers, 3.0)},
		min_sources=99, single_source_weight=2, joint={"sat-si": "signal-text", "receiver-si": "signal-text"}, trusted=set(trusted),
		confirm_only={"sat-si", "receiver-si"}, groups=dict.fromkeys(receivers, "receivers"))
	return combine(found, config).clusters[0]


LOCKS = [("oe-alliance", 3), ("kingofsat", 3), ("anna/box", 2), ("bob/box", 2)]
TEXTS = [("anna", 2), ("bob", 2)]


def test_a_text_two_unknown_accounts_made_up_does_not_turn_a_value():
	"""Their own locks were "another source": 2 for the locks and 1.5 for the text, against 2.5."""
	assert values(LOCKS).transponder.fec_inner == 3
	c = values(LOCKS, TEXTS)
	assert c.transponder.fec_inner == 3
	assert [(v.value, v.weight) for v in c.conflicts["fec_inner"]] == [(3, 2.5), (2, 2.0)]
	assert "receiver-si" in c.conflicts["fec_inner"][1].sources  # named in the report, without weight


def test_it_counts_when_a_source_outside_the_receivers_says_the_same():
	lines = [("oe-alliance", 3), ("kingofsat", 2), ("anna/box", 3), ("bob/box", 2)]
	assert [(v.value, v.weight) for v in values(lines, TEXTS).conflicts["fec_inner"]] == [(2, 2.5), (3, 1.5)]


def test_the_text_of_a_trusted_account_counts_as_before():
	assert [(v.value, v.weight) for v in values(LOCKS, TEXTS, trusted=["anna"]).conflicts["fec_inner"]] == [(2, 4.5), (3, 2.5)]


@pytest.mark.parametrize("fec", [2, 4])
def test_it_takes_nothing_from_the_lists_of_the_operators(fec):
	"""sat-si is one vote with the text (joint): the text must not take the place of sat-si, nor its weight."""
	lines = LOCKS + [("sat-si", 2)]
	without, with_text = values(lines), values(lines, [("anna", fec), ("bob", fec)])
	weights = [{v.value: v.weight for v in c.conflicts["fec_inner"] if v.weight} for c in (without, with_text)]
	assert weights[0] == weights[1] == {2: 3.5, 3: 2.5}


def test_it_adds_no_transponder_without_a_source_outside_the_receivers():
	lines = [("sat-si", 2), ("anna/box", 2)]
	assert values(lines).included == values(lines, TEXTS).included
	c = values([("anna/box", 2)], TEXTS)
	assert not c.included
	assert values([("kingofsat", 2)], TEXTS).included  # 1 + 1.5: another source has the transponder
