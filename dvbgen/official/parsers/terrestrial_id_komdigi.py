"""Indonesia, terrestrial: the channels per service area (wilayah layanan) of the frequency master plan of digital television, kept in
curated/terrestrial/id-channel-plan.json (_nationalplan.py).

Regulation 6 of 2019 of the Ministry of Communication and Informatics, now Komdigi (Berita Negara 2019/840, in force since 31 July 2019):
annex II has 225 service areas in 34 provinces, each with its municipalities and three to eight channels. DVB-T2 (article 9). It is a
plan, no measurement. Article 6 keeps channels 22 to 26 for future digital television; five of them are in annex II all the
same (Jakarta 24 and 26, Jawa Barat 7, Jawa Timur 8) and are "planned": in the feed, in no list.

The file gives the areas and their provinces. The feed is read from the PDF itself: a newer edition with the same areas changes the
channels of the feed, not of this file.
"""
from ..common import MB, TERRESTRIAL, FeedSource
from . import _nationalplan

COUNTRY = "ID"
FILE = "curated/terrestrial/id-channel-plan.json"
PAGE = "https://peraturan.bpk.go.id/Details/255669/permenkominfo-no-6-tahun-2019"
URL = "https://peraturan.bpk.go.id/Download/312362/2019permen6..pdf"


def parse(data, stats):
	return _nationalplan.parse(data, stats, COUNTRY)


FEED = FeedSource("id-komdigi", COUNTRY, TERRESTRIAL, "Komdigi, frequency master plan of digital television (Regulation 6 of 2019)", PAGE, URL, "json", MB, parse,
	"no terms stated (a regulation of the ministry); only facts are taken",
	"Source: Kementerian Komunikasi dan Informatika, Peraturan Menteri 6/2019 (Berita Negara Republik Indonesia 2019/840)", maintainers=True, basis="plan")
