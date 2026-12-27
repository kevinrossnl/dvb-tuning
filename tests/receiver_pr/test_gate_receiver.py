"""The position gate in the receiver pull request check (scripts/checks/receiver_pr.py)."""
import json
import subprocess
import sys
from pathlib import Path

from dvbgen import gate, positions

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "tests" / "data" / "positions"
sys.path.insert(0, str(ROOT / "scripts" / "checks"))
import receiver_pr as check_receiver_pr  # noqa: E402


def ref(objects=(), filings=(), approved=()):
	return gate.Reference(objects=list(objects), filings=list(filings), approved=list(approved))


# --- receiver check ---

SCAN_45 = "eDVB services /5/\nt:01c20000:03ea:0001,s:11000000:27500000:0:3:450:2:0:1:2:0:2\n"


def test_receiver_positions_without_object_need_review():
	r = ref(objects=[19.2])
	reasons = check_receiver_pr.position_reasons(SCAN_45.encode(), r)
	assert len(reasons) == 1 and "45.0E" in reasons[0] and "positions-allowlist.json" in reasons[0]
	assert check_receiver_pr.position_reasons(SCAN_45.encode(), ref(objects=[45.1])) == []
	assert check_receiver_pr.position_reasons(SCAN_45.encode(), None) == []


def git(cwd, *args):
	return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def test_receiver_check_uses_the_reference_and_the_allowlist(tmp_path, monkeypatch):
	git(tmp_path, "init", "-q", "-b", "main")
	(tmp_path / "README.md").write_text("x\n")
	git(tmp_path, "add", ".")
	git(tmp_path, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "base")
	monkeypatch.chdir(tmp_path)
	z = tmp_path / "positions-reference.json"
	z.write_text(json.dumps(positions.derive_reference(None, str(DATA / "celestrak-geo.json"), {})))
	r = check_receiver_pr.position_reference("main", str(z))
	assert r is not None and not r.backed(45.0)[0]
	assert check_receiver_pr.position_reference("main", str(tmp_path / "none.json")) is None  # no data: not blocking
	assert check_receiver_pr.position_reference("main", None) is None
	(tmp_path / "curated" / "satellites").mkdir(parents=True)
	(tmp_path / "curated" / "satellites" / "positions-allowlist.json").write_text(json.dumps({"positions": [{"position": 45.0}]}))
	git(tmp_path, "add", ".")
	git(tmp_path, "-c", "user.name=k", "-c", "user.email=k@k", "commit", "-q", "-m", "allow")
	assert check_receiver_pr.position_reference("main", str(z)).backed(45.0)[0]


def test_receiver_workflow_passes_the_position_data():
	text = (ROOT / ".github" / "workflows" / "receiver-uploads.yml").read_text()
	assert "--positions /tmp/positions-reference.json" in text and "positions-reference.json?ref=cache" in text
