"""state.json keeps the GitHub user of the token for "Signed in as ...", with a fingerprint of the token (the first 16
hex digits of its SHA-256) to know that the user still belongs to the current token. The field is not
named "token": that would look like a secret in a backup."""
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

TOKEN = "github_pat_" + "A1b2" * 20


@pytest.fixture
def plugin(monkeypatch, tmp_path):
	from test_compat import full_enigma, load_plugin
	p = load_plugin(monkeypatch, full_enigma())
	monkeypatch.setattr(p, "STATE_FILE", str(tmp_path / "state.json"))
	return p


def state(p):
	return json.loads(Path(p.STATE_FILE).read_text())


def test_the_fingerprint_is_not_named_token_and_is_no_secret(plugin):
	plugin.remember_login(TOKEN, "someone")
	entry = state(plugin)["github_login"]
	assert entry == {"login": "someone", "token_fingerprint": hashlib.sha256(TOKEN.encode()).hexdigest()[:16]}
	assert TOKEN not in Path(plugin.STATE_FILE).read_text()
	assert plugin.cached_login(TOKEN) == "someone"
	assert plugin.cached_login(TOKEN + "x") == "" and plugin.cached_login("") == ""
