# Tests

The tests of the plugin run on a PC, with stand-ins for enigma2 and GitHub:

```
python3 -m pytest -q tests/clients/enigma2 tests/clients/common tests/receiver_pr
```

What only a real receiver can show is in the [box checklist](../users/box-checklist.md). General information about the
tests: [tests/README.md](../../tests/README.md).

The table has the most important files. Every test file says in its first lines what it covers.

## Updating the lists

| File | What it tests |
|---|---|
| `tests/clients/common/test_channel_lists_update.py` | Download, checks, install, deviation check, restore, command line |
| `tests/clients/common/test_lists_selection.py` | The choice of countries and positions |
| `tests/clients/common/test_own_lists.py` | A list of the user survives updates |
| `tests/clients/common/test_own_changes.py` | What changed for this box |
| `tests/clients/common/test_atsc_list.py` | `atsc.xml` |
| `tests/clients/enigma2/test_region_choice.py` | The region or provider of a tuner, per situation of [region-choice.md](region-choice.md) |
| `tests/clients/enigma2/test_standby_restart.py` | The GUI restart in standby |

## Scans and uploads

| File | What it tests |
|---|---|
| `tests/receiver_pr/test_receiver.py` | The upload to a fake GitHub, filtering, schedules, the quick scan, backup and restore of the full scan |
| `tests/receiver_pr/test_receiver_security.py` | Limited reads, redirects, value checks, removing the token |
| `tests/receiver_pr/test_receiver_services.py` | The channels in an upload |
| `tests/receiver_pr/test_receiver_networks.py` | Cable and terrestrial with their opt-in |
| `tests/clients/enigma2/test_full_scan_run.py` | Whole runs of the scans and the tune test |
| `tests/clients/enigma2/test_new_channels.py` | The search for new channels, and that every other channel stays |
| `tests/clients/enigma2/test_network_scan.py` | The quick scan of cable and terrestrial |
| `tests/clients/enigma2/test_provider_text.py` | What a provider broadcasts about a transponder |
| `tests/clients/enigma2/test_schedule_window.py` | The time window of the schedules |

## Screens, phone page and texts

| File | What it tests |
|---|---|
| `tests/clients/enigma2/test_settings_design.py`, `test_setup_ux.py`, `test_usability.py` | The screens and their questions |
| `tests/clients/enigma2/test_receiver_web.py` | The settings page, the QR code, the sign-in with GitHub |
| `tests/clients/enigma2/test_plugin_stable.py` | A mistake in the plugin does not crash enigma2, and never disturbs live TV |
| `tests/clients/enigma2/test_share_warning.py` | The warning before cable or terrestrial data is shared, and that nothing is sent without a Yes |
| `tests/clients/enigma2/test_screen_names.py` | No screen hides a method of enigma2's `Screen` |
| `tests/clients/enigma2/test_i18n.py`, `test_language_packs.py` | Translations and language packs |
| `tests/clients/enigma2/test_selftest_report.py` | The self-test, its JSON, the report and the issue form |

## The package

`tests/workflows/test_release.py` tests the package: its opkg feed, installing, upgrading and removing, the opkg index and
the release notes.
