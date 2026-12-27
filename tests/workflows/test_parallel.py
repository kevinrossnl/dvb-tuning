"""The tests in parallel: with pytest-xdist the one test that takes far longer than any other starts first, so
it does not start late and end the run alone; the serial order stays as collected."""
from pathlib import Path
from types import SimpleNamespace

import conftest

ROOT = Path(__file__).resolve().parents[1]


class Item:
	def __init__(self, name, long=False):
		self.name, self.nodeid, self.long = name, "tests/test_x.py::" + name, long

	def get_closest_marker(self, name):
		return object() if name == "long" and self.long else None


def _names(items):
	return [i.name for i in items]


def test_long_tests_start_first_in_a_worker_and_the_rest_keeps_its_order():
	items = [Item("a"), Item("b"), Item("perf", long=True), Item("c"), Item("other", long=True)]
	conftest.pytest_collection_modifyitems(SimpleNamespace(workerinput={"workerid": "gw0"}), items)
	assert _names(items) == ["perf", "other", "a", "b", "c"]


def test_the_serial_order_is_the_collected_order():
	items = [Item("a"), Item("perf", long=True), Item("b")]
	conftest.pytest_collection_modifyitems(SimpleNamespace(), items)  # no workerinput: not an xdist worker
	assert _names(items) == ["a", "perf", "b"]


def test_the_publish_performance_test_is_marked_long():
	"""The 2000-file test of publish_branch.sh is the longest single test by far (`--durations`); in the middle of the
	collection it started late in a parallel run and ended it alone."""
	text = next(ROOT.rglob("test_publish_branch.py")).read_text()
	head = text[:text.index("def test_latest_time_grows_linearly_with_the_number_of_files")]
	assert head.rstrip().endswith("@pytest.mark.long")
	assert '"long:' in (ROOT / "conftest.py").read_text()
