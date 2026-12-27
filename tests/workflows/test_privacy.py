"""scripts/checks/privacy.py: no personal details in the repository (docs/maintainers/privacy.md). The tests make
their own forbidden word with its own hash; they never use one of the real words."""
import importlib.util
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "checks" / "privacy.py"
spec = importlib.util.spec_from_file_location("privacy_check", SCRIPT)
privacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(privacy)


def word():
	return "zq" + secrets.token_hex(6)


def hashes_for(*words, scope="all"):
	return {privacy.word_hash(w): (n, scope) for n, w in enumerate(words, 1)}


def test_the_repository_has_no_personal_details():
	findings = privacy.check(str(ROOT))
	assert not findings, "\n".join("%s:%d: %s" % f for f in findings)


def test_the_hash_list_holds_only_hashes_and_the_allowlist_is_valid():
	hashes = privacy.load_hashes()
	assert hashes and all(scope in ("all", "text") for _, scope in hashes.values())
	privacy.load_allowlist()


def test_a_forbidden_word_makes_it_fail_without_showing_the_word(tmp_path):
	secret = word()
	(tmp_path / "notes.md").write_text("first line\nthe owner is %s, see %s.example.org\n" % (secret.title(), secret))
	findings = privacy.check(str(tmp_path), hashes_for(word(), secret), [])
	assert findings == [("notes.md", 2, "forbidden word no. 2")]
	assert secret not in repr(findings).lower()


def test_whole_tokens_only(tmp_path):
	secret = word()
	(tmp_path / "a.txt").write_text("%snl and x%s\n" % (secret, secret))
	(tmp_path / "b.txt").write_text("%s_box\n" % secret)
	findings = privacy.check(str(tmp_path), hashes_for(secret), [])
	assert findings == [("b.txt", 1, "forbidden word no. 1")]  # "_" ends a token, a longer token is no hit


def test_domain_names_as_a_whole_and_per_label(tmp_path):
	secret = word()
	(tmp_path / "a.txt").write_text("https://home.%s.com/\n" % secret)
	(tmp_path / "b.txt").write_text("host home.%s.com\n" % secret.upper())
	assert len(privacy.check(str(tmp_path), hashes_for(secret), [])) == 2
	assert len(privacy.check(str(tmp_path), hashes_for("home.%s.com" % secret), [])) == 2


def test_file_names_are_checked(tmp_path):
	secret = word()
	(tmp_path / ("%s-box" % secret)).mkdir()
	(tmp_path / ("%s-box" % secret) / "x.json").write_text("{}\n")
	findings = privacy.check(str(tmp_path), hashes_for(secret), [])
	assert findings and findings[0][2] == "forbidden word no. 1 in the file name"
	assert secret not in repr(findings) and findings[0][0] == "***-box/x.json"


def test_the_path_is_masked_in_every_finding(tmp_path):
	"""A finding in the content of a file whose name holds a forbidden word shows the path masked too, so the word
	does not end up in a log."""
	secret = word()
	(tmp_path / secret).mkdir()
	(tmp_path / secret / "x.json").write_text('{"login": "%s"}\n' % secret)
	findings = privacy.check(str(tmp_path), hashes_for(secret), [])
	assert ("***/x.json", 1, "forbidden word no. 1") in findings
	assert secret not in repr(findings)


def test_words_with_the_scope_text_are_allowed_in_channel_data(tmp_path):
	secret = word()
	(tmp_path / "inputs" / "feeds").mkdir(parents=True)
	(tmp_path / "inputs" / "feeds" / "f.json").write_text('{"name": "%s TV HD"}\n' % secret)
	(tmp_path / "lamedb5").write_text('s:1,"%s TV HD"\n' % secret)
	(tmp_path / "code.py").write_text("# %s\n" % secret)
	assert [f[0] for f in privacy.check(str(tmp_path), hashes_for(secret, scope="text"), [])] == ["code.py"]
	assert len(privacy.check(str(tmp_path), hashes_for(secret), [])) == 3


def ip(*parts):
	"""Built at run time, so this file does not trip the check itself."""
	return ".".join(str(p) for p in parts)


AT = "@"


def test_private_addresses_and_email(tmp_path):
	(tmp_path / "a.md").write_text(
		"box at %s\nnas %s:8080\nrouter %s\nok %s 192.0.2.7 198.51.100.4 v%s.4\n"
		% (ip(192, 168, 1, 20), ip(10, 1, 2, 3), ip(172, 20, 0, 1), ip(172, 32, 0, 1), ip(10, 1, 2, 3))
		+ "mail someone" + AT + "gmail.com\nok 1+x@users.noreply.github.com name@example.org t@example.invalid\n"
		"ok github-actions[bot]@users.noreply.github.com git@github.com:o/r.git https://u:p@host.example.net/x\n")
	findings = privacy.check(str(tmp_path), {}, [])
	assert [f[1] for f in findings] == [1, 2, 3, 5]
	assert ip(192, 168) not in repr(findings) and "gmail" not in repr(findings)


def test_the_allowlist(tmp_path):
	(tmp_path / "tests").mkdir()
	(tmp_path / "tests" / "t.py").write_text('HOST = "%s"\nOTHER = "%s"\n' % (ip(10, 20, 30, 2), ip(10, 9, 9, 9)))
	allow = [("tests/*", "ip", "10.20.30.*")]
	assert [f[1] for f in privacy.check(str(tmp_path), {}, allow)] == [2]


def test_hash_prints_only_the_hash():
	secret = word()
	out = subprocess.run([sys.executable, str(SCRIPT), "--hash", secret], capture_output=True, text=True, check=True)
	assert out.stdout.strip() == privacy.word_hash(secret) and secret not in out.stdout + out.stderr


def test_the_command_fails_on_a_finding(tmp_path):
	(tmp_path / "a.txt").write_text("someone" + AT + "gmail.com\n")
	out = subprocess.run([sys.executable, str(SCRIPT), "--root", str(tmp_path)], capture_output=True, text=True)
	assert out.returncode == 1 and "a.txt:1: e-mail address" in out.stdout


def test_needs_of_the_test_overview_never_say_bought(tmp_path):
	(tmp_path / "docs" / "maintainers").mkdir(parents=True)
	(tmp_path / "docs" / "maintainers" / "testing-matrix.json").write_text(
		'{"needs": {\n "N1": {"title": "a", "why": "b", "state": "needed"},\n'
		' "N2": {"title": "a", "why": "b", "state": "bought"},\n'
		' "N3": {"title": "a", "why": "Ordered; it arrives in May.", "state": "needed"}}}\n')
	assert [f[1:] for f in privacy.check(str(tmp_path), {}, [])] == [
		(3, "need N2: state must be needed, waiting or available (no purchases in public)"),
		(4, 'need N3: says that something was bought or ordered; write "needed"')]


def test_a_forbidden_phrase_also_across_a_line_break_and_an_underscore(tmp_path):
	a, b = word(), word()
	(tmp_path / "a.py").write_text("x = 1\n# the %s\n# %s rule\nNAME = '%s_%s'\n%s alone\n" % (a, b, a.upper(), b.upper(), a))
	(tmp_path / "inputs" / "feeds").mkdir(parents=True)
	(tmp_path / "inputs" / "feeds" / "f.json").write_text("%s %s\n" % (a, b))
	findings = privacy.check(str(tmp_path), {privacy.word_hash("%s %s" % (a, b)): (1, "all")}, [])
	assert findings == [("a.py", 2, "forbidden phrase no. 1"), ("a.py", 4, "forbidden phrase no. 1")]
	assert privacy.word_hash("%s_%s" % (a.upper(), b)) == privacy.word_hash("%s %s" % (a, b))


def test_a_name_with_hyphens_is_a_phrase_of_its_parts(tmp_path):
	"""The name of a repository, a-b-c, is found in a sentence, in a URL and in quotes; the parts alone and a longer name
	with other parts between them are no hit."""
	a, b, c = word(), word(), word()
	(tmp_path / "a.md").write_text("in %s-%s-%s it\nhttps://github.com/x/%s-%s-%s/issues\n%s-%s\n%s-%s-x-%s\n" % (
		a, b, c.upper(), a, b, c, a, b, a, b, c))
	findings = privacy.check(str(tmp_path), {privacy.word_hash("%s %s %s" % (a, b, c)): (1, "all")}, [])
	assert findings == [("a.md", 1, "forbidden phrase no. 1"), ("a.md", 2, "forbidden phrase no. 1")]
	assert a not in repr(findings)
