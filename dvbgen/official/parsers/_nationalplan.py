"""The channels of a country, the same list everywhere or a few per area, kept by hand in curated/terrestrial/
<cc>-channel-plan.json (terrestrial_ax_artv.py, terrestrial_be_rtbf.py, terrestrial_gi_freeview.py, terrestrial_lu_ilr.py, terrestrial_mc_montagel.py, terrestrial_mt_mca.py, terrestrial_tw_moda.py, terrestrial_xk_ratel.py; per area
terrestrial_bg_vivacom.py, terrestrial_by_beltelecom.py, terrestrial_co_ane.py, terrestrial_cy_dvbt2.py, terrestrial_ge_comcom.py,
terrestrial_gr_fek.py, terrestrial_id_komdigi.py, terrestrial_ir_ostaniha.py, terrestrial_ls_lca.py, terrestrial_na_cran.py, terrestrial_rs_ratel.py, terrestrial_vn_mst.py, terrestrial_za_icasa.py):

	{"about": "...", "format": 1, "country": "BE", "name": "<the network>", "system": "DVB-T" | "DVB-T2" | null,
	 "checked": "YYYY-MM-DD", "sources": {...}, "channels": [42]}

or, per area, instead of "name" and "channels":

	"areas": [{"name": "Sofia", "channels": [40, 27]}, ...]

where an area that is a transmitter site or a municipality can have the administrative area it is in, for the area lists of
dvbgen/regions.py ("area": "Minsk Region", or the department of a municipality of Colombia);
"places": the municipalities an area covers, only for the readable page;
"systems": {"DVB-T": [22], "DVB-T2": [28]} of an area: the system of these channels, where the source says it for some places only; the
others have "system" of the file;
"planned": [28] of an area has the channels that are still to come (not assigned or not built yet), with the reason in
"planned_note" of the file: they go to the feed with the status "planned" (dvbgen/status.py) and are in no list; an area can have
only such channels ("channels": []);
and, when not every channel in use is known, "scan_list": [21, 48]: also the scan list of the country, "<Country>: all
channels, scan list", with every channel from the first to the last and no system. The country then has no list "all channels
in use" (dvbgen/regions.py).

One network (per area) with one line per channel; the frequency and the bandwidth are those of the channel plan of the country
(dvbgen/official/channelplan.py). "system": null when the source does not say it. A country without areas has only its country list
(curated/terrestrial/regions.json: fold, no main stations).

Nothing is fetched: a maintainer compares the file with the source, sets "checked" and writes the feed again
(docs/sources/cables-terrestrial-by-hand.md).
"""
import json

from ..common import SYSTEM_DVB_T, SYSTEM_DVB_T2, TERRESTRIAL, left_out, terrestrial_values
from ..network_feed import make_line

FORMAT = 1
SYSTEMS = {"DVB-T": SYSTEM_DVB_T, "DVB-T2": SYSTEM_DVB_T2, None: None}


def parse(data, stats, country):
	"""data: the text or bytes of the file. -> [Line]; the planned channels go to stats.rest (common.left_out). ValueError when it is not that file or a channel is none."""
	try:
		doc = json.loads(data)
	except ValueError:
		raise ValueError("the channel plan is not JSON") from None
	if not isinstance(doc, dict) or doc.get("format") != FORMAT or doc.get("country") != country \
			or bool(doc.get("channels")) == bool(doc.get("areas")):
		raise ValueError(f"not the channel plan of {country} (format {FORMAT})")
	if doc.get("system") not in SYSTEMS:
		raise ValueError(f"{doc['system']!r} is no system of terrestrial television")
	areas = doc.get("areas") or [doc]
	if len({area["name"] for area in areas}) != len(areas):
		raise ValueError("an area is there twice")
	out = []
	for area in areas:
		planned = area.get("planned", [])
		channels = area["channels"] + planned
		if not channels or len(set(channels)) != len(channels):
			raise ValueError(f"{area['name']}: no channel, or one that is there twice")
		if planned and not doc.get("planned_note"):
			raise ValueError(f"{area['name']}: planned channels need planned_note, the reason")
		if "area" in area and not (isinstance(area["area"], str) and area["area"].strip()):
			raise ValueError(f"{area['name']}: the area must be a name")
		own = _systems(area, channels)
		for n, channel in enumerate(channels):
			values = terrestrial_values(channel=channel, system=own.get(channel, SYSTEMS[doc.get("system")]), country=country)
			if values is None:
				raise ValueError(f"{channel!r} is no channel of {country}")
			line = make_line(TERRESTRIAL, country, area["name"], values, area=area.get("area"))
			if n < len(area["channels"]):
				out.append(line)
			else:
				left_out(stats, "planned channels", "planned", line, doc["planned_note"])
	stats["channels"] += len(out)
	return out + _scan_list(doc.get("scan_list"), country)


def _systems(area, channels):
	"""{channel: system} of "systems" of an area."""
	found = [(c, SYSTEMS[name] if name in SYSTEMS else None) for name, cs in area.get("systems", {}).items() for c in cs]
	if len(dict(found)) != len(found) or any(c not in channels or system is None for c, system in found):
		raise ValueError(f"{area['name']}: systems needs DVB-T or DVB-T2 with channels of the area, each once")
	return dict(found)


def _scan_list(channels, country):
	"""The lines of the scan list of the country; channels: [first, last] or None."""
	from ...networks import scan_list_name
	if channels is None:
		return []
	if not isinstance(channels, list) or len(channels) != 2 or not all(type(c) is int for c in channels) or channels[0] > channels[1]:
		raise ValueError("scan_list needs the first and the last channel")
	values = [terrestrial_values(channel=c, country=country) for c in range(channels[0], channels[1] + 1)]
	if None in values:
		raise ValueError(f"the scan list has a channel that is none of {country}")
	return [make_line(TERRESTRIAL, country, scan_list_name(country), v) for v in values]
