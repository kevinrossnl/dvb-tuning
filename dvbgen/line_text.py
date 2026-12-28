"""A satellite transponder and its values as text, the same in every report, message and state file. It reads the model only, so a
module that reads or checks data can name a line without the report (dvbgen/report.py)."""
from .model import FEC, MODULATIONS, OPTIONAL, POL_LETTERS, SYSTEMS

NAMES = {
	"fec_inner": {v: k for k, v in FEC.items()},
	"system": {v: k for k, v in SYSTEMS.items()},
	"modulation": {v: k for k, v in MODULATIONS.items()},
}
FIELD_NAMES = {"fec_inner": "FEC", "symbol_rate": "symbol rate", "is_id": "MIS", "pls_mode": "PLS mode", "pls_code": "PLS code",
	"t2mi_plp_id": "T2MI PLP", "t2mi_pid": "T2MI PID"}


def value_text(name, value):
	if value is None:
		return "-"
	if name in NAMES:
		return NAMES[name].get(value, str(value))
	if name == "symbol_rate":
		return f"{value // 1000}"
	if name == "frequency":
		return f"{value // 1000}"
	return str(value)


def short_line(t):
	"""12399 H 30000 DVB-S2 8PSK 3/4"""
	return (f"{value_text('frequency', t.frequency)} {POL_LETTERS[t.polarization]} {value_text('symbol_rate', t.symbol_rate)} "
		f"{value_text('system', t.system)} {value_text('modulation', t.modulation)} {value_text('fec_inner', t.fec_inner)}")


def full_line(t):
	"""A transponder with every value: 12399 H 30000 DVB-S2 8PSK 3/4, then its stream and scrambling values."""
	return short_line(t) + "".join(f" {FIELD_NAMES[k]} {getattr(t, k)}" for k in OPTIONAL if getattr(t, k) is not None)
