"""scripts/checks/receiver_pr.py on a throw-away git repository."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "checks"))
import receiver_pr as check_receiver_pr  # noqa: E402

pytestmark = pytest.mark.slow  # builds git repositories (run by every CI run and release, left out locally with -m "not slow")

COMMENT = "# Transponders: t:dvb_namespace:transport_stream_id:original_network_id,FEPARMS\n"
SCAN = "eDVB services /5/\n" + COMMENT + "t:00c00000:03ea:0001,s:11229000:22000000:1:2:192:2:0:1:2:0:2\nt:011a0000:0bb8:0002,s:10773000:22000000:0:4:282:2:0:1:2:0:2\n"


def meta(**over):
	m = {"name": "vusolo4k", "contributor": "satbox-test", "region": "NL", "dish": "80cm", "positions": [192, 282],
		"scanned": "2026-12-12", "tool": "plugin", "format": 1, "version": "1.0"}
	m.update(over)
	for key in [k for k, v in m.items() if v is None]:
		del m[key]
	return json.dumps(m)


def git(cwd, *args):
	return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
	git(tmp_path, "init", "-q", "-b", "main")
	(tmp_path / "README.md").write_text("x\n")
	git(tmp_path, "add", ".")
	git(tmp_path, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "base")
	monkeypatch.chdir(tmp_path)
	return tmp_path


def pr(repo, files, base="main", delete=()):
	git(repo, "checkout", "-q", "-B", "pr", base)
	for path, text in files.items():
		p = repo / path
		p.parent.mkdir(parents=True, exist_ok=True)
		p.write_text(text)
		git(repo, "add", path)
	for path in delete:
		git(repo, "rm", "-q", path)
	git(repo, "-c", "user.name=s", "-c", "user.email=s@s", "commit", "-q", "-m", "scan")
	git(repo, "checkout", "-q", "main")


def run(author="satbox-test"):
	return check_receiver_pr.check("main", "pr", author)


def good():
	return {"inputs/receivers/satbox-test/vusolo4k.lamedb5": SCAN, "inputs/receivers/satbox-test/vusolo4k.json": meta()}


def test_valid_scan_passes(repo):
	pr(repo, good())
	problems, name = run()
	assert problems == [] and name == "satbox-test/vusolo4k"


def test_a_scan_of_tvheadend_has_nothing_it_did_not_measure(repo):
	"""TVHeadend repeats the values it was given, so its scan has no signal values, tuner or text of the provider."""
	folder = "inputs/receivers/satbox-test/vusolo4k"
	pr(repo, {folder + ".lamedb5": SCAN, folder + ".json": meta(tool="tvheadend")})
	assert run()[0] == []
	more = {"signal": [{"pos": 192, "freq": 11229000, "pol": 1, "sr": 22000000, "lock": 1}], "tuner": "AVL6222", "si": []}
	pr(repo, {folder + ".lamedb5": SCAN, folder + ".json": meta(tool="tvheadend", format=2, dish=None,
		dishes=[{"size": "80", "positions": [192, 282]}], **more)})
	problems = run()[0]
	for key in more:
		assert f'"{key}" is not allowed with "tool": "tvheadend": that program does not measure it' in problems
	pr(repo, {folder + ".lamedb5": SCAN, folder + ".json": meta(tool="TVHeadend")})
	assert any(p.startswith('"tool" must be one of') for p in run()[0])


def test_file_outside_receivers_fails(repo):
	files = good()
	files["dvbgen/combine.py"] = "evil\n"
	pr(repo, files)
	assert any("only files in" in p for p in run()[0])


def test_other_extension_or_bad_name_fails(repo):
	pr(repo, {"inputs/receivers/satbox-test/VuSolo4K.lamedb5": SCAN, "inputs/receivers/satbox-test/vusolo4k.sh": "x"})
	assert len(run()[0]) == 2


def test_two_receivers_in_one_pr_fail(repo):
	files = good()
	files["inputs/receivers/satbox-test/other.lamedb5"] = SCAN
	files["inputs/receivers/satbox-test/other.json"] = meta(name="other")
	pr(repo, files)
	assert any("one receiver per pull request" in p for p in run()[0])


def test_malformed_service_lines_are_refused(repo):
	# services are accepted in the form the plugin sends them (tests/receiver_pr/test_receiver_services.py); others are refused
	files = good()
	files["inputs/receivers/satbox-test/vusolo4k.lamedb5"] = SCAN + "s:0001:0c9e:0003:00ebaffd:1:0,\"NPO 1\"\n"
	pr(repo, files)
	assert any("a service line must be" in p for p in run()[0])
	files["inputs/receivers/satbox-test/vusolo4k.lamedb5"] = SCAN + "x:anything\n"
	pr(repo, files)
	assert any("only transponder (t:), service (s:) and channel number (l:) lines" in p for p in run()[0])


def test_implausible_values_fail(repo):
	files = good()
	files["inputs/receivers/satbox-test/vusolo4k.lamedb5"] = "eDVB services /5/\nt:00c00000:03ea:0001,s:5000000:22000000:1:2:192:2:0:1:2:0:2\n"
	files["inputs/receivers/satbox-test/vusolo4k.json"] = meta(positions=[192])
	pr(repo, files)
	assert any("not in the C, Ku or Ka band" in p for p in run()[0])


def test_too_large_fails(repo):
	files = good()
	files["inputs/receivers/satbox-test/vusolo4k.lamedb5"] = SCAN + "t:" + "x" * (650 * 1024) + "\n"
	pr(repo, files)
	assert any("at most 640 KB" in p for p in run()[0])


def test_one_size_limit_for_the_fetch_and_the_check(repo, tmp_path, monkeypatch):
	"""The workflow fetches the pull request with the filter the check prints (blobs up to MAX_BYTES), and the check
	reads the size from the tree, so a scan of 400 KB passes and one of 700 KB is refused for its size, never as
	"missing" (its blob is not fetched, and nothing is fetched later: GIT_NO_LAZY_FETCH)."""
	assert check_receiver_pr.fetch_filter() == f"blob:limit={check_receiver_pr.MAX_BYTES + 1}"
	pad = lambda kb: COMMENT * (kb * 1024 // len(COMMENT) + 1)
	big, mid = SCAN + pad(700), SCAN + pad(400)
	server = tmp_path / "server.git"
	git(tmp_path, "clone", "-q", "--bare", str(repo), str(server))
	git(server, "config", "uploadpack.allowFilter", "true")
	git(server, "config", "uploadpack.allowAnySHA1InWant", "true")
	results = {}
	for name, scan in (("mid", mid), ("big", big)):
		pr(repo, dict(good(), **{"inputs/receivers/satbox-test/vusolo4k.lamedb5": scan}))
		git(repo, "push", "-q", "--force", str(server), f"pr:refs/heads/pr-{name}")
		clone = tmp_path / f"clone-{name}"
		# as receiver-uploads.yml: a full checkout of the base, then the pull request with the filter
		git(tmp_path, "clone", "-q", "--no-checkout", "--single-branch", "--branch", "main", f"file://{server}", str(clone))
		git(clone, "fetch", "-q", f"--filter={check_receiver_pr.fetch_filter()}", f"file://{server}", f"refs/heads/pr-{name}")
		git(clone, "update-ref", "refs/heads/prhead", "FETCH_HEAD")
		git(clone, "remote", "remove", "origin")  # nothing can be fetched later, as in the workflow without credentials
		missing = git(clone, "rev-list", "--objects", "--missing=print", "prhead").count("\n?")
		assert missing == (1 if name == "big" else 0)  # only the large scan is left out by the fetch
		monkeypatch.chdir(clone)
		monkeypatch.setenv("GIT_NO_LAZY_FETCH", "1")  # only in the check step of receiver-uploads.yml
		results[name] = check_receiver_pr.check(git(clone, "rev-parse", "HEAD"), "prhead", "satbox-test")[0]
		monkeypatch.delenv("GIT_NO_LAZY_FETCH")
		monkeypatch.chdir(repo)
	assert results["mid"] == []
	# git can not tell the size of a blob the fetch left out: "larger than", never "missing" or an internal error
	assert any(p.endswith("vusolo4k.lamedb5 is larger than 640 KB, at most 640 KB is allowed") for p in results["big"]), results["big"]
	assert not any("missing" in p or "internal error" in p for p in results["big"])


def test_a_size_git_cannot_read_is_the_size_message(repo, monkeypatch):
	"""With GIT_NO_LAZY_FETCH (receiver-uploads.yml) a newer git refuses `ls-tree -l` for a blob that the filtered
	fetch left out (larger than MAX_BYTES). A failing `ls-tree -l` on a path that is in the tree means "too large",
	not an internal error; a path that is not there stays "missing"."""
	real = check_receiver_pr.git

	def git_without_large_blobs(*args):
		if args[:2] == ("ls-tree", "-l") and args[-1].endswith(".lamedb5"):
			raise subprocess.CalledProcessError(128, ["git", *args], b"", b"fatal: could not fetch blob: lazy fetching disabled")
		return real(*args)

	monkeypatch.setattr(check_receiver_pr, "git", git_without_large_blobs)
	pr(repo, good())
	problems = run()[0]
	assert any("vusolo4k.lamedb5 is larger than 640 KB" in p for p in problems), problems
	assert not any("missing" in p for p in problems)
	files = good()
	del files["inputs/receivers/satbox-test/vusolo4k.lamedb5"]
	pr(repo, files)
	problems = run()[0]
	assert any("vusolo4k.lamedb5 is missing" in p for p in problems), problems


def test_contributor_must_be_pr_author(repo):
	pr(repo, {"inputs/receivers/someone/vusolo4k.lamedb5": SCAN, "inputs/receivers/someone/vusolo4k.json": meta()})
	assert any('"contributor"' in p for p in run(author="someone")[0])


def test_extra_json_keys_and_wrong_positions_fail(repo):
	files = good()
	files["inputs/receivers/satbox-test/vusolo4k.json"] = meta(ip="10.20.30.2", positions=[130])
	pr(repo, files)
	problems = run()[0]
	assert any("not allowed" in p and "ip" in p for p in problems)
	assert any("differ from the positions" in p for p in problems)


def test_folder_of_another_account_fails(repo):
	"""The same receiver name in another folder is fine, but nobody may write in someone else's folder."""
	files = {"inputs/receivers/intruder/vusolo4k.lamedb5": SCAN, "inputs/receivers/intruder/vusolo4k.json": meta(contributor="intruder")}
	pr(repo, files)
	assert run(author="intruder")[0] == []
	assert any("your own folder" in p for p in run(author="satbox-test")[0])
	files = dict(good(), **{"inputs/receivers/intruder/vusolo4k.json": meta(contributor="intruder")})
	pr(repo, files)
	assert any("your own folder" in p for p in run()[0])


def test_account_folder_is_spelled_as_the_login_or_the_existing_folder(repo):
	"""The folder is the author's own (letter case ignored), but spelled exactly as the existing folder of the
	account, or for a first scan exactly as the login: a letter case variant (SATBOX-TEST/ next to satbox-test/) would
	be a second folder of one account."""
	files = {"inputs/receivers/SatBox-Test/vusolo4k.lamedb5": SCAN, "inputs/receivers/SatBox-Test/vusolo4k.json": meta()}
	pr(repo, files)
	assert any("spelled exactly" in p and "satbox-test" in p for p in run()[0])
	assert run("SatBox-Test")[0] == []  # the login as GitHub gives it
	pr(repo, good())
	git(repo, "merge", "-q", "pr")
	pr(repo, {"inputs/receivers/SATBOX-TEST/other.lamedb5": SCAN, "inputs/receivers/SATBOX-TEST/other.json": meta(name="other")})
	problems = run()[0]
	assert any("spelled exactly" in p and "satbox-test/" in p for p in problems)
	assert any("spelled exactly" in p for p in run("SATBOX-TEST")[0])  # a renamed login keeps the existing folder


def test_feeds_fleets_and_loose_files_are_refused(repo):
	# inputs/feeds/ and inputs/fleets/ are written only by the maintainers
	for path in ("inputs/feeds/lyngsat.json", "inputs/fleets/arabsat.json", "inputs/receivers/vusolo4k.json", "inputs/receivers/satbox-test/x/vusolo4k.json"):
		pr(repo, dict(good(), **{path: "{}"}))
		assert run()[0], path


def test_deleting_fails(repo):
	pr(repo, good())
	git(repo, "merge", "-q", "pr")
	git(repo, "checkout", "-q", "-B", "pr", "main")
	git(repo, "rm", "-q", "inputs/receivers/satbox-test/vusolo4k.json")
	git(repo, "-c", "user.name=s", "-c", "user.email=s@s", "commit", "-q", "-m", "del")
	git(repo, "checkout", "-q", "main")
	assert any("deleting files" in p for p in run()[0])


def cli(repo, tmp_path, *extra):
	r = subprocess.run([sys.executable, str(ROOT / "scripts" / "checks" / "receiver_pr.py"), "--base", "main", "--head", "pr",
		"--author", "satbox-test", "--summary", str(tmp_path / "s.md"), *extra], cwd=repo, capture_output=True, text=True)
	return r.returncode, (tmp_path / "s.md").read_text()


def merge(repo):
	git(repo, "merge", "-q", "--no-edit", "pr")


def test_command_line_exit_codes(repo, tmp_path):
	"""0 = merged automatically, 1 = refused, 3 = valid but reviewed first. The first scan of an account is
	no reason for a review (an account that is not trusted only makes proposals, see tests/receiver_pr/test_trust.py)."""
	pr(repo, {"inputs/receivers/satbox-test/vusolo4k.lamedb5": lines(10), "inputs/receivers/satbox-test/vusolo4k.json": meta(positions=[192])})
	code, text = cli(repo, tmp_path, "--author-created", "2020-01-01T00:00:00Z")
	assert code == 0 and "passed" in text and "first scan" not in text, text
	merge(repo)
	pr(repo, good())  # 2 transponders instead of 10: less than half
	code, text = cli(repo, tmp_path, "--author-created", "2020-01-01T00:00:00Z")
	assert code == 3 and "less than half" in text and "maintainer reviews" in text
	pr(repo, {"inputs/receivers/satbox-test/vusolo4k.json": meta(scanned="2026-12-13", positions=[192])})
	code, text = cli(repo, tmp_path, "--author-created", "2020-01-01T00:00:00Z")
	assert code == 0 and "passed" in text


def lines(n, start=11000000, sr=22000000):
	return "eDVB services /5/\n" + "".join(f"t:00c00000:{i:04x}:0001,s:{start + i * 10000}:{sr}:1:2:192:2:0:1:2:0:2\n" for i in range(n))


def reasons(author="satbox-test", receiver="satbox-test/vusolo4k", now=None):
	return check_receiver_pr.review_reasons("main", "pr", author, receiver, now=now)


def test_a_scan_that_changes_most_of_its_transponders_needs_review(repo):
	"""More than half of the t: lines new or changed (at least MIN_CHANGED_LINES) is reviewed."""
	pr(repo, dict(good(), **{"inputs/receivers/satbox-test/vusolo4k.lamedb5": lines(40)}))
	merge(repo)
	pr(repo, {"inputs/receivers/satbox-test/vusolo4k.lamedb5": lines(40, sr=27500000)})  # every line changed
	assert any("40 of its 40 transponders are new or changed" in r for r in reasons())
	pr(repo, {"inputs/receivers/satbox-test/vusolo4k.lamedb5": lines(30) + lines(10, start=12000000)[18:]})
	assert reasons() == []  # 10 of 40: a normal weekly change


def test_a_scan_that_grows_a_lot_needs_review(repo):
	"""More than twice the transponders of its previous version (and at least MIN_CHANGED_LINES more)."""
	pr(repo, dict(good(), **{"inputs/receivers/satbox-test/vusolo4k.lamedb5": lines(20)}))
	merge(repo)
	pr(repo, {"inputs/receivers/satbox-test/vusolo4k.lamedb5": lines(20) + lines(30, start=12000000)[18:]})
	assert any("50 transponders, more than twice the 20" in r for r in reasons())


def test_many_merges_of_one_account_in_a_day_need_review(repo):
	"""More than MAX_MERGES_PER_DAY automatic merges of one account in the last 24 hours are reviewed."""
	from datetime import datetime, timezone
	for i in range(check_receiver_pr.MAX_MERGES_PER_DAY):
		(repo / "inputs" / "receivers" / "satbox-test").mkdir(parents=True, exist_ok=True)
		(repo / "inputs" / "receivers" / "satbox-test" / "vusolo4k.json").write_text(meta(scanned=f"2026-12-1{i}"))
		git(repo, "add", ".")
		git(repo, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", f"receiver: SatBox-Test/vusolo4k: transponders (#{i})")
	(repo / "inputs" / "receivers" / "satbox-test" / "vusolo4k.lamedb5").write_text(SCAN)
	git(repo, "add", ".")
	git(repo, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "receiver: other/box: transponders (#9)")
	pr(repo, {"inputs/receivers/satbox-test/vusolo4k.json": meta(scanned="2026-12-19")})
	assert any(f"{check_receiver_pr.MAX_MERGES_PER_DAY} scans of this account were merged in the last 24 hours" in r for r in reasons())
	later = datetime.now(timezone.utc).timestamp() + 2 * 86400
	assert reasons(now=later) == []


def test_open_pull_requests_of_the_account_count_for_the_receiver_limit(repo, tmp_path):
	"""The limit of 5 receivers counted only main, so six pull requests with a new receiver each, opened at the
	same time, all passed. The earlier open pull requests of the account count: with them a new receiver above the
	limit is reviewed; an update of a receiver on main is not."""
	for i in range(3):
		pr(repo, {f"inputs/receivers/satbox-test/r{i}.lamedb5": SCAN, f"inputs/receivers/satbox-test/r{i}.json": meta(name=f"r{i}")})
		merge(repo)
	pr(repo, good())
	assert check_receiver_pr.review_reasons("main", "pr", "satbox-test", "satbox-test/vusolo4k", earlier_open=1) == []
	found = check_receiver_pr.review_reasons("main", "pr", "satbox-test", "satbox-test/vusolo4k", earlier_open=2)
	assert any("2 earlier pull requests of this account are still open" in r for r in found), found
	code, text = cli(repo, tmp_path, "--author-created", "2020-01-01T00:00:00Z", "--earlier-open", "4")
	assert code == 3 and "still open" in text, text
	assert cli(repo, tmp_path, "--author-created", "2020-01-01T00:00:00Z", "--earlier-open", "x")[0] == 2
	pr(repo, {"inputs/receivers/satbox-test/r1.json": meta(name="r1", scanned="2026-12-13")})
	assert check_receiver_pr.review_reasons("main", "pr", "satbox-test", "satbox-test/r1", earlier_open=4) == []


def test_account_age_is_required_and_checked(repo, tmp_path):
	pr(repo, good())
	assert cli(repo, tmp_path)[0] == 1  # no --author-created: refused
	young = (__import__("datetime").datetime.now(__import__("datetime").timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
	code, text = cli(repo, tmp_path, "--author-created", young)
	assert code == 1 and "30 days" in text
	assert check_receiver_pr.check("main", "pr", "satbox-test", "2020-01-01")[0] == []


def test_denylisted_account_and_receiver_are_refused(repo):
	(repo / "inputs").mkdir(exist_ok=True)
	(repo / "inputs" / "denylist.json").write_text(json.dumps({"accounts": {"666": {"login": "Mallory", "since": "2026-12-12", "reason": "x"}},
		"receivers": {"4242/vusolo4k": {"login": "satbox-test", "since": "2026-12-12", "reason": "y"}}}))
	git(repo, "add", "inputs/denylist.json")
	git(repo, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "deny")
	pr(repo, {"inputs/receivers/mallory/x1.lamedb5": SCAN, "inputs/receivers/mallory/x1.json": meta(name="x1", contributor="mallory"),
		"inputs/receivers/mallory/account.json": json.dumps({"id": 666, "login": "mallory"})})
	assert check_receiver_pr.check("main", "pr", "mallory", author_id=666)[0] == ["scans of this account are blocked by a maintainer"]
	pr(repo, with_id())
	assert run_id()[0] == ["scans of this receiver are blocked by a maintainer"]
	pr(repo, with_id({"inputs/receivers/satbox-test/attic.lamedb5": SCAN, "inputs/receivers/satbox-test/attic.json": meta(name="attic")}))
	assert run_id()[0] == []


def test_pull_request_cannot_change_the_denylist(repo):
	pr(repo, dict(good(), **{"inputs/denylist.json": '{"accounts": {}, "receivers": {}}'}))
	assert any("only files in" in p for p in run()[0])


def test_at_most_five_receivers_per_account(repo):
	for i in range(5):
		pr(repo, {f"inputs/receivers/satbox-test/r{i}.lamedb5": SCAN, f"inputs/receivers/satbox-test/r{i}.json": meta(name=f"r{i}")})
		merge(repo)
	pr(repo, good())
	assert any("at most 5 receivers" in p for p in run()[0])
	pr(repo, {"inputs/receivers/satbox-test/r1.json": meta(name="r1", scanned="2026-12-13")})
	assert run()[0] == []  # updating an existing receiver stays possible


def test_stream_selection_ranges(repo):
	bad = SCAN + "t:00c00000:03eb:0001,s:11240000:22000000:1:2:192:2:0:1:2:0:2,MIS/PLS:300:999999:7,T2MI:1:9000\n"
	pr(repo, dict(good(), **{"inputs/receivers/satbox-test/vusolo4k.lamedb5": bad}))
	problems = run()[0]
	for key in ("is_id 300", "pls_code 999999", "pls_mode 7", "t2mi_pid 9000"):
		assert any(key in p for p in problems), key


def test_big_drop_needs_review(repo):
	many = "eDVB services /5/\n" + "".join(f"t:00c00000:{i:04x}:0001,s:{11000000 + i * 10000}:22000000:1:2:192:2:0:1:2:0:2\n" for i in range(10))
	pr(repo, dict(good(), **{"inputs/receivers/satbox-test/vusolo4k.lamedb5": many}))
	merge(repo)
	pr(repo, good())  # 2 transponders instead of 10
	assert run()[0] == []
	assert any("less than half" in r for r in check_receiver_pr.review_reasons("main", "pr", "satbox-test", "satbox-test/vusolo4k"))


def test_summary_is_limited_and_mentions_are_harmless():
	text = check_receiver_pr.summary_text([f"@everyone line {i}" for i in range(30)], None, [])
	assert text.count("\n- ") == 21 and "... and 10 more" in text and "@everyone" not in text


def test_symlink_is_refused(repo):
	files = good()
	pr(repo, files)
	git(repo, "checkout", "-q", "pr")
	(repo / "inputs/receivers/satbox-test/vusolo4k.lamedb5").unlink()
	os.symlink("/etc/passwd", repo / "inputs/receivers/satbox-test/vusolo4k.lamedb5")
	git(repo, "add", "inputs/receivers/satbox-test/vusolo4k.lamedb5")
	git(repo, "-c", "user.name=s", "-c", "user.email=s@s", "commit", "-q", "-m", "link")
	git(repo, "checkout", "-q", "main")
	assert any("regular file" in p for p in run()[0])


def test_markup_in_region_or_dish_is_refused(repo):
	files = good()
	files["inputs/receivers/satbox-test/vusolo4k.json"] = meta(region="[click](http://evil)", dish="<img src=x>")
	pr(repo, files)
	problems = run()[0]
	assert any('"region"' in p for p in problems) and any('"dish"' in p for p in problems)


def test_real_band_edges_and_low_symbol_rates_pass(repo):
	"""Real satellites.xml files have Ku transponders at 10490 and 13550 MHz and symbol rates down to 80 kS/s."""
	scan = ("eDVB services /5/\n"
		"t:011a0000:0bb8:0002,s:10490000:80000:0:4:282:2:0:1:2:0:2\n"
		"t:011a0000:0bb9:0002,s:13550000:2000000:1:4:282:2:0:1:2:0:2\n")
	pr(repo, {"inputs/receivers/satbox-test/vusolo4k.lamedb5": scan, "inputs/receivers/satbox-test/vusolo4k.json": meta(positions=[282])})
	assert run()[0] == []
	pr(repo, {"inputs/receivers/satbox-test/vusolo4k.lamedb5": scan.replace("80000", "40000"), "inputs/receivers/satbox-test/vusolo4k.json": meta(positions=[282])})
	assert any("symbol rate 40000" in p for p in run()[0])


@pytest.mark.parametrize("over,expected", [
	({"format": None, "version": None}, "no known \"format\""),  # a description of an old plugin
	({"format": 3}, "no known \"format\""),
	({"format": True}, "no known \"format\""),
	({"version": "beta"}, "must be the plugin version"),
	({"version": "0.9"}, "older than the minimum 1.0"),
])
def test_format_and_version_of_the_description(repo, over, expected):
	(repo / "clients" / "common").mkdir(parents=True)
	(repo / "clients" / "common" / "minimum-version.json").write_text('{"minimum": "1.0", "message": "x"}\n')
	git(repo, "add", ".")
	git(repo, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "minimum")
	files = good()
	files["inputs/receivers/satbox-test/vusolo4k.json"] = meta(**over)
	pr(repo, files)
	problems = run()[0]
	assert any(expected in p for p in problems), problems
	assert all("opkg update && opkg upgrade" in p for p in problems if expected in p)


def test_newer_plugin_version_passes(repo):
	(repo / "clients" / "common").mkdir(parents=True)
	(repo / "clients" / "common" / "minimum-version.json").write_text('{"minimum": "1.0"}\n')
	git(repo, "add", ".")
	git(repo, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "minimum")
	files = good()
	files["inputs/receivers/satbox-test/vusolo4k.json"] = meta(version="1.2.1")
	pr(repo, files)
	assert run()[0] == []


def shallow_pr(tmp_path, files, depth=True):
	"""The workflow's situation: main checked out with history, the pull request head fetched from the fork; with
	--depth 1 the head has no history, so there is no merge base."""
	origin = tmp_path / "origin"
	origin.mkdir()
	git(origin, "init", "-q", "-b", "main")
	(origin / "README.md").write_text("x\n")
	git(origin, "add", ".")
	git(origin, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "base")
	git(origin, "checkout", "-q", "-b", "pr")
	for path, text in files.items():
		p = origin / path
		p.parent.mkdir(parents=True, exist_ok=True)
		p.write_text(text)
		git(origin, "add", path)
	git(origin, "-c", "user.name=s", "-c", "user.email=s@s", "commit", "-q", "-m", "scan")
	git(origin, "checkout", "-q", "main")
	(origin / "README.md").write_text("y\n")  # main moved on after the fork
	git(origin, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-am", "later")
	work = tmp_path / "work"
	git(tmp_path, "clone", "-q", "--branch", "main", f"file://{origin}", str(work))
	git(work, "fetch", "-q", *(["--depth", "1"] if depth else []), f"file://{origin}", "pr:refs/remotes/pr/head")
	return work


def test_head_fetched_with_history_is_checked(tmp_path, monkeypatch):
	work = shallow_pr(tmp_path, good(), depth=False)
	monkeypatch.chdir(work)
	problems, name = check_receiver_pr.check("origin/main", "refs/remotes/pr/head", "satbox-test")
	assert problems == [] and name == "satbox-test/vusolo4k"


def test_a_shallow_head_gives_an_explained_internal_error(tmp_path, monkeypatch):
	"""Before: git diff base...head stopped with exit 128 (no merge base) and the comment said nothing but 'Update the
	files in your fork'. Now the summary says what went wrong, and the exit code is 1."""
	work = shallow_pr(tmp_path, good(), depth=True)
	monkeypatch.chdir(work)
	summary = tmp_path / "summary.md"
	code = check_receiver_pr.main(["--base", "origin/main", "--head", "refs/remotes/pr/head", "--author", "satbox-test",
		"--author-created", "2020-01-01T00:00:00Z", "--summary", str(summary)])
	assert code == 1
	text = summary.read_text()
	assert text.startswith("Receiver check failed:") and "internal error in the check" in text
	assert "Traceback" not in text


def test_any_unexpected_error_is_summarised(tmp_path, monkeypatch, repo):
	def boom(*a, **k):
		raise RuntimeError("something broke")
	monkeypatch.setattr(check_receiver_pr, "check", boom)
	summary = tmp_path / "s.md"
	assert check_receiver_pr.main(["--base", "main", "--head", "main", "--author", "x", "--summary", str(summary)]) == 1
	assert "internal error in the check: something broke" in summary.read_text()


def test_the_workflow_fetches_the_head_with_history():
	text = (ROOT / ".github" / "workflows" / "receiver-uploads.yml").read_text()
	fetch = [line for line in text.splitlines() if "refs/pull/$NUMBER/head" in line or "fetch -q" in line]
	assert fetch and not any("--depth" in line for line in fetch)
	assert "internal error in the check" in text  # a comment even when the check wrote no summary


def test_what_the_scan_holds_for_the_commit_subject(repo, tmp_path):
	"""--what: "transponders and services" when the scan has s: lines, else "transponders" (the end of the subject of
	the merge; also for a refused pull request)."""
	pr(repo, good())
	assert check_receiver_pr.what_text("pr", "satbox-test/vusolo4k") == "transponders"
	code, _text = cli(repo, tmp_path, "--author-created", "2020-01-01T00:00:00Z", "--what", str(tmp_path / "what"))
	assert code == 0 and (tmp_path / "what").read_text() == "transponders\n"
	files = good()
	files["inputs/receivers/satbox-test/vusolo4k.lamedb5"] = SCAN + "s:0001:00c00000:03ea:0001:1:0:0,\"NPO 1\",p:NPO\n"
	pr(repo, files)
	assert check_receiver_pr.what_text("pr", "satbox-test/vusolo4k") == "transponders and services"
	assert check_receiver_pr.what_text("pr", "satbox-test/missing") == "transponders"
	assert check_receiver_pr.what_text("pr", None) == "transponders"
	code, _text = cli(repo, tmp_path, "--author-created", "2020-01-01T00:00:00Z", "--what", str(tmp_path / "what"))
	assert code == 0 and (tmp_path / "what").read_text() == "transponders and services\n", _text


def test_name_out_gives_the_checked_receiver_also_for_a_json_only_change(repo, tmp_path):
	"""--name-out: "account/receiver" of a valid pull request, for the subject of the merge. Also when the pull
	request only changes the .json (the merge job used to find the name in a changed .lamedb5 path only, and then
	merged without a subject: the subject became the title the contributor chose). Empty for a refused one."""
	pr(repo, good())
	merge(repo)
	pr(repo, {"inputs/receivers/satbox-test/vusolo4k.json": meta(scanned="2026-12-13")})
	out = tmp_path / "name"
	code, _text = cli(repo, tmp_path, "--author-created", "2020-01-01T00:00:00Z", "--name-out", str(out))
	assert code == 0 and out.read_text() == "satbox-test/vusolo4k\n", _text
	pr(repo, {"inputs/feeds/x.xml": "<x/>"})
	code, _text = cli(repo, tmp_path, "--author-created", "2020-01-01T00:00:00Z", "--name-out", str(out))
	assert code == 1 and out.read_text() == ""


EVIL_KEY = "[click here to fix](https://evil.example) ![x](https://evil.example/t.png)"


def markup_outside_code(text):
	"""Links, images or tags that GitHub would render: unescaped ]( or < outside `code spans`."""
	import re
	plain = re.sub(r"`[^`\n]*`", "", text)
	return re.findall(r"(?<!\\)\]\(|(?<!\\)<", plain)


def test_unknown_json_keys_are_shown_as_code_in_the_comment(repo, tmp_path):
	"""A key of the .json is text from the pull request; in the comment of github-actions[bot] it must not
	become a link or an image."""
	files = good()
	description = json.loads(files["inputs/receivers/satbox-test/vusolo4k.json"])
	description[EVIL_KEY] = 1
	files["inputs/receivers/satbox-test/vusolo4k.json"] = json.dumps(description)
	pr(repo, files)
	code, text = cli(repo, tmp_path, "--author-created", "2020-01-01T00:00:00Z")
	assert code == 1 and "not allowed in the .json file" in text, text
	assert not markup_outside_code(text), text


def test_the_summary_escapes_markup_outside_code_and_limits_each_problem():
	"""Safety net in summary_text for any problem or reason that ever carries text from the pull request."""
	text = check_receiver_pr.summary_text([EVIL_KEY + " <img src=x>", "`[kept as code](x)` " + "y" * 1000], None, [])
	assert not markup_outside_code(text), text
	assert "`[kept as code](x)`" in text  # inside a code span nothing is a link, and a backslash would show
	assert max(len(line) for line in text.splitlines()) < 400
	text = check_receiver_pr.summary_text([], "satbox-test/vusolo4k", [EVIL_KEY])
	assert not markup_outside_code(text) and "`satbox-test/vusolo4k`" in text


def commit_tree(repo, tree, *parents, message="scan"):
	args = ["-c", "user.name=s", "-c", "user.email=s@s", "commit-tree", tree, "-m", message]
	for parent in parents:
		args += ["-p", parent]
	return git(repo, *args)


def test_a_head_with_two_merge_bases_is_refused(repo):
	"""Main holds a merge commit (as "Merge pull request" makes it). A head whose parents are the two parents of
	that merge has two merge bases with main; git diff main...head picks one of them and shows only the scan, while
	the squash GitHub makes (with a virtual merge base) also undoes the merged branch. Refused: sync the fork first."""
	pr(repo, good())
	merge(repo)  # main: base -> scan (fast forward)
	first = git(repo, "rev-parse", "main")
	git(repo, "checkout", "-q", "-b", "side", "main")
	(repo / "data.json").write_text("new\n")
	git(repo, "add", "data.json")
	git(repo, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "side")
	side = git(repo, "rev-parse", "side")
	git(repo, "checkout", "-q", "main")
	(repo / "README.md").write_text("main moved on\n")
	git(repo, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-am", "main")
	main_parent = git(repo, "rev-parse", "main")
	git(repo, "-c", "user.name=k", "-c", "user.email=k@k", "merge", "-q", "--no-ff", "--no-edit", "side")
	# The head: an older scan on the tree of main's first parent, with both parents of the merge commit.
	git(repo, "checkout", "-q", "--detach", main_parent)
	(repo / "inputs/receivers/satbox-test/vusolo4k.json").write_text(meta(scanned="2026-12-13"))
	git(repo, "add", ".")
	tree = git(repo, "write-tree")
	git(repo, "checkout", "-q", "main")
	head = commit_tree(repo, tree, main_parent, side)
	git(repo, "branch", "-f", "pr", head)
	assert len(git(repo, "merge-base", "--all", "main", "pr").split()) == 2
	problems, name = run()
	assert name is None and len(problems) == 1 and "more than one merge base" in problems[0], problems
	# An ordinary pull request behind main (made before the merge) has one merge base and passes.
	git(repo, "checkout", "-q", "-B", "pr", main_parent)
	(repo / "inputs/receivers/satbox-test/vusolo4k.json").write_text(meta(scanned="2026-12-13"))
	git(repo, "-c", "user.name=s", "-c", "user.email=s@s", "commit", "-q", "-am", "scan")
	git(repo, "checkout", "-q", "main")
	assert run() == ([], "satbox-test/vusolo4k")
	assert first  # the first scan is on main



def test_acceptance_two_merge_bases_exit_1_and_a_branch_that_merged_main_exit_0(repo, tmp_path):
	"""On the command line: main holds a merge commit; a head with both of its parents (the tree of
	the first parent plus a scan) would undo the merged branch in a squash merge and exits 1. A normal pull request
	whose branch merged main afterwards (git merge main, then the scan) exits 0 and shows only its scan."""
	pr(repo, good())
	merge(repo)
	git(repo, "checkout", "-q", "-b", "side", "main")
	(repo / "data.json").write_text("new\n")
	git(repo, "add", "data.json")
	git(repo, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "side")
	side = git(repo, "rev-parse", "side")
	git(repo, "checkout", "-q", "main")
	(repo / "README.md").write_text("main moved on\n")
	git(repo, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-am", "main")
	main_parent = git(repo, "rev-parse", "main")
	git(repo, "-c", "user.name=k", "-c", "user.email=k@k", "merge", "-q", "--no-ff", "--no-edit", "side")
	git(repo, "checkout", "-q", "--detach", main_parent)
	(repo / "inputs/receivers/satbox-test/vusolo4k.json").write_text(meta(scanned="2026-12-13"))
	git(repo, "add", ".")
	tree = git(repo, "write-tree")
	git(repo, "checkout", "-q", "main")
	git(repo, "branch", "-f", "pr", commit_tree(repo, tree, main_parent, side))
	# what a merge of this head would do to main: data.json of the merged branch is gone
	git(repo, "reset", "-q", "--hard")
	git(repo, "checkout", "-q", "--detach", "main")
	git(repo, "-c", "user.name=k", "-c", "user.email=k@k", "merge", "-q", "--squash", "pr")
	assert "data.json" in git(repo, "diff", "--cached", "--name-only").split()
	git(repo, "reset", "-q", "--hard")
	git(repo, "checkout", "-q", "main")
	code, text = cli(repo, tmp_path, "--author-created", "2020-01-01T00:00:00Z")
	assert code == 1 and "more than one merge base" in text, text
	# A contributor's branch made before the merge commit that merged main afterwards: one merge base, exit 0.
	git(repo, "checkout", "-q", "-B", "pr", main_parent)
	git(repo, "-c", "user.name=s", "-c", "user.email=s@s", "merge", "-q", "--no-ff", "--no-edit", "main")
	(repo / "inputs/receivers/satbox-test/vusolo4k.json").write_text(meta(scanned="2026-12-14"))
	git(repo, "-c", "user.name=s", "-c", "user.email=s@s", "commit", "-q", "-am", "scan")
	git(repo, "checkout", "-q", "main")
	assert len(git(repo, "merge-base", "--all", "main", "pr").split()) == 1
	assert check_receiver_pr.changed("main", "pr") == [["M", "inputs/receivers/satbox-test/vusolo4k.json"]]
	code, text = cli(repo, tmp_path, "--author-created", "2020-01-01T00:00:00Z")
	assert code == 0 and "passed" in text, text


def test_a_head_with_a_root_commit_main_does_not_have_is_refused(repo):
	"""A head that also descends from another history (such as a data branch) could be squashed into that branch
	once the pull request's base is changed. Its extra root commit is refused, whatever the base."""
	git(repo, "checkout", "-q", "--orphan", "history")
	git(repo, "rm", "-q", "-rf", ".")
	(repo / "satellites.xml").write_text("<satellites/>\n")
	git(repo, "add", ".")
	git(repo, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "history")
	history = git(repo, "rev-parse", "history")
	git(repo, "checkout", "-q", "main")
	pr(repo, good())
	tree = git(repo, "rev-parse", "pr^{tree}")
	head = commit_tree(repo, tree, git(repo, "rev-parse", "pr"), history)
	git(repo, "branch", "-f", "pr", head)
	problems, name = run()
	assert name is None and len(problems) == 1 and "history that main does not have" in problems[0], problems


# --- the GitHub account id, not the login --------------------------------------------------------------------------

SATBOX_ID = 4242


def account_file(login="satbox-test", account_id=SATBOX_ID):
	return json.dumps({"id": account_id, "login": login})


def with_id(files=None, login="satbox-test", account_id=SATBOX_ID):
	return dict(files or good(), **{f"inputs/receivers/{login}/account.json": account_file(login, account_id)})


def run_id(author="satbox-test", author_id=SATBOX_ID):
	return check_receiver_pr.check("main", "pr", author, author_id=author_id)


def test_a_new_folder_needs_the_account_id_of_the_author(repo):
	pr(repo, good())
	assert any("account.json" in p and "account id" in p for p in run_id()[0])
	pr(repo, with_id())
	assert run_id() == ([], "satbox-test/vusolo4k")
	pr(repo, with_id(account_id=99))  # someone else's id
	assert any("account.json" in p for p in run_id()[0])
	pr(repo, with_id(login="satbox-test") | {"inputs/receivers/satbox-test/account.json": '{"id": 4242, "login": "x", "more": 1}'})
	assert any("account.json" in p for p in run_id()[0])


def test_a_freed_login_does_not_take_over_the_folder(repo):
	"""The folder of a login that was renamed or deleted: another account (other id) that takes the login is refused."""
	pr(repo, with_id())
	merge(repo)
	pr(repo, {"inputs/receivers/satbox-test/vusolo4k.json": meta(scanned="2026-12-13")})  # account.json is there already
	assert run_id() == ([], "satbox-test/vusolo4k")
	problems = run_id(author_id=777)[0]
	assert any("another GitHub account" in p for p in problems)


def test_a_renamed_account_is_reviewed(repo):
	"""The same id under another login, with an earlier merged scan under the old name: review
	(exit 3) with the reason; a maintainer moves the folder."""
	pr(repo, with_id())
	merge(repo)
	files = {"inputs/receivers/newname/vusolo4k.lamedb5": SCAN,
		"inputs/receivers/newname/vusolo4k.json": meta(contributor="newname")}
	pr(repo, with_id(files, login="newname"))
	problems, name = run_id(author="newname")
	assert problems == [] and name == "newname/vusolo4k"
	reasons = check_receiver_pr.review_reasons("main", "pr", "newname", name, author_id=SATBOX_ID)
	assert any("satbox-test" in r and "same GitHub account" in r for r in reasons)


def test_the_denylist_blocks_the_id_also_after_a_rename(repo):
	(repo / "inputs").mkdir(exist_ok=True)
	(repo / "inputs" / "denylist.json").write_text(json.dumps({"accounts": {str(SATBOX_ID): {"login": "old-name",
		"since": "2026-12-18", "reason": "x"}}, "receivers": {}}))
	git(repo, "add", "inputs/denylist.json")
	git(repo, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "deny")
	pr(repo, with_id())
	assert run_id()[0] == ["scans of this account are blocked by a maintainer"]
	pr(repo, with_id(account_id=5))
	assert run_id(author_id=5)[0] == []


def test_no_receiver_may_be_called_account(repo):
	pr(repo, with_id({"inputs/receivers/satbox-test/account.lamedb5": SCAN,
		"inputs/receivers/satbox-test/account.json": meta(name="account")}))
	assert run_id()[0]


def test_the_workflow_passes_the_account_id():
	text = (ROOT / ".github" / "workflows" / "receiver-uploads.yml").read_text()
	assert "AUTHOR_ID: ${{ github.event.pull_request.user.id }}" in text and '--author-id "$AUTHOR_ID"' in text


# --- versions compare as numbers with missing parts as 0; an rc version is no error ----------------------------------

def test_versions_with_a_different_number_of_parts_compare_equal():
	vt = check_receiver_pr.version_tuple
	assert vt("1.0") == vt("1.0.0") == vt("1") == (1, 0, 0, 0)
	assert not vt("1.0") < vt("1.0.0")
	assert vt("1.0.0") < vt("1.0.1") < vt("1.1") < vt("1.10")
	for bad in ("", "v1.0", "1.0-beta", None, 1.0, "1..0", "rc1"):
		assert vt(bad) is None


@pytest.mark.parametrize("version", ["1.0.0", "1.0", "1.1rc1", "1.1-rc2", "1.0.2~rc1"])
def test_a_version_equal_to_the_minimum_or_an_rc_passes(version):
	problems = []
	check_receiver_pr.check_json(meta(version=version), "vusolo4k", "satbox-test", problems, "1.0.0")
	assert not any("version" in p for p in problems), problems


# --- free text, and a scan that would not be merged as it was checked ----------------------------------------------------

def test_only_the_comment_line_of_the_plugin_is_accepted(repo):
	sys.path.insert(0, str(ROOT / "clients" / "common"))
	import channel_lists_update
	assert channel_lists_update.HEADER == "eDVB services /5/\n" + COMMENT == "eDVB services /5/\n" + check_receiver_pr.COMMENT + "\n"
	for text in ("# BUY NOW https://spam.example/\n", "#\n", COMMENT.strip() + " and more\n"):
		pr(repo, dict(good(), **{"inputs/receivers/satbox-test/vusolo4k.lamedb5": SCAN + text}))
		assert [p for p in run()[0] if "comment" in p], text


def test_a_key_twice_in_a_json_file_is_refused(repo):
	twice = '{"name": "free text", ' + meta()[1:]
	pr(repo, dict(good(), **{"inputs/receivers/satbox-test/vusolo4k.json": twice}))
	assert any("twice" in p for p in run()[0])
	nested = meta(format=2, dish=None, dishes=[{"size": "75-80", "positions": [192, 282]}]).replace('{"size"', '{"size": "free text", "size"')
	pr(repo, dict(good(), **{"inputs/receivers/satbox-test/vusolo4k.json": nested}))
	assert any("twice" in p for p in run()[0])
	pr(repo, with_id() | {"inputs/receivers/satbox-test/account.json": '{"login": "free text", ' + account_file()[1:]})
	assert any("account.json" in p for p in run_id()[0])


@pytest.mark.parametrize("name, reviewed", [("NPO 1", False), ("Visit https://spam.example", True), ("<b>x</b>", True)])
def test_a_channel_name_with_a_link_or_markup_is_reviewed(repo, name, reviewed):
	line = f's:0001:00c00000:03ea:0001:1:0:0,"{name}",p:Provider\n'
	pr(repo, dict(good(), **{"inputs/receivers/satbox-test/vusolo4k.lamedb5": SCAN + line}))
	assert run()[0] == []
	assert bool(reasons()) is reviewed
	merge(repo)
	pr(repo, {"inputs/receivers/satbox-test/vusolo4k.json": meta(scanned="2026-12-13")})
	assert reasons() == []  # a maintainer accepted the name with the version on main


def test_a_scan_that_main_changed_since_is_uploaded_again(repo):
	"""The squash of GitHub joins three versions: with other lines changed on main the result is a file nobody checked."""
	first = lines(10)
	pr(repo, dict(good(), **{"inputs/receivers/satbox-test/vusolo4k.lamedb5": first, "inputs/receivers/satbox-test/vusolo4k.json":
		meta(positions=[192])}))
	merge(repo)
	old = git(repo, "rev-parse", "main")
	pr(repo, {"inputs/receivers/satbox-test/vusolo4k.lamedb5": lines(11)})
	git(repo, "branch", "-f", "second", "pr")
	pr(repo, {"inputs/receivers/satbox-test/vusolo4k.lamedb5": first + "t:00c00000:0063:0001,s:12500000:22000000:1:2:192:2:0:1:2:0:2\n"})
	assert run()[0] == []
	merge(repo)
	assert old != git(repo, "rev-parse", "main")
	git(repo, "branch", "-f", "pr", "second")
	problems = run()[0]
	assert len(problems) == 1 and "changed on main" in problems[0] and "upload" in problems[0], problems


def test_another_receiver_of_the_account_may_change_on_main(repo):
	pr(repo, with_id())
	git(repo, "branch", "-f", "second", "pr")
	pr(repo, with_id({"inputs/receivers/satbox-test/other.lamedb5": SCAN, "inputs/receivers/satbox-test/other.json": meta(name="other")}))
	merge(repo)
	git(repo, "branch", "-f", "pr", "second")
	assert run_id() == ([], "satbox-test/vusolo4k")


def test_open_pull_requests_count_for_the_scans_of_a_day(repo):
	pr(repo, good())
	merge(repo)
	pr(repo, {"inputs/receivers/satbox-test/vusolo4k.json": meta(scanned="2026-12-13")})
	most = check_receiver_pr.MAX_MERGES_PER_DAY

	def found(earlier):
		return check_receiver_pr.review_reasons("main", "pr", "satbox-test", "satbox-test/vusolo4k", earlier_open=earlier)
	assert found(most - 1) == []
	assert any("24 hours" in r and f"{most} earlier pull requests" in r for r in found(most))


def test_a_pull_request_with_only_the_account_file_is_explained(repo, tmp_path):
	pr(repo, {"inputs/receivers/satbox-test/account.json": account_file()})
	code, text = cli(repo, tmp_path, "--author-created", "2020-01-01T00:00:00Z", "--author-id", str(SATBOX_ID))
	assert code == 1 and "no receiver" in text and "internal error" not in text, text


def test_an_rc_of_an_older_version_is_still_too_old():
	problems = []
	check_receiver_pr.check_json(meta(version="0.9rc1"), "vusolo4k", "satbox-test", problems, "1.0.0")
	assert any("older than the minimum 1.0.0" in p for p in problems), problems


def with_tuner(entry=None, **over):
	signal = [{"pos": 192, "freq": 11229000, "pol": 1, "sr": 22000000, "lock": 1, **(entry or {})}]
	return {"inputs/receivers/satbox-test/vusolo4k.lamedb5": SCAN, "inputs/receivers/satbox-test/vusolo4k.json":
		meta(format=2, dish=None, dishes=[{"size": "75-80", "positions": [192, 282]}], signal=signal, **over)}


@pytest.mark.parametrize("files,word", [
	(with_tuner({"tuner": "Vuplus DVB-S NIM(AVL6222)"}, tuner="Vuplus DVB-S NIM(7376 FBC)"), None),
	(with_tuner({"tuner": "<script>"}), 'entry 1 of "signal"'),
	(with_tuner({"tuner": 1}), 'entry 1 of "signal"'),
	(with_tuner(tuner="x" * 41), '"tuner" must be the name of a tuner'),
])
def test_the_tuner_of_a_scan_and_of_a_lock(repo, files, word):
	"""dvbgen/tuners.py: a name the driver gives, nothing else."""
	pr(repo, files)
	problems = " ".join(str(p) for p in run()[0])
	assert (word in problems) if word else "tuner" not in problems


# --- the last sentence of a refusal, and the comments after the check ----------------------------------------------------

UPDATE_FILES = "Update your files"


def refusal(problems):
	return check_receiver_pr.summary_text(problems, None, [])


def test_only_a_problem_in_the_files_asks_to_update_them(repo):
	pr(repo, dict(good(), **{"inputs/receivers/satbox-test/vusolo4k.json": meta(region="Nowhere")}))
	assert refusal(run()[0]).rstrip().endswith(check_receiver_pr.UPDATE_FILES)
	pr(repo, {"inputs/receivers/someone/box.lamedb5": SCAN})
	assert UPDATE_FILES in refusal(run()[0])


def test_a_young_account_reads_from_which_date_its_scans_are_accepted(repo):
	from datetime import datetime, timezone
	pr(repo, good())
	def at(created, now):
		return check_receiver_pr.check("main", "pr", "satbox-test", created, datetime.fromisoformat(now).replace(tzinfo=timezone.utc))[0]
	problems = at("2026-12-01T15:00:00Z", "2026-12-24T16:00:00")
	text = refusal(problems)
	assert "your account is 23 days old; scans are accepted from 2027-01-01" in text
	assert "Your files are not the cause" in text and "close and reopen" in text and UPDATE_FILES not in text
	# the whole day that is named is good, the day before is not yet
	assert at("2026-12-01T15:00:00Z", "2027-01-01T00:00:00") == [] and at("2026-12-01T15:00:00Z", "2026-12-31T14:59:00")
	assert "from 2026-12-31" in at("2026-12-01T00:00:00Z", "2026-12-02T01:00:00")[0]
	assert "is 1 day old" in at("2026-12-01T00:00:00Z", "2026-12-02T01:00:00")[0]


def test_an_account_whose_age_is_not_known_can_try_again(repo):
	pr(repo, good())
	text = refusal(check_receiver_pr.check("main", "pr", "satbox-test", "")[0])
	assert "could not be read" in text and "close and reopen" in text and UPDATE_FILES not in text


@pytest.mark.parametrize("deny", [{"accounts": {"4242": {}}}, {"receivers": {"4242/vusolo4k": {}}}], ids=["account", "receiver"])
def test_a_blocked_account_or_receiver_reads_that_uploading_again_does_not_help(repo, deny):
	(repo / "inputs").mkdir()
	(repo / "inputs" / "denylist.json").write_text(json.dumps(deny))
	git(repo, "add", "inputs/denylist.json")
	git(repo, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "deny")
	pr(repo, with_id())
	text = refusal(run_id()[0])
	assert "blocked by a maintainer" in text and "Uploading again does not help" in text and "open an issue" in text
	assert UPDATE_FILES not in text


def test_a_receiver_too_many_is_not_the_fault_of_the_files(repo):
	for i in range(5):
		pr(repo, {f"inputs/receivers/satbox-test/r{i}.lamedb5": SCAN, f"inputs/receivers/satbox-test/r{i}.json": meta(name=f"r{i}")})
		merge(repo)
	pr(repo, good())
	text = refusal(run()[0])
	assert "at most 5 receivers" in text and "Your files are not the cause" in text and UPDATE_FILES not in text


def test_a_pull_request_that_is_no_scan_is_left_to_a_maintainer_whatever_the_age_of_the_account(repo):
	pr(repo, {"docs/page.md": "x\n"})
	from datetime import datetime, timezone
	for created in (None, "", datetime.now(timezone.utc).isoformat()):
		text = refusal(check_receiver_pr.check("main", "pr", "satbox-test", created)[0])
		assert "only files in" in text and "a maintainer reviews the pull request by hand" in text
		assert UPDATE_FILES not in text and "days old" not in text


def test_an_error_of_the_check_does_not_ask_for_other_files(tmp_path, monkeypatch, repo):
	def boom(*a, **k):
		raise RuntimeError("something broke")
	monkeypatch.setattr(check_receiver_pr, "check", boom)
	assert check_receiver_pr.main(["--base", "main", "--head", "main", "--author", "x", "--summary", str(tmp_path / "s")]) == 1
	assert UPDATE_FILES not in (tmp_path / "s").read_text()


RUN = "https://github.com/o/r/actions/runs/1"


def test_the_error_line_of_the_generator_is_shown_short_and_harmless(tmp_path):
	evil = "\x1b[31m::error::ValueError: `](http://evil) <img src=x> @everyone \u202e\x00 ![x](y)` " + "z" * 500
	(tmp_path / "error").write_text(evil + "\n")
	assert check_receiver_pr.main(["--generator-stops", str(tmp_path / "error"), "--run", RUN, "--summary", str(tmp_path / "s")]) == 0
	text = (tmp_path / "s").read_text()
	assert f"[The whole log]({RUN})" in text and UPDATE_FILES not in text
	before, shown, after = text.split("`")  # one code span: nothing of the line is outside it
	assert shown.startswith("ValueError: '](http://evil)") and shown.endswith("z ...") and len(shown) < 220
	assert "@everyone" not in text and "\u202e" not in text and "\x00" not in text and "\x1b" not in text
	assert "evil" not in before + after


def test_a_generator_without_an_error_line_still_gives_the_link(tmp_path):
	check_receiver_pr.main(["--generator-stops", str(tmp_path / "none"), "--run", RUN, "--summary", str(tmp_path / "s")])
	text = (tmp_path / "s").read_text()
	assert RUN in text and "last error" not in text


SCAN_FILES = ["inputs/receivers/anna/box.lamedb5", "inputs/receivers/anna/box.json", "inputs/receivers/anna/account.json"]


def merged(paths, author_id=4242):
	return check_receiver_pr.merged_text(paths, author_id, "https://example.org/docs")


def test_a_merged_scan_of_an_unknown_account_reads_that_it_only_makes_proposals():
	text = merged(SCAN_FILES)
	assert "next run" in text and "only makes proposals" in text and "](https://example.org/docs)" in text
	assert "anna" not in text and "box" not in text  # nothing of the pull request
	assert merged(SCAN_FILES[1:2]) == text  # only the description changed


def test_a_merged_scan_of_a_trusted_account_does_not():
	trusted = json.loads((ROOT / "curated" / "trusted-receivers.json").read_text())["accounts"][0]["id"]
	text = merged(SCAN_FILES, trusted)
	assert "next run" in text and "proposals" not in text


@pytest.mark.parametrize("paths", [[], ["README.md"], SCAN_FILES + ["README.md"], ["inputs/receivers/README.md"],
	SCAN_FILES[2:], SCAN_FILES + ["inputs/receivers/anna/other.json"], ["inputs/receivers/anna/x/box.json"],
	["inputs/receivers/anna/B@x.json"]])
def test_a_merge_that_is_no_scan_of_one_receiver_gets_no_comment(paths):
	assert merged(paths) == ""


@pytest.mark.parametrize("deny", [{"accounts": {"4242": {}}}, {"receivers": {"4242/box": {}}}])
def test_a_blocked_scan_gets_no_comment_after_the_merge(monkeypatch, deny):
	monkeypatch.setattr(check_receiver_pr.Denylist, "load", classmethod(lambda cls, path=None: cls(deny)))
	assert merged(SCAN_FILES) == ""
