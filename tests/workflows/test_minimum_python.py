"""The oldest Python the plugin and the receiver tool support (3.9), and the packages of the image it needs."""
import ast
import importlib.util
import os
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate"))
sys.path.insert(0, str(ROOT / "clients" / "common"))
import channel_lists_update as up  # noqa: E402
import selftest  # noqa: E402


def load(name, path):
	spec = importlib.util.spec_from_file_location(name, path)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


build = load("build_ipk_minimum", os.path.join(ROOT, "clients", "enigma2", "build_ipk.py"))


def old_python(version):
	return types.SimpleNamespace(version_info=version, **{k: getattr(sys, k) for k in ("argv", "stdout", "stderr", "path")})


def test_the_minimum_is_3_9():
	assert up.MINIMUM_PYTHON == (3, 9)


def test_the_tool_refuses_an_older_python_with_a_clear_message(monkeypatch):
	monkeypatch.setattr(up, "sys", old_python((3, 8, 10, "final", 0)))
	said = []
	assert up.main(["--test"], out=said.append) == 2
	assert said == ["channel_lists_update.py needs Python 3.9 or newer; this is Python 3.8.10"]


def test_the_self_test_fails_on_an_older_python(monkeypatch):
	monkeypatch.setattr(selftest, "sys", old_python((3, 8, 10, "final", 0)))
	python = [r for r in selftest.box_info("/nonexistent", "/nonexistent") if r[1] == "python"]
	assert python == [(selftest.FAIL, "python", "3.8.10 (3.9 or newer is needed)")]
	monkeypatch.setattr(selftest, "sys", old_python((3, 9, 0, "final", 0)))
	assert [r for r in selftest.box_info("/nonexistent", "/nonexistent") if r[1] == "python"] == [(selftest.OK, "python", "3.9.0")]


# In which package OE puts what the plugin and the tool import (python3-manifest.json of openembedded-core).
PACKAGES = {
	"python3-core": "__future__ argparse base64 collections configparser errno functools gettext importlib io ipaddress itertools "
		"locale math os platform posixpath re shutil socket stat struct subprocess sys tempfile textwrap time traceback typing unicodedata",
	"python3-crypt": "hashlib", "python3-datetime": "datetime", "python3-fcntl": "fcntl", "python3-html": "html", "python3-json": "json",
	"python3-netclient": "hmac secrets urllib", "python3-threading": "threading", "python3-xml": "xml",
	"python3-compression": "zlib",
	"python3-twisted-core": "twisted", "enigma2": "enigma Components Plugins Screens Tools",
}
THROUGH = {"python3-compression": "python3-netclient"}  # a dependency of that package itself


def imported_modules():
	"""The first part of the name of every module that a file of the package imports, without its own files."""
	plugin = ROOT / "clients" / "enigma2" / "plugin" / "ChannelListsUpdate"
	files = [*plugin.glob("*.py"), ROOT / "clients" / "common" / "channel_lists_update.py"]
	names = set()
	for path in files:
		for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
			if isinstance(node, ast.Import):
				names.update(a.name.split(".")[0] for a in node.names)
			elif isinstance(node, ast.ImportFrom) and not node.level:
				names.add(node.module.split(".")[0])
	return names - {path.stem for path in files}


def test_the_package_depends_on_the_python_parts_it_imports():
	"""OE splits the standard library into packages (python3-manifest.json of openembedded-core): a bare image may lack
	some. Every one the plugin and the tool import is a dependency, plus the CA certificates for https."""
	control = dict(line.split(": ", 1) for line in build.CONTROL.strip().splitlines())
	depends = [d.strip() for d in control["Depends"].split(",")]
	assert "ca-certificates" in depends
	where = {name: package for package, names in PACKAGES.items() for name in names.split()}
	for name in sorted(imported_modules()):
		assert name in where, "%s: look up its package (PACKAGES) and add that to the Depends of build_ipk.py" % name
		assert THROUGH.get(where[name], where[name]) in depends, name
