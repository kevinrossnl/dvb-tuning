"""Combine observations from several sources into one list of satellites, and record where they disagree."""
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import date

from . import gate
from . import signal
from . import names as names_file
from .deliveries import UnknownDelivery
from .model import (ATSC, CABLE, FIELDS, POL_LETTERS, SATELLITE, TERRESTRIAL, AtscTransponder, CableTransponder, Satellite, TerrestrialTransponder,
	Transponder, band)


@dataclass
class Config:
	weights: dict = field(default_factory=dict)  # source name -> weight, default 1.0
	tolerance_khz: dict = field(default_factory=lambda: {"C": 1000, "Ku": 2000, "Ka": 2000})
	symbol_rate_tolerance: float = 0.005  # 0.5 %
	frequency_same_khz: int = 1000  # sources round to whole MHz differently; smaller differences are not reported
	min_sources: int = 2  # a transponder needs this many sources ...
	single_source_weight: float = 3.0  # ... or one source with at least this weight
	half_life_days: int = 365  # weight of a line halves for every year since its source updated it
	align_distance: int = 3  # move a source's position to the nearest position of the reference source within 0.3 degrees
	# Positions to align to, in order of preference: a list of {band: set of positions} (for example from the previous
	# output). None: the heaviest source that is no group member and no feed (kinds "lamedb" and "observations").
	reference_positions: list = None
	kinds: dict = field(default_factory=dict)  # source name -> loader type ("satxml", "lamedb", "observations", ...)
	# Groups: source name -> group name. The members of a group vote together, as one source: per field the value that
	# most members report gets the weight of the group (the highest member weight); a tie gives no group vote. Used for
	# receiver scans, so that many accounts cannot outvote the other sources.
	groups: dict = field(default_factory=dict)
	min_group_accounts: int = 2  # a transponder only reported by group members needs this many accounts
	# Trust model of the receiver group (docs/how-it-works/receiver-scans.md, "Receiver scans"): the receivers of one account first
	# agree among themselves (one value per account: the value most of its receivers report; a tie gives no value). A
	# value that a trusted account (curated/trusted-receivers.json, accounts in lower case) reports gets the full group
	# weight; a value of other accounts gets the group weight times min(accounts, full_group_accounts) /
	# full_group_accounts (1, 2 or 3 accounts: 1/3, 2/3, all of it). A value that one account alone reports, and that
	# account is not trusted, changes nothing: it is no vote and no confirmation, only a proposal in the report.
	trusted: set = field(default_factory=set)
	# Receiver folder (lower case) -> account key "id:<GitHub account id>" (inputs/receivers/<folder>/account.json,
	# checked against the author of every receiver pull request). Folders of one id are one account (a renamed
	# account); a folder without an entry is its own account, by its name, and is never trusted when Config.trusted
	# holds ids (curated/trusted-receivers.json). Without entries (the tests) the folder name is the account.
	accounts: dict = field(default_factory=dict)
	full_group_accounts: int = 3
	# Ageing of receiver scans: a group member whose scan date (scanned: source -> ISO date of the "scanned"
	# value of its description) is more than receiver_max_age_days before today is left out. A source without an
	# entry in scanned is not aged (the command line gives every receiver scan an entry; "" = no readable date: left out).
	scanned: dict = field(default_factory=dict)
	receiver_max_age_days: int = 90
	# Signal values of receiver scans (dvbgen/signal.py; only scans with description format 2 have them): a lock with
	# less than signal_edge_db margin above the SNR its carrier needs weighs signal_edge_factor of its weight, a lock
	# below that SNR is no vote (only a proposal). A line that a scan did not lock only counts as not seen by it when
	# the scan locked another transponder of the same position, polarisation and LNB band with absence_margin_db margin.
	# The reception file publishes a cell only with receivers of reception_min_accounts accounts. Without signal
	# values nothing changes.
	signal_edge_db: float = 1.0
	signal_edge_factor: float = 0.5
	absence_margin_db: float = 3.0
	reception_min_accounts: int = 3
	# Joint sources: source name -> joint name. The members of a joint source are one vote, not several: per field the
	# value most members report (a tie: the value of the heaviest member) gets the weight of the joint source (the
	# highest configured weight of its members, whichever members report the line); a member with another value is
	# named in the report without weight. For inclusion the joint source counts as one source. Used for lists that
	# copy from each other and for the text from the signal (scripts/results/compare.sh).
	joint: dict = field(default_factory=dict)
	# Confirming sources: names of sources that only confirm what another source says.
	# Their weight counts for the inclusion of a transponder and for a value only next to another source that gives the
	# same: a transponder that only they list stays out, whatever their weight, and a value that only they give is
	# named in the report without weight. They start no group of lines that others join, name no satellite and
	# order no lines. Used for the operators' lists from the signal (inputs/feeds/sat-si.json, scripts/results/compare.sh).
	confirm_only: set = field(default_factory=set)
	# Sources that are enough alone: a transponder that one of them lists goes in, whatever its weight and the age of the
	# line. Their weight in the vote on a value stays what it is, so two others can still outvote them on a value.
	enough_alone: set = field(default_factory=set)
	# A lock of a tuner that finds the modulation and system itself (Observation.searched, dvbgen/tuners.py) weighs
	# this share in the vote on those fields: with the receiver weight 3 it is 0.75, less than any other source. Within
	# one account such a lock has no say about them next to a lock of a strict tuner.
	searched_factor: float = 0.25
	# Tie-break: source names, in order of preference, whose value wins an exact tie for the most weight in the vote of a
	# field (without it: the value as text decides). Only when the source itself votes (weight above 0) with a value
	# (not an empty field) and the tie has no receiver group and no maintainers' correction in it (those are never
	# overruled this way); the weights and inclusion do not change. The field goes into Cluster.tie_breaks. The command line sets lyngsat (dvbgen/__main__.py).
	tie_break: tuple = ()
	# Maintainers' corrections (dvbgen/corrections.py): the checked entries of curated/<type>/corrections.json. An "add" is
	# an observation of the source corrections.SOURCE (kind "corrections") with corrections.WEIGHT; a "remove" leaves out
	# the included lines it matches (apply_removals). Every entry gets its "effect" in Result.corrections.
	corrections: list = None  # None: no corrections file in this run; []: a file without corrections
	today: date = None
	# Position gate (dvbgen/gate.py): position_reference is a gate.Reference (active objects, ITU filings, approved
	# positions) or None; previous_positions the positions of the previous output (None: no previous output). With a
	# reference, a position that is not in the first anchor_after reference_positions (the previous output) is aligned
	# to the nearest active object, else ITU filing, before the other reference positions; and when the
	# reference is active, an included transponder on a position that is not in the previous output and has no
	# active object or ITU filing is left out and listed in Result.review.
	position_reference: object = None
	previous_positions: set = None
	anchor_after: int = 0

	def joint_weight(self, name, observations):
		"""The weight of joint source name for these member observations: the highest configured member weight, with
		the age of the line (half_life_days) of the member that reports it."""
		full = max(self.weights.get(s, 1.0) for s, j in self.joint.items() if j == name)
		return max(full * self.age(o) for o in observations)

	def weight(self, observation, field_name=None):
		"""The weight of an observation; with field_name: in the vote on that field (see searched_factor)."""
		w = self.weights.get(observation.source, 1.0) * self.age(observation)
		if field_name in getattr(observation, "searched", ()):
			w *= self.searched_factor
		if getattr(observation, "signal", None) is not None:
			w *= signal.factor(observation, self)
		return w

	def age(self, observation):
		"""1, halved for every half_life_days since the source updated the line (observation.updated)."""
		if observation.updated and self.half_life_days:
			try:
				days = ((self.today or date.today()) - date.fromisoformat(observation.updated[:10])).days
				return 0.5 ** (max(days, 0) / self.half_life_days)
			except ValueError:
				pass
		return 1.0


def account(source, config=None):
	"""The account of a receiver source "folder/receiver": its key in config.accounts (the GitHub account id),
	else the folder name (letter case ignored: GitHub logins are case-insensitive)."""
	folder = source.split("/", 1)[0].lower()
	return config.accounts.get(folder, folder) if config is not None else folder


def untrusted(source, config):
	"""Whether source is a receiver scan (group member) of an account that is not trusted (Config.trusted)."""
	return bool(config.groups.get(source)) and account(source, config) not in config.trusted


def measured(observations):
	"""The observations that say something about values: all but those that only show that the transponder is there
	(Observation.presence)."""
	return [o for o in observations if not getattr(o, "presence", False)]


def silent(observations, config):
	"""The sources among observations that have no say: the receivers of an account that is not trusted
	when it is the only such account among them. What they report is only a proposal, so they must not change anything:
	not the grouping into transponders, not a value, not the order or the name. -> set of source names."""
	others = {o.source for o in observations if untrusted(o.source, config)}
	return others if len({account(s, config) for s in others}) == 1 else set()


def scan_counts(scanned, today=None, max_age_days=Config.receiver_max_age_days):
	"""Whether a receiver scan of this date (ISO text) still counts: not older than max_age_days, and with a readable
	date. A date more than a day ahead is as unreadable as no date: it would never get old."""
	try:
		age = ((today or date.today()) - date.fromisoformat(str(scanned)[:10])).days
	except ValueError:
		return False
	return -1 <= age <= max_age_days


def expired(observations, config):
	"""The group members whose scan does not count any more (scan_counts) -> sorted list of source names."""
	return sorted(s for s in {o.source for o in observations} if config.groups.get(s) and s in config.scanned
		and not scan_counts(config.scanned[s], config.today, config.receiver_max_age_days))


def _account_values(field_name, obs, config, get):
	"""One value per account among the observations of one group: the value most of its receivers report (a tie: no
	value). -> [(account, value, [observations])]."""
	by_account = defaultdict(list)
	for o in obs:
		by_account[account(o.source, config)].append(o)
	out = []
	# Trusted accounts first: the first value of the group tally represents every account that agrees with it within the
	# tolerance (_vote), so an account that is not trusted must not win that by its name.
	for acc, aobs in sorted(by_account.items(), key=lambda kv: (kv[0] not in config.trusted, kv[0])):
		tally = []  # [value, [observations]]
		# a lock that proves the value goes before one of a tuner that finds it itself (Config.searched_factor)
		for o in [o for o in aobs if field_name not in getattr(o, "searched", ())] or aobs:
			value = get(o)
			for t in tally:
				if _same(field_name, t[0], value, config):
					t[1].append(o)
					break
			else:
				tally.append([value, [o]])
		tally.sort(key=lambda t: (-len(t[1]), str(t[0])))
		if len(tally) == 1 or len(tally[0][1]) > len(tally[1][1]):
			value, agree = tally[0]
			agree += [o for o in aobs if not any(o is a for t in tally for a in t[1]) and _same(field_name, value, get(o), config)]
			out.append((acc, value, agree))
	return out


def accounts_weight(accounts, obs, config, field_name=None):
	"""The weight of a group value that these accounts agree on (see Config.trusted); 0 when it is one account that is
	not trusted (a proposal, no vote). field_name: in the vote on that field (Config.weight)."""
	accounts = set(accounts) & _voting_accounts(obs, config)
	if not accounts:
		return 0.0
	if accounts & config.trusted:
		# The weight of the trusted accounts' own lines: a line of another account must not raise it.
		return max(config.weight(o, field_name) for o in obs if account(o.source, config) in config.trusted)
	full = max(config.weight(o, field_name) for o in obs)
	if len(accounts) < 2:
		return 0.0
	return full * min(len(accounts), config.full_group_accounts) / config.full_group_accounts


def _voting_accounts(obs, config):
	"""The accounts among obs with at least one observation that keeps weight for its signal values (dvbgen/signal.py:
	a lock below the SNR its carrier needs is no vote). Without signal values: every account."""
	return {account(o.source, config) for o in obs if signal.factor(o, config) > 0}


def group_strength(obs, config):
	"""(weight, counted accounts) with which the observations of one group confirm a transponder: the trusted accounts,
	and the other accounts when there are at least two of them (accounts whose locks are all below the SNR the carrier
	needs do not count, dvbgen/signal.py)."""
	accounts = _voting_accounts(obs, config)
	trusted = accounts & config.trusted
	others = accounts - trusted
	counted = trusted | (others if len(others) >= 2 else set())
	if not counted:
		return 0.0, set()
	return accounts_weight(counted, [o for o in obs if account(o.source, config) in counted], config), counted


@dataclass
class Vote:
	value: object
	weight: float
	sources: list
	tie_break: str = ""  # the source of Config.tie_break that made this value win an exact tie (see _tie_break)
	# What the weight is made of, for the report: (voter, weight, [sources]). Sources with the same voter are one vote (the
	# receivers, a joint source): their weight is with one of them, the others have 0.
	parts: list = field(default_factory=list)


@dataclass
class Cluster:
	"""All observations of one transponder."""
	position: int
	observations: list
	transponder: Transponder = None
	included: bool = False
	reason: str = ""
	conflicts: dict = field(default_factory=dict)  # field -> [Vote, ...] when sources disagree
	provenance: dict = field(default_factory=dict)  # field -> sources that gave the chosen value
	# What one receiver account that is not trusted reports differently (it changes nothing, see Config.trusted):
	# field -> [Vote(value, 0, sources)]; "included" -> [Vote(True, 0, sources)] when it alone would add the transponder.
	proposals: dict = field(default_factory=dict)
	tie_breaks: dict = field(default_factory=dict)  # field -> the source that decided an exact tie (Config.tie_break)
	merged: int = 0  # other groups of lines whose vote gave this same transponder, merged into this one (merge_identical)

	@property
	def sources(self):
		return sorted({o.source for o in self.observations})


@dataclass
class Result:
	satellites: list
	clusters: list
	positions: dict  # position -> {source: satellite name}
	sources: list
	moved: dict = field(default_factory=dict)  # (source, position) -> aligned position
	review: dict = field(default_factory=dict)  # position -> {real, band, transponders, sources, why}: new, not backed
	gate: str = ""  # state of the position gate for the report ("" = not configured)
	polarization: list = field(default_factory=list)  # PolarizationConflict, see polarization_conflicts()
	expired: list = field(default_factory=list)  # receiver scans left out: older than Config.receiver_max_age_days
	# see unseen_by_receivers(): lines of the open lists that the vote replaced and no receiver reports (report only);
	# None when the run has no receiver scans
	unseen: list = None
	# Positions in the output that curated/satellites/names.json does not list: {position: name used} (None: no file)
	unnamed: dict = None
	confirm_only: set = field(default_factory=set)  # Config.confirm_only: no "missing" positions in the report
	corrections: list = None  # Config.corrections, each with its "effect" in this run (None: no corrections file)
	signal: object = None  # dvbgen.signal.Summary when receiver scans with signal values count in this run, else None
	config: object = None  # the Config of the run: the weights the report names


DEFAULT_T2MI_PID = 4096


# Fields where None is a value, not an empty field: model.normalize_pls writes gold code 0 (also root code 1), the
# default enigma2 reads when a line has no PLS, as None, so a source without PLS on a line says "gold 0". Only for an
# empty field of another kind (a T2MI PID the source does not give) does a value go first (_joint_value, _tie_break).
NONE_IS_A_VALUE = frozenset({"pls_mode", "pls_code"})


def _empty(field_name, value):
	"""True for a field the source leaves empty: no value to win a tie with (see NONE_IS_A_VALUE)."""
	return value is None and field_name not in NONE_IS_A_VALUE


def _same(field_name, a, b, config):
	if field_name == "t2mi_pid":
		# No t2mi_pid means the enigma2 default.
		a, b = (DEFAULT_T2MI_PID if a is None else a), (DEFAULT_T2MI_PID if b is None else b)
	if a == b:
		return True
	if field_name == "frequency" and a and b:
		return abs(a - b) <= config.frequency_same_khz
	if field_name == "symbol_rate" and a and b:
		return abs(a - b) <= max(a, b) * config.symbol_rate_tolerance
	return False


def _add(votes, field_name, value, weight, sources, config, voter=None):
	"""voter: the group, joint source that votes (Vote.parts); None: the source itself."""
	part = (voter or sources[0], weight, list(sources))
	for vote in votes:
		if _same(field_name, vote.value, value, config):
			vote.weight += weight
			vote.sources += sources
			vote.parts.append(part)
			return
	votes.append(Vote(value, weight, list(sources), parts=[part]))


def _joint_value(field_name, obs, config, get):
	"""The value of one joint source (see Config.joint): the value most members report; a tie: the value of the
	heaviest member (configured weight, then name). -> (value, [agreeing observations], [other observations])."""
	tally = []  # [value, [observations]]
	for o in sorted(obs, key=lambda o: (-config.weights.get(o.source, 1.0), o.source)):
		value = get(o)
		for t in tally:
			if _same(field_name, t[0], value, config):
				t[1].append(o)
				break
		else:
			tally.append([value, [o]])
	best = max(tally, key=lambda t: len(t[1]))  # max keeps the first of equal counts: the heaviest member's value
	return best[0], best[1], [o for t in tally if t is not best for o in t[1]]


def outside(observations, config):
	"""The observations of sources that say something themselves and are no receivers: no group member, no confirming
	source, with a weight."""
	return [o for o in observations if not config.groups.get(o.source) and o.source not in config.confirm_only and config.weight(o) > 0]


def _vote(field_name, observations, config, get=None, proposals=None):
	"""Weighted vote over the value of field_name (or get(observation), e.g. for a service field) -> [Vote], heaviest first.
	The members of a group vote as one source (see Config.groups and Config.trusted). A value that only one account
	that is not trusted reports is no vote: it is appended to proposals (a list, when given) as Vote(value, 0, sources)."""
	get = get or (lambda o: getattr(o.transponder, field_name))
	# A text of accounts that are not trusted has no part in the vote, also not in the joint one with the operators' lists,
	# unless a source outside the receivers gives the same value (Observation.needs_outside).
	backing = outside(observations, config)
	unbacked = [o for o in observations if getattr(o, "needs_outside", False) and not any(_same(field_name, get(b), get(o), config) for b in backing)]
	if unbacked and len(unbacked) < len(observations):
		observations = [o for o in observations if not any(o is u for u in unbacked)]
	else:
		unbacked = []
	votes = []
	members = defaultdict(list)
	joint = defaultdict(list)
	for o in observations:
		if config.joint.get(o.source) and not config.groups.get(o.source):
			joint[config.joint[o.source]].append(o)
	# Per joint source: the weight goes with the first member (in the order of the observations) that gives the joint
	# value; a member that says otherwise is named without weight. In that order, so that the value that represents a
	# vote (the first one added) is the same as when the members were separate sources.
	share = {}
	for name, obs in joint.items():
		_, agree, _ = _joint_value(field_name, obs, config, get)
		weight = config.joint_weight(name, obs)
		first = min(agree, key=observations.index)
		for o in obs:
			share[id(o)] = weight if o is first else 0.0
	# a confirming source has a say only when another source is there (Config.confirm_only); one account that is not
	# trusted is no such source
	quiet = silent(observations, config)
	confirming = [o for o in observations if o.source in config.confirm_only]
	if all(o.source in config.confirm_only or o.source in quiet for o in observations):
		confirming = []
	for o in observations:
		group = config.groups.get(o.source)
		if any(o is c for c in confirming):
			continue
		if group:
			members[group].append(o)
		elif id(o) in share:
			_add(votes, field_name, get(o), share[id(o)], [o.source], config, config.joint.get(o.source))
		else:
			_add(votes, field_name, get(o), config.weight(o), [o.source], config)
	lone = []
	for group, obs in members.items():
		tally = []  # [value, {accounts}, [observations]]
		for acc, value, agree in _account_values(field_name, obs, config, get):
			for t in tally:
				if _same(field_name, t[0], value, config):
					t[1].add(acc)
					t[2].extend(agree)
					break
			else:
				tally.append([value, {acc}, list(agree)])
		weighed = []
		for value, accounts, agree in tally:
			w = accounts_weight(accounts, agree, config, field_name)
			if w:
				# between trusted accounts only they count: another account must not decide what they disagree on
				weighed.append((w, len(accounts & config.trusted) or len(accounts), value, agree))
			else:
				lone.append(Vote(value, 0.0, sorted(o.source for o in agree)))
		weighed.sort(key=lambda t: (-t[0], -t[1], str(t[2])))
		if weighed and (len(weighed) == 1 or weighed[0][:2] != weighed[1][:2]):
			w, _, value, agree = weighed[0]
			_add(votes, field_name, value, w, [o.source for o in agree], config, group)
	if not votes:
		# Only group members, and no value with a group vote (split evenly, or only accounts that are not trusted): fall
		# back to one vote per member, so the line has values (it is not confirmed by them, see _inclusion). One account
		# that is not trusted only when nobody else reports the line.
		others = [o for o in observations if not any(o is c for c in confirming)]
		for o in [o for o in others if o.source not in quiet] or others:
			_add(votes, field_name, get(o), config.weight(o, field_name), [o.source], config)
		lone = []
	# what another source says too, looked up before the confirming ones are added; joint ones are one vote (share)
	backed = {id(o) for o in confirming if any(v.weight > 0 and _same(field_name, v.value, get(o), config) for v in votes)}
	for o in confirming:
		_add(votes, field_name, get(o), share.get(id(o), config.weight(o)) if id(o) in backed else 0.0, [o.source], config,
			config.joint.get(o.source))
	for o in unbacked:
		_add(votes, field_name, get(o), 0.0, [o.source], config, config.joint.get(o.source))
	votes.sort(key=lambda v: (-v.weight, str(v.value)))
	_tie_break(votes, config, field_name)
	if proposals is not None:
		proposals += [v for v in lone if not _same(field_name, v.value, votes[0].value, config)]
	return votes


TIE = 1e-9  # weights this close are equal (sums of floats)


def _tie_break(votes, config, field_name=None):
	"""Config.tie_break: when the heaviest votes are an exact tie and one of them has a tie-break source, that vote goes
	first and is marked (Vote.tie_break). Not when a receiver group or a maintainers' correction is in the tie, and not
	for an empty value (a field the source does not give, such as a missing T2MI PID, is no value to win with; no PLS
	is gold 0, a value, see NONE_IS_A_VALUE)."""
	if not config.tie_break or len(votes) < 2:
		return
	tied = [v for v in votes if abs(v.weight - votes[0].weight) <= TIE]
	if len(tied) < 2:
		return
	for v in tied:
		for s in v.sources:
			if config.groups.get(s) or config.kinds.get(s) == "corrections":
				return
	for name in config.tie_break:
		if config.weights.get(name, 1.0) <= 0:
			continue
		for v in tied:
			if name in v.sources and not _empty(field_name, v.value):
				votes.remove(v)
				votes.insert(0, v)
				v.tie_break = name
				return


class SatelliteRules:
	"""How observations of satellite transponders are matched. Network = the orbital position (with the band step of
	satellites.xml); lines of one network can only be the same transponder with the same polarization, MIS and PLP and
	a frequency within the band tolerance."""
	MAX_SYMBOL_RATE_RATIO = 1.5
	ROLL_OFF = 1.35  # occupied bandwidth = symbol rate x 1.35 (DVB-S roll-off 0.35, the widest)

	@staticmethod
	def network(o):
		return o.position

	@staticmethod
	def key(tp):
		return (tp.polarization, tp.is_id, tp.t2mi_plp_id)

	@staticmethod
	def distance(a, b, config):
		"""How different two lines of the same transponder are; None if they cannot be the same transponder: a frequency
		further apart than the band tolerance or than half the bandwidth of the wider carrier (symbol rate x
		ROLL_OFF / 2), or symbol rates more than MAX_SYMBOL_RATE_RATIO apart (a narrow SCPC carrier and a wide
		transponder 1.5 MHz away are two carriers)."""
		df = abs(a.frequency - b.frequency)
		tolerance = config.tolerance_khz[band(a.frequency)]
		if a.symbol_rate and b.symbol_rate:
			high, low = max(a.symbol_rate, b.symbol_rate), min(a.symbol_rate, b.symbol_rate)
			if high > low * SatelliteRules.MAX_SYMBOL_RATE_RATIO:
				return None
			tolerance = min(tolerance, high * SatelliteRules.ROLL_OFF / 2 / 1000)
		if df > tolerance:
			return None
		d = df / 1000
		if a.symbol_rate and b.symbol_rate:
			d += 10 * abs(a.symbol_rate - b.symbol_rate) / max(a.symbol_rate, b.symbol_rate)
		d += 0.5 * (a.system != b.system) + 0.3 * (a.fec_inner != b.fec_inner) + 0.2 * (a.modulation != b.modulation)
		return d


class CableRules:
	"""Cable (DVB-C): network = the provider ("<ISO country>-<provider>", dvbgen/networks.py). Lines of one network are
	the same transponder within TOLERANCE_KHZ (start frequencies are on an 8 MHz raster, sometimes with a 125 or 250 kHz
	offset; 1 MHz keeps neighbouring channels apart); symbol rate, modulation, FEC and system are voted."""
	TOLERANCE_KHZ = 1000
	FIELDS = ("frequency", "symbol_rate", "modulation", "fec_inner", "inversion", "system")

	@staticmethod
	def network(o):
		return o.network

	@staticmethod
	def key(tp):
		return ()

	@staticmethod
	def distance(a, b, config):
		df = abs(a.frequency - b.frequency)
		if df > CableRules.TOLERANCE_KHZ:
			return None
		d = df / 1000
		if a.symbol_rate and b.symbol_rate:
			d += 10 * abs(a.symbol_rate - b.symbol_rate) / max(a.symbol_rate, b.symbol_rate)
		return d + 0.5 * (a.modulation != b.modulation) + 0.2 * (a.fec_inner != b.fec_inner) + 0.2 * (a.system != b.system)

	@staticmethod
	def make(values):
		return CableTransponder(**values)


class TerrestrialRules:
	"""Terrestrial (DVB-T/T2): network = the region ("<ISO country>-<region>"). Lines of one network with the same PLP
	are the same transponder within TOLERANCE_KHZ (channel raster 7 or 8 MHz; offsets of ±166 kHz stay one channel);
	the centre frequency, bandwidth, system (T, T2 or both) and the other parameters are voted. A line that states no
	PLP first gets the PLP the other sources state on its channel (dvbgen/networks.py join_plp)."""
	TOLERANCE_KHZ = 1000
	FIELDS = ("centre_frequency", "bandwidth", "constellation", "code_rate_hp", "code_rate_lp", "guard_interval",
		"transmission_mode", "hierarchy_information", "inversion", "system", "plp_id")

	@staticmethod
	def network(o):
		return o.network

	@staticmethod
	def key(tp):
		return (tp.plp_id,)

	@staticmethod
	def distance(a, b, config):
		df = abs(a.centre_frequency - b.centre_frequency) / 1000
		if df > TerrestrialRules.TOLERANCE_KHZ:
			return None
		return (df / 1000 + 0.5 * (a.system != b.system) + 0.3 * (a.bandwidth != b.bandwidth)
			+ 0.2 * (a.constellation != b.constellation))

	@staticmethod
	def make(values):
		return TerrestrialTransponder(**values)


class AtscRules:
	"""ATSC and QAM-B: network = a list of channels ("<ISO country>-<list>"). Lines of one list are the same channel within
	TOLERANCE_KHZ (6 MHz channels; the pilot offset of 28.6 kHz some lists add stays one channel)."""
	TOLERANCE_KHZ = 1000
	FIELDS = ("frequency_hz", "modulation", "inversion", "system")

	@staticmethod
	def network(o):
		return o.network

	@staticmethod
	def key(tp):
		return ()

	@staticmethod
	def distance(a, b, config):
		df = abs(a.frequency_hz - b.frequency_hz) / 1000
		if df > AtscRules.TOLERANCE_KHZ:
			return None
		return df / 1000 + 0.5 * (a.system != b.system) + 0.3 * (a.modulation != b.modulation)

	@staticmethod
	def make(values):
		return AtscTransponder(**values)


# Matching rules per delivery system: satellite here (combine()), cable and terrestrial in dvbgen/networks.py, which
# uses cluster() with these rules. Observations of a delivery system without rules are refused.
DELIVERY_RULES = {SATELLITE: SatelliteRules, CABLE: CableRules, TERRESTRIAL: TerrestrialRules, ATSC: AtscRules}


def rules_for(delivery):
	try:
		return DELIVERY_RULES[delivery]
	except KeyError:
		raise UnknownDelivery(f"delivery system {delivery!r} is not supported yet (supported: {', '.join(sorted(DELIVERY_RULES))})") from None


def _only_place(tp, other):
	"""tp with only its place on the dial (frequency and symbol rate) and every other value of other: the values of a line
	that only shows that a transponder is there must not choose which transponder that is."""
	return replace(other, **{k: v for k, v in vars(tp).items() if k in ("frequency", "centre_frequency", "symbol_rate")})


def cluster(observations, config):
	"""Group observations of the same transponder: same position, polarization, MIS and PLP, frequency within the band
	tolerance. A source can list several lines on one frequency (other symbol rate, FEC or system); those stay apart.
	Every line joins the closest group that has no line from its own source yet."""
	groups = defaultdict(list)
	for o in observations:
		rules = rules_for(o.delivery)
		groups[(o.delivery, rules.network(o)) + rules.key(o.transponder)].append(o)
	clusters = []
	for (delivery, position, *_), obs in groups.items():
		rules = DELIVERY_RULES[delivery]
		# Heaviest lines first (the same weight as in the vote, so including the age of the line), so their lines form
		# the groups the others join. Receivers of accounts that are not trusted come last: one such line must
		# never start a group that the lines of the other sources join, or the grouping (and with it the output) would
		# depend on it. Two such accounts still form their own groups, after all the others.
		# A confirming source comes after the sources that can add a line, for the same reason.
		# A line that only shows that a transponder is there comes last of all: its values are no measurement.
		obs.sort(key=lambda o: (o.presence, untrusted(o.source, config), o.source in config.confirm_only, -config.weight(o), o.source, o.transponder.frequency))
		local = []
		for o in obs:
			best, best_d = None, None
			for c in local:
				if any(x.source == o.source for x in c.observations):
					continue
				first = c.observations[0].transponder
				d = rules.distance(first, _only_place(o.transponder, first) if o.presence else o.transponder, config)
				if d is not None and (best_d is None or d < best_d):
					best, best_d = c, d
			if best is None:
				local.append(Cluster(position, [o]))
			else:
				best.observations.append(o)
		clusters += local
	return clusters


def _voters(name, obs, config):
	"""The observations that vote about field name: never those that only show that the transponder is there
	(Observation.presence), unless nothing else is there (the line then stays out, _inclusion). About the PLS (NONE_IS_A_VALUE) only sources that know it
	(Observation.pls_known: a feed that gives the PLS on none of its lines would otherwise vote "gold 0" on every
	line); when no source knows it, all of them (no PLS). One account that is not trusted, and a text that needs a source
	outside the receivers (Observation.needs_outside), are no source that knows it: alone they would decide."""
	obs = measured(obs) or obs
	if name in NONE_IS_A_VALUE:
		quiet = silent(obs, config)
		known = [o for o in obs if o.pls_known]
		if any(o.source not in quiet and not getattr(o, "needs_outside", False) for o in known):
			return known
	return obs


def decide(c, config):
	"""Pick the value of every field by weighted vote and decide whether the transponder goes in."""
	obs = c.observations  # one line per source, see cluster()
	values = {}
	for name in ("frequency",) + FIELDS:
		lone = []
		votes = _vote(name, _voters(name, obs, config), config, proposals=lone)
		if lone:
			c.proposals[name] = lone
		values[name] = votes[0].value
		c.provenance[name] = sorted(votes[0].sources)
		if votes[0].tie_break:
			c.tie_breaks[name] = votes[0].tie_break
		if len(votes) > 1:
			c.conflicts[name] = votes
	values["polarization"] = obs[0].transponder.polarization
	c.transponder = Transponder(**values)
	c.included, c.reason = _inclusion(obs, config)
	if not c.included and _inclusion(obs, config, lone=True)[0]:
		alone = sorted(o.source for o in obs if config.groups.get(o.source) and account(o.source, config) not in config.trusted)
		c.proposals["included"] = [Vote(True, 0.0, alone)]
	elif not c.included and all(config.groups.get(o.source) for o in obs):
		# A line that only receivers report and that they cannot add (one account, also a trusted one: two are
		# needed) is a proposal too, so that a new transponder is listed and a maintainer or a second scan can confirm it.
		c.proposals["included"] = [Vote(True, 0.0, sorted({o.source for o in obs}))]
	return c


def merge_identical(clusters, config):
	"""Included clusters of one network (position) whose vote gave exactly the same transponder are one line: the
	first keeps its decision and gets the observations, provenance and proposals of the others, which are dropped.
	cluster() joins every line of a source to another group, so a source with two lines near one frequency (an old and
	a new line, or one line twice with another rounding) starts a second group; when the vote gives both groups the
	same values, the output would have the line twice. The vote itself is not changed. -> the clusters that are left."""
	first, out = {}, []
	for c in clusters:
		if not c.included or c.transponder is None:
			out.append(c)
			continue
		key = (c.observations[0].delivery, c.position, type(c.transponder).__name__,
			tuple(sorted(vars(c.transponder).items())))
		keep = first.get(key)
		if keep is None:
			first[key] = c
			out.append(c)
			continue
		keep.observations += c.observations
		for name, sources in c.provenance.items():
			keep.provenance[name] = sorted(set(keep.provenance.get(name, [])) | set(sources))
		for name, votes in c.proposals.items():
			keep.proposals.setdefault(name, []).extend(votes)
		for name, source in c.tie_breaks.items():
			keep.tie_breaks.setdefault(name, source)
		keep.merged += 1 + c.merged
	return out


def leave_out_doubles(clusters, config):
	"""A transponder that goes in only thanks to a confirming source (Config.confirm_only) stays out when another line in
	the output is the same transponder within the matching tolerances (SatelliteRules.distance): some sources round the
	frequency differently, and the confirmation of a stray second line must not add the transponder twice."""
	if not config.confirm_only:
		return
	networks = defaultdict(list)
	for c in clusters:
		if c.included:
			networks[(c.observations[0].delivery, c.position)].append(c)
	for (delivery, _), found in networks.items():
		rules = rules_for(delivery)
		thanks = [c for c in found if any(o.source in config.confirm_only for o in c.observations) and not _inclusion(
			[o for o in c.observations if o.source not in config.confirm_only], config)[0]]
		for c in thanks:
			for other in found:
				if any(other is t for t in thanks) or rules.key(other.transponder) != rules.key(c.transponder):
					continue
				if rules.distance(other.transponder, c.transponder, config) is not None:
					c.included, c.reason = False, f"the same transponder as {other.transponder.label()}"
					break


def _inclusion(counted, config, lone=False):
	"""(included, reason) for the observations that count as confirmation. The receiver group confirms with
	group_strength(): one account that is not trusted does not count (lone=True: it counts as one account would, with
	a third of the group weight; to see whether it alone would add the transponder, for the proposals). A text of accounts
	that are not trusted counts only next to a source outside the receivers (Observation.needs_outside), and so does a line
	that only shows that the transponder is there (Observation.presence): its values must come from elsewhere."""
	if not outside(counted, config):
		counted = [o for o in counted if not getattr(o, "needs_outside", False)] or counted
		counted = measured(counted)
		if not counted:
			return False, "only scans that show that it is there, not its values"
	plain = [o for o in counted if not config.groups.get(o.source) and not config.joint.get(o.source)]
	grouped, joint = defaultdict(list), defaultdict(list)
	for o in counted:
		if config.groups.get(o.source):
			grouped[config.groups[o.source]].append(o)
		elif config.joint.get(o.source):
			joint[config.joint[o.source]].append(o)
	joints = {name: config.joint_weight(name, obs) for name, obs in joint.items()}
	strength = {}
	for g, obs in grouped.items():
		weight, accounts = group_strength(obs, config)
		every = {account(o.source, config) for o in obs}
		if lone and every - accounts:
			accounts = every
			weight = max(weight, max(config.weight(o) for o in obs) / config.full_group_accounts)
		if accounts:
			strength[g] = (weight, accounts)
	listed = plain + [o for obs in joint.values() for o in obs]
	if listed and not strength and all(o.source in config.confirm_only for o in listed):
		names = sorted({o.source for o in listed})
		return False, f"only {', '.join(names)}, which only confirm{'s' if len(names) == 1 else ''}"
	if not plain and not joints:
		accounts = sorted(set().union(*(a for _, a in strength.values())) if strength else set())
		if len(accounts) >= config.min_group_accounts:
			return True, f"{len(accounts)} receiver accounts"
		every = sorted({account(o.source, config) for obs in grouped.values() for o in obs})
		if len(every) == 1:
			return False, f"only receivers of {every[0]}"
		return False, f"receivers of {len(every)} accounts, {len(accounts)} counted (one account that is not trusted does not count)"
	count = len(plain) + len(strength) + len(joints)
	total = sum(config.weight(o) for o in plain) + sum(w for w, _ in strength.values()) + sum(joints.values())
	if count >= config.min_sources:
		return True, f"{count} sources"
	alone = None if count != 1 or strength else (plain[0].source if plain else next(iter(joints)))
	enough = sorted({o.source for o in listed} & config.enough_alone)
	if enough and total < config.single_source_weight:
		return True, f"{'only ' if alone else ''}{', '.join(enough)}, enough alone"
	if total >= config.single_source_weight:
		return True, (f"only {alone}, trusted" if alone else f"{count} sources, weight {total:g}")
	return False, (f"only {alone}" if alone else f"{count} sources, weight {total:g}")


def align(observations, config):
	"""Sources round positions differently (4.8E / 4.9E). Move every position that the reference does not have to the
	nearest position it does have, within config.align_distance and in the same band. The reference is
	config.reference_positions (in order of preference), else the heaviest source that is no group member (receiver)
	and no feed: one receiver scan must never be able to move the positions of all sources. Returns {(source, old): new}."""
	if not observations or not config.align_distance:
		return {}
	refs = config.reference_positions
	ref_sources = set()
	if not refs:
		candidates = [s for s in {o.source for o in observations}
			if not config.groups.get(s) and config.kinds.get(s) not in ("lamedb", "observations", "corrections")]
		if not candidates:
			return {}
		reference = max(candidates, key=lambda s: (config.weights.get(s, 1.0), s))
		ref_sources = {reference}
		known = defaultdict(set)  # band -> positions of the reference source
		for o in observations:
			if o.source == reference:
				known[band(o.transponder.frequency)].add(o.position)
		refs = [known]
	moved = {}
	anchors = config.position_reference if config.position_reference is not None and config.position_reference.active else None
	first, rest = refs[:config.anchor_after], refs[config.anchor_after:]
	# band -> position -> number of lines: the candidates for a new position. Lines of a position that only one account
	# that is not trusted reports (among the receivers of such accounts) are no candidate.
	others = defaultdict(set)
	for o in observations:
		if untrusted(o.source, config):
			others[(band(o.transponder.frequency), o.position)].add(account(o.source, config))
	reported = defaultdict(Counter)
	for o in observations:
		b = band(o.transponder.frequency)
		if o.presence or (untrusted(o.source, config) and len(others[(b, o.position)]) < 2):
			continue
		reported[b][o.position] += 1
	for o in observations:
		if o.source in ref_sources:
			continue
		b = band(o.transponder.frequency)
		if anchors is not None:
			# The previous output first (exact, then near); a position that is new goes to the nearest active object,
			# else ITU filing; only then to the other references.
			if any(o.position in r.get(b, ()) for r in first):
				continue
			new = None
			for r in first:
				near = [p for p in r.get(b, ()) if abs(p - o.position) <= config.align_distance]
				if near:
					new = min(near, key=lambda p: (abs(p - o.position), p))
					break
			if new is None:
				new = gate.anchor(o.position, o.transponder.frequency, anchors, config.align_distance, reported[b])
			if new is not None:
				if new != o.position:
					moved[(o.source, o.position)] = new
					o.position = new
				continue
			search = rest
		else:
			search = refs
		if any(o.position in r.get(b, ()) for r in search):
			continue
		for r in search:
			near = [p for p in r.get(b, ()) if abs(p - o.position) <= config.align_distance]
			if near:
				new = min(near, key=lambda p: (abs(p - o.position), p))
				moved[(o.source, o.position)] = new
				o.position = new
				break
	return moved


def first_line(c, config):
	"""The line of a cluster whose place in its source orders lines on one frequency: the heaviest one, never one of a
	silent account, and one that only shows that the transponder is there last."""
	quiet = silent(c.observations, config)
	return min(c.observations, key=lambda o: (o.presence, o.source in quiet, o.source in config.confirm_only, -config.weight(o), o.source))


def name_key(config):
	"""Sort key of the sources that can name a position or network (the highest wins): no receiver first, no
	maintainers' correction, a trusted account before one that is not, then the weight; between equal ones the first
	in the alphabet, so the order in which the sources are read does not matter."""
	return lambda kv: (not config.groups.get(kv[0]), config.kinds.get(kv[0]) != "corrections",
		kv[0] not in config.confirm_only, not untrusted(kv[0], config), config.weights.get(kv[0], 1.0),
		tuple(-ord(c) for c in kv[0]) + (1,))


def line_order(tp, index):
	"""Sort key of the lines of one position: the frequency, the place of the line in its source (first_line), then the
	values, so the order in which the sources are read does not matter."""
	return (tp.frequency, index) + tuple(-1 if v is None else v for v in (tp.polarization, tp.is_id, tp.t2mi_plp_id)
		+ tuple(vars(tp).values()))


def combine(observations, config=None, names=None, listed=None):
	"""observations: list of Observation. names: optional {position: name} to use for the output (else the name from the
	heaviest source). listed: the entries of curated/satellites/names.json (dvbgen/names.py): their name, flags and order
	come first; the positions it does not list are in Result.unnamed."""
	config = config or Config()
	for o in observations:
		rules_for(o.delivery)  # refuses delivery systems that are not supported yet, before anything is changed
		if o.delivery != SATELLITE:
			raise ValueError(f"combine() is for satellite; {o.delivery} observations go through dvbgen.networks.combine()")
	gone = expired(observations, config)
	observations = [o.copy() for o in observations if o.source not in gone]
	moved = align(observations, config)
	sources = sorted({o.source for o in observations})
	positions = defaultdict(dict)
	for o in observations:
		if o.satellite or config.kinds.get(o.source) != "corrections":  # a correction without a name gives no name
			positions[o.position].setdefault(o.source, o.satellite)
	clusters = merge_identical([decide(c, config) for c in cluster(observations, config)], config)
	leave_out_doubles(clusters, config)
	applied = apply_removals(clusters, config)
	polarization = polarization_conflicts(clusters, config)
	review, gate_state = apply_gate(clusters, config)
	by_position = defaultdict(list)
	for c in clusters:
		if c.included:
			by_position[c.position].append((c.transponder, first_line(c, config).index))
	satellites = []
	own = {e["position"]: e for e in listed} if listed is not None else {}
	unnamed = {} if listed is not None else None
	for position in (names_file.order(by_position, [e["position"] for e in listed]) if listed is not None else sorted(by_position)):
		tps = [t for t, _ in sorted(by_position[position], key=lambda ti: line_order(*ti))]
		flags = 1
		if position in own:
			name, flags = own[position]["name"], own[position]["flags"]
		elif names and position in names:
			name = names[position]
		elif positions[position]:
			name = max(positions[position].items(), key=name_key(config))[1]
		else:  # only a correction without a name
			name = f"{abs(position) / 10:.1f}{'W' if position < 0 else 'E'}"
		if unnamed is not None and position not in own:
			unnamed[position] = name
		satellites.append(Satellite(position, name, flags, tps))
	result = Result(satellites, clusters, dict(positions), sources, moved, review, gate_state)
	result.config = config
	result.polarization = polarization
	result.expired = gone
	result.confirm_only = set(config.confirm_only)
	result.unseen = unseen_by_receivers(clusters, config) if config.groups else None
	if any(getattr(o, "signal", None) is not None for c in clusters for o in c.observations):
		result.signal = signal.summary(clusters, config)
	result.unnamed = unnamed
	result.corrections = correction_effects(applied, clusters) if config.corrections is not None else None
	return result


def apply_removals(clusters, config):
	"""The "remove" corrections (Config.corrections): included lines they match are left out. -> the entries (copies),
	a removal with its "effect"."""
	from . import corrections as corr
	out = []
	for e in config.corrections or []:
		e = dict(e)
		if e["action"] == "remove":
			n = 0
			for c in clusters:
				if c.included and c.transponder is not None and corr.matches(e, c.observations[0].delivery, c.position,
						c.transponder, lambda k, a, b: _same(k, a, b, config)):
					c.included, c.reason = False, f"removed by the {corr.SOURCE}: {e['reason']}"
					n += 1
			e["effect"] = f"{n} line{'' if n == 1 else 's'} left out" if n else "no line matched"
		out.append(e)
	return out


def correction_effects(entries, clusters):
	"""The effect of every "add" correction (whether its line is in the output) next to that of the removals."""
	from . import corrections as corr
	where = {}
	for c in clusters:
		for o in c.observations:
			if o.source == corr.SOURCE:
				where[(o.delivery, o.index)] = c
	for e in entries:
		if e["action"] == "add":
			c = where.get((e["delivery"], e["index"]))
			e["effect"] = "in the output" if c is not None and c.included else f"not in the output ({c.reason if c else 'not read'})"
	return entries


CHECKED_LISTS = ("lyngsat",)  # the sources whose replaced lines unseen_by_receivers() names


@dataclass
class Unseen:
	"""A line of LyngSat that the vote replaced by another line, on a position receivers scanned, that no receiver
	reports. trusted: the receivers of trusted accounts with lines on the position; others: how many other receivers."""
	position: int
	line: Transponder  # as the list gives it
	output: Transponder  # the line it went into
	sources: list
	trusted: list
	others: int


def _same_line(a, b, config):
	"""Whether two satellite lines are the same carrier: same polarization, MIS and PLP, and frequency and symbol rate
	within the tolerances that count as the same value (Config.frequency_same_khz, Config.symbol_rate_tolerance)."""
	return (SatelliteRules.key(a) == SatelliteRules.key(b) and _same("frequency", a.frequency, b.frequency, config)
		and _same("symbol_rate", a.symbol_rate, b.symbol_rate, config))


def unseen_by_receivers(clusters, config, lists=CHECKED_LISTS):
	"""Report only, the output does not change: lines of LyngSat that went into an included transponder with
	other values (the vote replaced them), on a position where at least one receiver scan that counts (not expired) has
	lines, that no receiver reports and that are not in the output as another line. A transponder check only tunes the
	lines of satellites.xml, so "no receiver reports it" means that no receiver locked it: candidates to check, not
	proof that the line is gone. A scan with signal values (dvbgen/signal.py) only counts here when it locked another
	transponder of the same position, polarisation and LNB band with enough margin (signal.absence_counts); a scan
	without signal values counts as before, one that only shows that transponders are there (Observation.presence) not at
	all. -> [Unseen], by position and frequency."""
	receivers, output = defaultdict(list), defaultdict(list)
	for c in clusters:
		for o in c.observations:
			if config.groups.get(o.source) and o.delivery == SATELLITE and not o.presence:
				receivers[c.position].append(o)
		if c.included and c.transponder is not None:
			output[c.position].append(c.transponder)
	found = {}
	for c in clusters:
		if not c.included or c.transponder is None or c.position not in receivers:
			continue
		for o in c.observations:
			t = o.transponder
			if o.source not in lists or o.delivery != SATELLITE:
				continue
			if any(_same_line(t, x, config) for x in output[c.position]):
				continue
			if any(_same_line(t, r.transponder, config) for r in receivers[c.position]):
				continue
			names = sorted(_absence_witnesses(receivers[c.position], t, config))
			if not names:
				continue
			key = (c.position, tuple(sorted(vars(t).items())))
			if key not in found:
				trusted = [n for n in names if account(n, config) in config.trusted]
				found[key] = Unseen(c.position, t, c.transponder, [], trusted, len(names) - len(trusted))
			if o.source not in found[key].sources:
				found[key].sources.append(o.source)
	return sorted(found.values(), key=lambda u: (u.position, u.line.frequency, u.line.polarization, u.line.symbol_rate))


def _absence_witnesses(observations, line, config):
	"""The receivers (sources) among the observations of one position whose not reporting line counts: every receiver
	without signal values, and a receiver with signal values only per signal.absence_counts()."""
	by_source = defaultdict(list)
	for o in observations:
		by_source[o.source].append(o)
	out = set()
	for source, obs in by_source.items():
		scan = signal.scan_of(obs)
		if scan is None:
			out.add(source)
			continue
		stored = {o.signal.entry.position for o in obs if getattr(o, "signal", None) is not None}
		if any(signal.absence_counts(scan, p, line, config) for p in stored):
			out.add(source)
	return out


OTHER_POLARIZATION = {0: 1, 1: 0, 2: 3, 3: 2}  # H <-> V, L <-> R


@dataclass
class PolarizationConflict:
	"""Two transponders in the output on (almost) the same frequency and symbol rate, but with the other polarization,
	that not several independent sources each report as two transponders: probably one transponder that a source gives
	with the wrong polarization. left_out: the side that was left out (None: both stay)."""
	position: int
	sides: list  # [Cluster, Cluster]
	both: list  # sources that report both sides as separate transponders
	left_out: object = None
	why: str = ""


def _units(observations, config):
	"""The independent votes among observations: every source that is no group member, plus one per group that
	confirms (group_strength: one account that is not trusted does not). -> {name (source or group): weight}."""
	units, grouped, joint = {}, defaultdict(list), defaultdict(list)
	for o in observations:
		group = config.groups.get(o.source)
		if group:
			grouped[group].append(o)
		elif config.joint.get(o.source):
			joint[config.joint[o.source]].append(o)
		else:
			units[o.source] = max(units.get(o.source, 0.0), config.weight(o))
	for group, obs in grouped.items():
		weight, accounts = group_strength(obs, config)
		if accounts:
			units[group] = weight
	for name, obs in joint.items():
		units[name] = config.joint_weight(name, obs)
	return units


def _support(c, config):
	"""(independent votes, weight) of the observations of a cluster, as the inclusion counts them."""
	units = _units(c.observations, config)
	return set(units), sum(units.values())


def _corrected(c, config):
	"""Whether a maintainers' correction ("add") is among the observations of a cluster."""
	return any(config.kinds.get(o.source) == "corrections" for o in c.observations)


def _pair(a, b, config):
	"""Whether two included clusters of one position are the same transponder apart from the polarization."""
	ta, tb = a.transponder, b.transponder
	if OTHER_POLARIZATION.get(ta.polarization) != tb.polarization:
		return False
	if (ta.is_id, ta.t2mi_plp_id) != (tb.is_id, tb.t2mi_plp_id) or band(ta.frequency) != band(tb.frequency):
		return False
	if abs(ta.frequency - tb.frequency) > config.tolerance_khz[band(ta.frequency)]:
		return False
	return bool(ta.symbol_rate and tb.symbol_rate) and _same("symbol_rate", ta.symbol_rate, tb.symbol_rate, config)


def polarization_conflicts(clusters, config):
	"""Clustering keeps the polarizations apart, so a source with the wrong polarization gives no conflict but a second
	transponder (H and V) that goes in when that source weighs enough. Find included pairs on one position with (almost)
	the same frequency and symbol rate and the other polarization (H/V, L/R). A pair that at least two independent
	sources each report as two transponders is real (co-frequent transponders) and stays. Otherwise it is a conflict:
	a side that only one independent source (or one group) gives is left out; when both sides have only one, the lighter
	one is left out (equal weight: both stay); when both have more, both stay. A side with a maintainers' correction
	("add") is never left out. -> [PolarizationConflict]."""
	by_network = defaultdict(list)
	for c in clusters:
		if c.included and c.transponder is not None:
			by_network[(c.observations[0].delivery, c.position)].append(c)
	found = []
	for (_, position), cs in sorted(by_network.items(), key=lambda kv: kv[0][1]):
		cs.sort(key=lambda c: (c.transponder.frequency, c.transponder.polarization))
		for i, a in enumerate(cs):
			for b in cs[i + 1:]:
				if b.transponder.frequency - a.transponder.frequency > config.tolerance_khz[band(a.transponder.frequency)]:
					break
				if not (a.included and b.included) or not _pair(a, b, config):
					continue
				ua, wa = _support(a, config)
				ub, wb = _support(b, config)
				both = sorted(ua & ub)
				if len(both) >= 2:
					continue  # real co-frequent transponders, confirmed by several sources
				conflict = PolarizationConflict(position, [a, b], both)
				weak = [c for c, u in ((a, ua), (b, ub)) if len(u) == 1 and not _corrected(c, config)]
				if len(weak) == 1:
					conflict.left_out = weak[0]
					conflict.why = "only one source gives this polarization"
				elif len(weak) == 2 and wa != wb:
					conflict.left_out = a if wa < wb else b
					conflict.why = "both polarizations come from one source each: the lighter one is left out"
				elif _corrected(a, config) or _corrected(b, config):
					conflict.why = "a maintainers' correction gives one polarization, other sources the other: both stay"
				else:
					conflict.why = ("both polarizations come from one source each with the same weight: both stay"
						if weak else "both polarizations are confirmed by several sources: both stay")
				if conflict.left_out is not None:
					other = b if conflict.left_out is a else a
					conflict.left_out.included = False
					conflict.left_out.reason = (f"polarization conflict with {POL_LETTERS[other.transponder.polarization]}"
						f" ({', '.join(other.sources)}): left out")
				found.append(conflict)
	return found


def apply_gate(clusters, config):
	"""Leave out included transponders on new positions without an active object or ITU filing; a line
	of a maintainers' correction ("add") is reviewed already and stays. -> (review, state)."""
	ref = config.position_reference
	if ref is None:
		return {}, ""
	if not ref.active:
		return {}, f"off: the data of the position check is not available ({ref.note}); nothing was held back"
	previous = config.previous_positions or set()
	review = {}
	for c in clusters:
		if not c.included or c.position in previous or _corrected(c, config):
			continue
		degrees = gate.real_tenths(c.position, c.transponder.frequency) / 10.0
		ok, why = ref.backed(degrees)
		if ok:
			continue
		c.included, c.reason = False, "new position without an active object or ITU filing: to review"
		r = review.setdefault(c.position, {"real": degrees, "band": band(c.transponder.frequency), "transponders": 0,
			"sources": set(), "why": why})
		r["transponders"] += 1
		r["sources"].update(c.sources)
	for r in review.values():
		r["sources"] = sorted(r["sources"])
	held = sum(r["transponders"] for r in review.values())
	return review, (f"on ({ref.note}): {len(review)} new positions held back for review ({held} transponders)"
		if review else f"on ({ref.note}): no new position held back")
