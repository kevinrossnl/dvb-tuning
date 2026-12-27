"""A test sees no git setting of who runs it: a developer who signs every commit, a hook that sets GIT_DIR and a
CI job that sets GIT_CONFIG_* get the same result (tests/conftest.py)."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_the_settings_of_the_caller_do_not_reach_the_tests(tmp_path):
	(tmp_path / "settings" / "git").mkdir(parents=True)
	(tmp_path / "settings" / "git" / "config").write_text("[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = false\n[init]\n\tdefaultBranch = other\n")
	inner = ROOT / "tests" / "workflows" / "test_git_isolation.py"
	env = dict(os.environ, XDG_CONFIG_HOME=str(tmp_path / "settings"), GIT_DIR="/nowhere", GIT_CONFIG_COUNT="3", GIT_CONFIG_KEY_0="commit.gpgsign",
		GIT_CONFIG_VALUE_0="true", GIT_CONFIG_KEY_1="gpg.program", GIT_CONFIG_VALUE_1="false", GIT_CONFIG_KEY_2="user.name",
		GIT_CONFIG_VALUE_2="caller", PYTEST_ADDOPTS="")
	for name in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM"):
		env.pop(name, None)
	r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--basetemp={tmp_path / 'inner'}",
		f"{inner}::test_a_commit_in_a_new_repository"], env=env, cwd=ROOT, capture_output=True, text=True)
	assert r.returncode == 0, r.stdout + r.stderr


def test_a_commit_in_a_new_repository(tmp_path):
	def git(*args):
		return subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True, text=True).stdout
	assert sorted(n for n in os.environ if n.startswith("GIT_")) == ["GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM"]
	git("init", "-q")
	git("-c", "user.name=test", "-c", "user.email=test@localhost", "commit", "-q", "--allow-empty", "-m", "x")
	settings = git("config", "--list", "--show-scope")
	# safe.directory: written by scripts/common/publish_branch.sh in another test of the same process
	assert not [line for line in settings.splitlines() if not line.startswith(("local", "global\tsafe.directory="))], settings
