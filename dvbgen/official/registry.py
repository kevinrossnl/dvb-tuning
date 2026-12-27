"""The sources of the cable and terrestrial feeds (dvbgen/official/feeds.py, workflow cables-terrestrial-sources.yml).

Chosen from the source inventory because they are official (regulator, the network operator's project site, or the
provider itself), stable, machine-readable or a document with a fixed layout, allowed by robots.txt and reachable from
GitHub Actions without a bot check (tested 2026-12-14). docs/sources/attribution.md has the terms and the
attribution, takedown.md the steps when a source asks to stop, and the notes of docs/sources/ the sources that were not used, with the reason.

Only facts are taken: frequencies, symbol rates, modulation, IDs and the names of the sites, regions or providers.

Sources marked maintainers=True are not fetched by the workflow (GitHub Actions is refused, or robots.txt does not allow
automated requests): the maintainers deliver the feed in
inputs/feeds/<cables|terrestrial>/<name>.json of this repository (docs/sources/cables-terrestrial-feeds.md). They are reported and vote exactly as
the others (feeds.read_folder reads both).

Every source is asked at most once a week, failed requests included (feeds.fetch, feeds.WEEKLY); a run in between keeps
the feed of the last run that asked it, also when its parser changed, unless a person names the source. A source with
min_interval is never asked more often than that (at-rtr: 7 days).

The sources are found, not listed: every module of dvbgen/official/parsers/ (cables_<country>_<source>.py,
terrestrial_<country>_<source>.py) gives its feeds (every FEED... that is a FeedSource) and, when terrestrial.xml is
checked against it, its CHECK (a Source). A new source is a new module, with its test in
tests/official/test_<country>_<source>.py and its rows in the documentation (tests/official/test_source_registry.py
says which are missing); this file does not change. A source stops when its module is removed (docs/sources/takedown.md).
"""
import importlib
import pkgutil

from .. import deliveries
from . import channelplan, parsers
from .common import BASES, FOLDERS, TERRESTRIAL, FeedSource, Source

# The order of the sources in the report and the lists up to 2026-12-22 (the order they were added in): kept, so the
# files made from it do not change. A source that is not named here comes after these, by name: do not add new ones.
FIRST = ("cz-ctu", "fi-traficom", "de-dvbt2hd", "at-magenta", "be-telenet", "be-voo", "se-teracom", "es-mtdfp", "sk-teleoff",
	"hu-nmhh", "nl-rdi", "es-mtdfpregional", "pt-meo", "lt-rrt", "is-fjarskiptastofa", "fi-lounea", "fi-telia", "mk-telekabel",
	"li-dorfnetz", "gb-ofcom", "au-acma", "nl-ziggo", "at-rtr", "pl-uke", "ie-2rn", "ee-levira", "nz-rsm", "lv-lvrtc", "ru-rtrs")
FIRST_CHECKS = ("GB", "CZ", "FI", "ES")  # the same for the countries of the check


def modules(package=parsers):
	"""The modules of the package, by name (a name that starts with "_" is a helper, not a source)."""
	names = sorted(m.name for m in pkgutil.iter_modules(package.__path__))
	return [importlib.import_module(f"{package.__name__}.{n}") for n in names if not n.startswith("_")]


def _ordered(items, first, key):
	return sorted(items, key=lambda x: (first.index(key(x)) if key(x) in first else len(first), key(x)))


def discover(found):
	"""([FeedSource], {country: Source}) of the parser modules found, in the order of FIRST and FIRST_CHECKS. ValueError
	for a module without a feed or with a file name that is not the one of its feed, for a feed or a country of the
	check that is there twice, and for a terrestrial source of a country without a channel plan."""
	feeds, checks = {}, {}
	for module in found:
		file = module.__name__.rsplit(".", 1)[-1]
		own = [v for k, v in vars(module).items() if k.startswith("FEED") and isinstance(v, FeedSource)]
		if not own:
			raise ValueError(f"{file}: no FEED (a FeedSource)")
		for s in own:
			prefix = f"{deliveries.pick(s.delivery, FOLDERS)}_{s.country.lower()}_"
			if not file.startswith(prefix):
				raise ValueError(f"{file}: the feed {s.name} is {s.delivery} of {s.country}, so the name must start with {prefix}")
			if s.name in feeds:
				raise ValueError(f"{file}: the feed {s.name} is there twice")
			if s.basis not in (None, *BASES):
				raise ValueError(f"{file}: the basis {s.basis!r} is not one of {', '.join(BASES)}")
			if bool(s.key) != bool(s.request) or s.key and (s.multi or s.pattern or s.journal):
				raise ValueError(f"{file}: a key and a request belong together, for one address")
			if s.delivery == TERRESTRIAL:
				channelplan.plan_of(s.country)
			feeds[s.name] = s
		check = getattr(module, "CHECK", None)
		if isinstance(check, Source):
			if check.country in checks:
				raise ValueError(f"{file}: a second list for the check of {check.country}")
			checks[check.country] = check
	return (_ordered(feeds.values(), FIRST, lambda s: s.name),
		{s.country: s for s in _ordered(checks.values(), FIRST_CHECKS, lambda s: s.country)})


SOURCES, CHECKS = discover(modules())
BY_NAME = {s.name: s for s in SOURCES}
FEEDS = tuple(s.feed for s in SOURCES)
WORKFLOW = tuple(s for s in SOURCES if not s.maintainers)  # fetched by the workflow cables-terrestrial-sources
MAINTAINERS = tuple(s for s in SOURCES if s.maintainers)  # inputs/feeds/<folder>/<name>.json, by the maintainers
WORKFLOW_FEEDS = tuple(s.feed for s in WORKFLOW)


def basis(name):
	"""What the lines of a source rest on (common.BASES); None for a source that is not in the registry or does not say it."""
	return BY_NAME[name].basis if name in BY_NAME else None
