"""The tests divided over several jobs (tests/conftest.py, .github/workflows/tests.yml and results.yml).

	pytest tests --part 2/3 --part-report FILE

--part K/N runs only part K of N. The part of a test follows from its id alone, so every test is in exactly one part,
whatever the other jobs do. --part-report writes, after a run without a failure, which tests this job found and which it
ran; scripts/checks/parts_complete.py checks with it that the parts together ran every test once.
"""
import json
import zlib

import pytest

REPORT_FORMAT = 1


def options(parser):
	parser.addoption("--part", metavar="K/N", default="", help="run only part K of N of the tests")
	parser.addoption("--part-report", metavar="FILE", default="", help="after a run without a failure: the tests found and run, as JSON")


def parse(text):
	"""'2/3' -> (2, 3); a UsageError for anything else, never a run of all or none of the tests."""
	k, _, n = text.partition("/")
	if not (k.isdecimal() and n.isdecimal() and 1 <= int(k) <= int(n)):
		raise pytest.UsageError(f"--part {text}: give K/N with 1 <= K <= N, for example 2/3")
	return int(k), int(n)


def part_of(nodeid, parts):
	"""The part (1 to parts) of a test: a checksum of its id, the same on every machine and Python version."""
	return zlib.crc32(nodeid.encode("utf-8", "surrogateescape")) % parts + 1


class SplitTests:
	"""The plugin of one pytest process (also of every pytest-xdist worker)."""

	def __init__(self, config):
		self.part, self.parts = parse(config.getoption("--part") or "1/1")
		self.report = config.getoption("--part-report")
		self.config = config
		self.found, self.ran, self.skipped = [], [], 0

	@pytest.hookimpl(trylast=True)  # after -m, so "found" is what this run would test without --part
	def pytest_collection_modifyitems(self, config, items):
		self.found = [i.nodeid for i in items]
		other = [i for i in items if part_of(i.nodeid, self.parts) != self.part]
		if other:
			items[:] = [i for i in items if part_of(i.nodeid, self.parts) == self.part]
			config.hook.pytest_deselected(items=other)

	def pytest_runtest_logreport(self, report):
		if report.when == "teardown":  # every test that started ends with it, a skipped one too
			self.ran.append(report.nodeid)
		elif report.skipped:
			self.skipped += 1

	@pytest.hookimpl(optionalhook=True)
	def pytest_testnodedown(self, node, error):
		"""pytest-xdist: the tests are collected in the workers, all of them the same ones."""
		self.found = self.found or getattr(node, "workeroutput", {}).get("found_tests", [])

	def pytest_sessionfinish(self, session, exitstatus):
		if hasattr(self.config, "workeroutput"):
			self.config.workeroutput["found_tests"] = self.found
		elif self.report and int(exitstatus) == 0:
			with open(self.report, "w", encoding="utf-8") as f:
				json.dump({"format": REPORT_FORMAT, "part": self.part, "parts": self.parts, "found": sorted(self.found),
					"ran": sorted(self.ran), "skipped": self.skipped}, f)
