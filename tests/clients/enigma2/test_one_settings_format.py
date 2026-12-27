"""No migrations of before 1.0, one settings format (INI) with config_version = 1, and contributing is only
on when it was switched on (never derived from a token or a name)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PLUGIN = os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate")
sys.path.insert(0, os.path.join(ROOT, "clients", "common"))
sys.path.insert(0, PLUGIN)
import channel_lists_update as up  # noqa: E402
import layout  # noqa: E402
import scanlogic  # noqa: E402


def test_the_settings_file_says_its_version():
	assert up.CONFIG_VERSION == 1
	text = up.format_config(up.normalize({}), {})
	assert "\nconfig_version = 1\n" in text
	s, _sections = up.parse_config(text)
	assert s["config_version"] == 1


def test_saving_again_changes_nothing(tmp_path):
	conf = tmp_path / "channellistsupdate.conf"
	conf.write_text("[upload]\nname = box\nregion = NL\n[scan]\nschedule = weekly\n")  # written by hand, without a version
	s, sections = up.load_config(str(conf))
	up.save_config(str(conf), s, sections)
	first = conf.read_bytes()
	assert b"config_version = 1" in first
	s, sections = up.load_config(str(conf))
	up.save_config(str(conf), s, sections)
	assert conf.read_bytes() == first


def test_a_newer_settings_file_is_refused():
	with pytest.raises(ValueError, match="newer version"):
		up.parse_config("[upload]\nconfig_version = 2\n")
	with pytest.raises(ValueError, match="config_version"):
		up.parse_config("[upload]\nconfig_version = x\n")


def test_json_settings_give_a_clear_error():
	with pytest.raises(ValueError, match="INI"):
		up.parse_config('{"upload": {"upstream": "o/r"}}')


def test_no_migrations_of_before_1_0():
	for name in ("drop_forgejo", "forgejo_settings", "REMOVED_KEYS", "migrate_region", "migrate_old_install", "SAT_OLD_PACKAGE"):
		assert not hasattr(up, name), name
	plugin = open(os.path.join(PLUGIN, "plugin.py"), encoding="utf-8").read()
	for name in ("drop_forgejo", "migrate_region", "migrate_old_install"):
		assert name not in plugin, name
	assert up.normalize({"owner": "o", "repo": "r"})["upstream"] == up.UPSTREAM  # the keys of before 1.0 mean nothing
	with pytest.raises(up.UploadError):
		up.restore_satellites("package", "/nonexistent/satellites.xml", "/nonexistent", "/nonexistent/state.json")


def test_contribute_is_never_implicit():
	assert layout.plugin_settings({})["contribute"] is False
	sections, _changed = layout.fill_in({})
	assert sections["plugin"]["contribute"] == "no"


def test_the_scan_section_has_no_keys_of_before():
	section = scanlogic.scan_section(scanlogic.scan_settings({}))
	assert "satellites" not in section and "satellites_source" not in section
	assert layout.sat_settings({"scan": {"satellites": "yes", "schedule": "daily"}})["schedule"] == "off"
