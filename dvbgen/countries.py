"""Countries of cable and terrestrial networks as ISO 3166-1 alpha-2 codes, the codes of the receiver plugin
(clients/enigma2/plugin/ChannelListsUpdate/countries.py, loaded from this repository so there is one list).

enigma2's cables.xml and terrestrial.xml give the country as an alpha-3 code (countrycode="DEU"); dtv-scan-tables names
its files with a two-letter prefix ("de-Berlin", "uk-WinterHill"). Both are normalised here to alpha-2 ("DE", "GB").
NO_COUNTRY ("XX", a code ISO keeps for private use) marks the lists that are meant for any country, such as the
brute-force scans and the generic "Europe" list.
"""
import importlib.util
import os

NO_COUNTRY = "XX"

# ISO 3166-1: alpha-3 -> alpha-2, every officially assigned code.
_PAIRS = """
ABW AW AFG AF AGO AO AIA AI ALA AX ALB AL AND AD ARE AE ARG AR ARM AM ASM AS ATA AQ ATF TF ATG AG AUS AU AUT AT AZE AZ
BDI BI BEL BE BEN BJ BES BQ BFA BF BGD BD BGR BG BHR BH BHS BS BIH BA BLM BL BLR BY BLZ BZ BMU BM BOL BO BRA BR BRB BB
BRN BN BTN BT BVT BV BWA BW CAF CF CAN CA CCK CC CHE CH CHL CL CHN CN CIV CI CMR CM COD CD COG CG COK CK COL CO COM KM
CPV CV CRI CR CUB CU CUW CW CXR CX CYM KY CYP CY CZE CZ DEU DE DJI DJ DMA DM DNK DK DOM DO DZA DZ ECU EC EGY EG ERI ER
ESH EH ESP ES EST EE ETH ET FIN FI FJI FJ FLK FK FRA FR FRO FO FSM FM GAB GA GBR GB GEO GE GGY GG GHA GH GIB GI GIN GN
GLP GP GMB GM GNB GW GNQ GQ GRC GR GRD GD GRL GL GTM GT GUF GF GUM GU GUY GY HKG HK HMD HM HND HN HRV HR HTI HT HUN HU
IDN ID IMN IM IND IN IOT IO IRL IE IRN IR IRQ IQ ISL IS ISR IL ITA IT JAM JM JEY JE JOR JO JPN JP KAZ KZ KEN KE KGZ KG
KHM KH KIR KI KNA KN KOR KR KWT KW LAO LA LBN LB LBR LR LBY LY LCA LC LIE LI LKA LK LSO LS LTU LT LUX LU LVA LV MAC MO
MAF MF MAR MA MCO MC MDA MD MDG MG MDV MV MEX MX MHL MH MKD MK MLI ML MLT MT MMR MM MNE ME MNG MN MNP MP MOZ MZ MRT MR
MSR MS MTQ MQ MUS MU MWI MW MYS MY MYT YT NAM NA NCL NC NER NE NFK NF NGA NG NIC NI NIU NU NLD NL NOR NO NPL NP NRU NR
NZL NZ OMN OM PAK PK PAN PA PCN PN PER PE PHL PH PLW PW PNG PG POL PL PRI PR PRK KP PRT PT PRY PY PSE PS PYF PF QAT QA
REU RE ROU RO RUS RU RWA RW SAU SA SDN SD SEN SN SGP SG SGS GS SHN SH SJM SJ SLB SB SLE SL SLV SV SMR SM SOM SO SPM PM
SRB RS SSD SS STP ST SUR SR SVK SK SVN SI SWE SE SWZ SZ SXM SX SYC SC SYR SY TCA TC TCD TD TGO TG THA TH TJK TJ TKL TK
TKM TM TLS TL TON TO TTO TT TUN TN TUR TR TUV TV TWN TW TZA TZ UGA UG UKR UA UMI UM URY UY USA US UZB UZ VAT VA VCT VC
VEN VE VGB VG VIR VI VNM VN VUT VU WLF WF WSM WS YEM YE ZAF ZA ZMB ZM ZWE ZW
""".split()
ALPHA3 = dict(zip(_PAIRS[0::2], _PAIRS[1::2]))
# Kosovo has no code in ISO 3166-1. XK and XKX are from the ranges the standard leaves to its users (XA to XZ, XAA to XZZ) and are
# the ones in general use. A code here says which list the channels are in, nothing else.
KOSOVO, KOSOVO_NAME = "XK", "Kosovo"
ALPHA3["XKX"] = KOSOVO
ALPHA3_OF = {v: k for k, v in ALPHA3.items()}

_HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN_COUNTRIES = os.path.join(_HERE, "..", "clients", "enigma2", "plugin", "ChannelListsUpdate", "countries.py")


def _plugin():
	spec = importlib.util.spec_from_file_location("dvbgen_plugin_countries", PLUGIN_COUNTRIES)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


plugin = _plugin()
if KOSOVO not in plugin.COUNTRIES:  # the plugin's list has the codes of ISO 3166-1 only; this copy is the generator's own
	plugin.COUNTRIES[KOSOVO] = KOSOVO_NAME
	plugin.INDEX[plugin.key(KOSOVO_NAME)] = KOSOVO


def alpha2(text):
	"""Alpha-2 code of an alpha-3 code ("DEU"), an alpha-2 code in any case ("de", also "uk") or a country name; None
	when unknown or empty."""
	text = str(text or "").strip()
	if len(text) == 3 and text.isalpha() and text.upper() in ALPHA3:
		return ALPHA3[text.upper()]
	return plugin.code(text)


def alpha3(code):
	"""Alpha-3 code of an alpha-2 code, "" for NO_COUNTRY or an unknown code (enigma2 then gets no countrycode)."""
	return ALPHA3_OF.get(code, "")


def names(code):
	"""The English name and the usual own-language names of a country (to take them out of a region name)."""
	out = [plugin.COUNTRIES.get(code, "")] + list(plugin.ALIASES.get(code, ()))
	return [n for n in out if n]
