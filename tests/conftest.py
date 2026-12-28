"""Shared pytest settings of the tests (tests/<part>/test_*.py; the shared data in tests/data/)."""
import atexit
import os
import shutil
import signal
import sys
import tempfile

import pytest

import split_tests

# A series of its own, with a conftest.py that needs dvb-testfarm (its README.md): not part of `pytest tests`. pytest loads the
# conftest.py of folders called test* before it reads this, so that folder has another name.
collect_ignore = ["dvb-testfarm"]

# Many tests run git. Its settings come from the test alone, not from whoever runs it: no GIT_* of the environment (a
# hook sets GIT_DIR, CI sets GIT_CONFIG_*), and an empty global configuration (a developer's commit.gpgsign, hooks or
# init.defaultBranch), in a file of this process, because the publish scripts write safe.directory to it.
for _name in [n for n in os.environ if n.startswith("GIT_")]:
	del os.environ[_name]
_git_home = tempfile.mkdtemp(prefix="dvb-tuning-tests-git-")
atexit.register(shutil.rmtree, _git_home, ignore_errors=True)
os.environ.update(GIT_CONFIG_GLOBAL=os.path.join(_git_home, "config"), GIT_CONFIG_NOSYSTEM="1")
open(os.environ["GIT_CONFIG_GLOBAL"], "w").close()

# Under nohup SIGHUP is ignored, every process a test starts inherits that, and a shell can not trap a signal that was
# ignored when it started: the tests that send a hangup would test nothing. A handler of Python stays in this process (that
# still survives a hangup); the processes it starts have the default action again.
if signal.getsignal(signal.SIGHUP) == signal.SIG_IGN:
	signal.signal(signal.SIGHUP, lambda number, frame: None)

# The tests are in folders per part of the project (generator/, formats/, official/, results/, receiver_pr/, workflows/,
# clients/<client>/); some import helpers of another test module (from test_compare import run): every test folder is
# on the import path, as the folder of a test file is.
_HERE = os.path.dirname(os.path.abspath(__file__))
for _root, _dirs, _files in os.walk(_HERE):
	_dirs[:] = sorted(d for d in _dirs if d not in ("data", "__pycache__"))
	if any(f.startswith("test_") and f.endswith(".py") for f in _files) and _root not in sys.path:
		sys.path.append(_root)
# The receiver tool (clients/common) and the build scripts of the plugin (clients/enigma2: build_ipk, po_tools), as the
# tests import them; at the end, so a folder a test puts first still wins.
for _client in ("common", "enigma2"):
	_path = os.path.join(os.path.dirname(_HERE), "clients", _client)
	if _path not in sys.path:
		sys.path.append(_path)

# pytest puts the id of the running test in the environment (PYTEST_CURRENT_TEST); a parameter with a whole file in
# its id makes every subprocess of that test fail with E2BIG on some systems. Give long parameters short ids.
MAX_NODEID = 200


def pytest_addoption(parser):
	split_tests.options(parser)


def pytest_configure(config):
	config.pluginmanager.register(split_tests.SplitTests(config), "split-tests")
	config.addinivalue_line("markers", "slow: a test that builds git repositories (minutes); every CI run and release "
		"runs it, locally `-m \"not slow\"` leaves it out")
	config.addinivalue_line("markers", "long: one test that takes far longer than any other; with pytest-xdist it starts "
		"first, so it does not start late and end the run alone")


def pytest_collection_modifyitems(config, items):
	long = [item.nodeid[:120] + "..." for item in items if len(item.nodeid) > MAX_NODEID]
	if long:
		raise pytest.UsageError("test ids longer than %d characters (use ids= in parametrize):\n%s" % (MAX_NODEID, "\n".join(long)))
	# In a pytest-xdist worker (every worker sorts the same way) the tests marked long go first; serial order unchanged.
	if hasattr(config, "workerinput"):
		items[:] = [i for i in items if i.get_closest_marker("long")] + [i for i in items if not i.get_closest_marker("long")]


@pytest.fixture(autouse=True)
def _lock_in_tmp(tmp_path, monkeypatch):
	"""The job lock of the receiver tool (channellistsupdate/lock under /etc/enigma2 on a box) in the test's folder."""
	monkeypatch.setenv("CHANNELLISTSUPDATE_LOCK", str(tmp_path / "channellistsupdate-lock"))
