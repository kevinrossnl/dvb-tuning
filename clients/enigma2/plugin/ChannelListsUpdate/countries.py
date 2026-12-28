"""Countries as ISO 3166-1 alpha-2 codes: the country of a receiver ("region" in the settings and in the description
file of a scan) is always one of these codes in capitals, for example "NL".

Standard library only, no enigma2: used by the plugin (setup screen and settings page), by channel_lists_update.py and by
scripts/checks/receiver_pr.py. The English names are the short names in common use; on the receiver they are shown
from OWN_NAMES for a language that has them, else translated where the image has a translation (i18n.country_name),
always with the code: "Nederland (NL)".

- code(text): a code, an English name or a usual name of a European country in its own language ("Nederland",
  "Deutschland", "Holland") -> the code, None when unknown;
- guess(language, timezone): the country of the time zone of the box ("Europe/Berlin" -> "DE"), else of the country part
  of its language ("nl_NL" -> "NL");
- choices(translate): [(code, "Name (CODE)")] sorted by the shown name.
"""
import os
import re
import unicodedata

# Every officially assigned ISO 3166-1 alpha-2 code with a short English name.
COUNTRIES = {
	"AD": "Andorra", "AE": "United Arab Emirates", "AF": "Afghanistan", "AG": "Antigua and Barbuda", "AI": "Anguilla",
	"AL": "Albania", "AM": "Armenia", "AO": "Angola", "AQ": "Antarctica", "AR": "Argentina", "AS": "American Samoa",
	"AT": "Austria", "AU": "Australia", "AW": "Aruba", "AX": "Åland Islands", "AZ": "Azerbaijan",
	"BA": "Bosnia and Herzegovina", "BB": "Barbados", "BD": "Bangladesh", "BE": "Belgium", "BF": "Burkina Faso",
	"BG": "Bulgaria", "BH": "Bahrain", "BI": "Burundi", "BJ": "Benin", "BL": "Saint Barthélemy", "BM": "Bermuda",
	"BN": "Brunei", "BO": "Bolivia", "BQ": "Caribbean Netherlands", "BR": "Brazil", "BS": "Bahamas", "BT": "Bhutan",
	"BV": "Bouvet Island", "BW": "Botswana", "BY": "Belarus", "BZ": "Belize",
	"CA": "Canada", "CC": "Cocos (Keeling) Islands", "CD": "Congo (Kinshasa)", "CF": "Central African Republic",
	"CG": "Congo (Brazzaville)", "CH": "Switzerland", "CI": "Côte d'Ivoire", "CK": "Cook Islands", "CL": "Chile",
	"CM": "Cameroon", "CN": "China", "CO": "Colombia", "CR": "Costa Rica", "CU": "Cuba", "CV": "Cape Verde",
	"CW": "Curaçao", "CX": "Christmas Island", "CY": "Cyprus", "CZ": "Czechia",
	"DE": "Germany", "DJ": "Djibouti", "DK": "Denmark", "DM": "Dominica", "DO": "Dominican Republic", "DZ": "Algeria",
	"EC": "Ecuador", "EE": "Estonia", "EG": "Egypt", "EH": "Western Sahara", "ER": "Eritrea", "ES": "Spain",
	"ET": "Ethiopia",
	"FI": "Finland", "FJ": "Fiji", "FK": "Falkland Islands", "FM": "Micronesia", "FO": "Faroe Islands", "FR": "France",
	"GA": "Gabon", "GB": "United Kingdom", "GD": "Grenada", "GE": "Georgia", "GF": "French Guiana", "GG": "Guernsey",
	"GH": "Ghana", "GI": "Gibraltar", "GL": "Greenland", "GM": "Gambia", "GN": "Guinea", "GP": "Guadeloupe",
	"GQ": "Equatorial Guinea", "GR": "Greece", "GS": "South Georgia and the South Sandwich Islands", "GT": "Guatemala",
	"GU": "Guam", "GW": "Guinea-Bissau", "GY": "Guyana",
	"HK": "Hong Kong", "HM": "Heard Island and McDonald Islands", "HN": "Honduras", "HR": "Croatia", "HT": "Haiti",
	"HU": "Hungary",
	"ID": "Indonesia", "IE": "Ireland", "IL": "Israel", "IM": "Isle of Man", "IN": "India",
	"IO": "British Indian Ocean Territory", "IQ": "Iraq", "IR": "Iran", "IS": "Iceland", "IT": "Italy",
	"JE": "Jersey", "JM": "Jamaica", "JO": "Jordan", "JP": "Japan",
	"KE": "Kenya", "KG": "Kyrgyzstan", "KH": "Cambodia", "KI": "Kiribati", "KM": "Comoros", "KN": "Saint Kitts and Nevis",
	"KP": "North Korea", "KR": "South Korea", "KW": "Kuwait", "KY": "Cayman Islands", "KZ": "Kazakhstan",
	"LA": "Laos", "LB": "Lebanon", "LC": "Saint Lucia", "LI": "Liechtenstein", "LK": "Sri Lanka", "LR": "Liberia",
	"LS": "Lesotho", "LT": "Lithuania", "LU": "Luxembourg", "LV": "Latvia", "LY": "Libya",
	"MA": "Morocco", "MC": "Monaco", "MD": "Moldova", "ME": "Montenegro", "MF": "Saint Martin", "MG": "Madagascar",
	"MH": "Marshall Islands", "MK": "North Macedonia", "ML": "Mali", "MM": "Myanmar", "MN": "Mongolia", "MO": "Macao",
	"MP": "Northern Mariana Islands", "MQ": "Martinique", "MR": "Mauritania", "MS": "Montserrat", "MT": "Malta",
	"MU": "Mauritius", "MV": "Maldives", "MW": "Malawi", "MX": "Mexico", "MY": "Malaysia", "MZ": "Mozambique",
	"NA": "Namibia", "NC": "New Caledonia", "NE": "Niger", "NF": "Norfolk Island", "NG": "Nigeria", "NI": "Nicaragua",
	"NL": "Netherlands", "NO": "Norway", "NP": "Nepal", "NR": "Nauru", "NU": "Niue", "NZ": "New Zealand",
	"OM": "Oman",
	"PA": "Panama", "PE": "Peru", "PF": "French Polynesia", "PG": "Papua New Guinea", "PH": "Philippines",
	"PK": "Pakistan", "PL": "Poland", "PM": "Saint Pierre and Miquelon", "PN": "Pitcairn Islands", "PR": "Puerto Rico",
	"PS": "Palestine", "PT": "Portugal", "PW": "Palau", "PY": "Paraguay",
	"QA": "Qatar",
	"RE": "Réunion", "RO": "Romania", "RS": "Serbia", "RU": "Russia", "RW": "Rwanda",
	"SA": "Saudi Arabia", "SB": "Solomon Islands", "SC": "Seychelles", "SD": "Sudan", "SE": "Sweden", "SG": "Singapore",
	"SH": "Saint Helena", "SI": "Slovenia", "SJ": "Svalbard and Jan Mayen", "SK": "Slovakia", "SL": "Sierra Leone",
	"SM": "San Marino", "SN": "Senegal", "SO": "Somalia", "SR": "Suriname", "SS": "South Sudan",
	"ST": "São Tomé and Príncipe", "SV": "El Salvador", "SX": "Sint Maarten", "SY": "Syria", "SZ": "Eswatini",
	"TC": "Turks and Caicos Islands", "TD": "Chad", "TF": "French Southern Territories", "TG": "Togo", "TH": "Thailand",
	"TJ": "Tajikistan", "TK": "Tokelau", "TL": "Timor-Leste", "TM": "Turkmenistan", "TN": "Tunisia", "TO": "Tonga",
	"TR": "Turkey", "TT": "Trinidad and Tobago", "TV": "Tuvalu", "TW": "Taiwan", "TZ": "Tanzania",
	"UA": "Ukraine", "UG": "Uganda", "UM": "United States Minor Outlying Islands", "US": "United States",
	"UY": "Uruguay", "UZ": "Uzbekistan",
	"VA": "Vatican City", "VC": "Saint Vincent and the Grenadines", "VE": "Venezuela", "VG": "British Virgin Islands",
	"VI": "United States Virgin Islands", "VN": "Vietnam", "VU": "Vanuatu",
	"WF": "Wallis and Futuna", "WS": "Samoa",
	"YE": "Yemen", "YT": "Mayotte",
	"ZA": "South Africa", "ZM": "Zambia", "ZW": "Zimbabwe",
}

# Names in the language of the box, checked by hand (i18n.country_name uses them before the image's translation).
# OpenATV for example translates only about half of the names into Dutch (the list showed "Russia", "United States"
# and "Palestine" between the Dutch names), and some wrongly ("El Savador", "Zwitzerland", the Solomon Islands as
# "Kaaiman Eilanden" next to the Cayman Islands). Only names that differ from the English one: a country of the list's
# language that is not in it has its English name.
OWN_NAMES = {
	"nl": {
		"AE": "Verenigde Arabische Emiraten", "AG": "Antigua en Barbuda", "AL": "Albanië", "AM": "Armenië",
		"AR": "Argentinië", "AS": "Amerikaans-Samoa", "AT": "Oostenrijk", "AU": "Australië", "AX": "Åland",
		"AZ": "Azerbeidzjan", "BA": "Bosnië en Herzegovina", "BE": "België", "BG": "Bulgarije", "BH": "Bahrein",
		"BL": "Saint-Barthélemy", "BQ": "Caribisch Nederland", "BR": "Brazilië", "BS": "Bahama's", "BV": "Bouveteiland",
		"CC": "Cocoseilanden", "CF": "Centraal-Afrikaanse Republiek", "CH": "Zwitserland", "CI": "Ivoorkust",
		"CK": "Cookeilanden", "CL": "Chili", "CM": "Kameroen", "CV": "Kaapverdië", "CX": "Christmaseiland",
		"CZ": "Tsjechië", "DE": "Duitsland", "DK": "Denemarken", "DO": "Dominicaanse Republiek", "DZ": "Algerije",
		"EE": "Estland", "EG": "Egypte", "EH": "Westelijke Sahara", "ES": "Spanje", "ET": "Ethiopië",
		"FK": "Falklandeilanden", "FM": "Micronesië", "FO": "Faeröer", "FR": "Frankrijk", "GB": "Verenigd Koninkrijk",
		"GE": "Georgië", "GF": "Frans-Guyana", "GL": "Groenland", "GN": "Guinee", "GQ": "Equatoriaal-Guinea",
		"GR": "Griekenland", "GS": "Zuid-Georgia en de Zuidelijke Sandwicheilanden", "GW": "Guinee-Bissau",
		"HK": "Hongkong", "HM": "Heard en McDonaldeilanden", "HR": "Kroatië", "HT": "Haïti", "HU": "Hongarije",
		"ID": "Indonesië", "IE": "Ierland", "IL": "Israël", "IO": "Brits Indische Oceaanterritorium", "IQ": "Irak",
		"IS": "IJsland", "IT": "Italië", "JO": "Jordanië", "KE": "Kenia", "KG": "Kirgizië", "KH": "Cambodja",
		"KM": "Comoren", "KN": "Saint Kitts en Nevis", "KP": "Noord-Korea", "KR": "Zuid-Korea", "KW": "Koeweit",
		"KY": "Kaaimaneilanden", "KZ": "Kazachstan", "LB": "Libanon", "LT": "Litouwen", "LU": "Luxemburg",
		"LV": "Letland", "LY": "Libië", "MA": "Marokko", "MD": "Moldavië", "MF": "Saint-Martin", "MG": "Madagaskar",
		"MH": "Marshalleilanden", "MK": "Noord-Macedonië", "MN": "Mongolië", "MO": "Macau", "MP": "Noordelijke Marianen",
		"MR": "Mauritanië", "MV": "Maldiven", "MY": "Maleisië", "NA": "Namibië", "NC": "Nieuw-Caledonië",
		"NF": "Norfolk", "NL": "Nederland", "NO": "Noorwegen", "NZ": "Nieuw-Zeeland", "PF": "Frans-Polynesië",
		"PG": "Papoea-Nieuw-Guinea", "PH": "Filipijnen", "PL": "Polen", "PM": "Saint-Pierre en Miquelon",
		"PN": "Pitcairneilanden", "PS": "Palestina", "RO": "Roemenië", "RS": "Servië", "RU": "Rusland",
		"SA": "Saoedi-Arabië", "SB": "Salomonseilanden", "SC": "Seychellen", "SD": "Soedan", "SE": "Zweden",
		"SH": "Sint-Helena", "SI": "Slovenië", "SJ": "Spitsbergen en Jan Mayen", "SK": "Slowakije", "SO": "Somalië",
		"SS": "Zuid-Soedan", "ST": "Sao Tomé en Principe", "SY": "Syrië", "TC": "Turks- en Caicoseilanden",
		"TD": "Tsjaad", "TF": "Franse Zuidelijke Gebieden", "TJ": "Tadzjikistan", "TL": "Oost-Timor", "TN": "Tunesië",
		"TR": "Turkije", "TT": "Trinidad en Tobago", "UA": "Oekraïne",
		"UM": "Kleine afgelegen eilanden van de Verenigde Staten", "US": "Verenigde Staten", "UZ": "Oezbekistan",
		"VA": "Vaticaanstad", "VC": "Saint Vincent en de Grenadines", "VG": "Britse Maagdeneilanden",
		"VI": "Amerikaanse Maagdeneilanden", "WF": "Wallis en Futuna", "YE": "Jemen", "ZA": "Zuid-Afrika",
	},
}


def has_own_names(languages):
	"""True when one of languages (codes such as "nl_NL", "nl") has a list in OWN_NAMES."""
	return any(language in OWN_NAMES for language in languages or ())


def own_name(english, languages):
	"""The name from OWN_NAMES of the country with this English name for the first of languages (language codes such
	as "nl_NL", "nl") that has one; None otherwise."""
	c = INDEX_ENGLISH.get(english)
	for language in languages or ():
		names = OWN_NAMES.get(language)
		if names and c in names:
			return names[c]
	return None


# Other names, as the generator meets them in the sources: other English names and the usual
# names of European countries in their own languages and in a few neighbouring ones. Compared after key().
ALIASES = {
	"NL": ("The Netherlands", "Holland", "Nederland", "Niederlande", "Pays-Bas", "Paesi Bassi", "Países Bajos",
		"Nederländerna", "Nederlandene", "Holandia"),
	"BE": ("België", "Belgique", "Belgien", "Belgio", "Bélgica", "Belgia"),
	"LU": ("Luxemburg", "Lëtzebuerg", "Luxembourg", "Lussemburgo", "Luxemburgo"),
	"DE": ("Deutschland", "Duitsland", "Allemagne", "Germania", "Alemania", "Alemanha", "Niemcy", "Tyskland", "Saksa",
		"Německo", "Nemecko", "Németország", "Njemačka", "Nemčija", "Германия", "Federal Republic of Germany"),
	"AT": ("Österreich", "Oostenrijk", "Autriche", "Austria", "Rakousko", "Rakúsko", "Ausztria", "Austrija", "Østrig",
		"Østerrike", "Österrike"),
	"CH": ("Schweiz", "Suisse", "Svizzera", "Svizra", "Zwitserland", "Suiza", "Szwajcaria", "Helvetia"),
	"LI": ("Liechtenstein",),
	"FR": ("Frankrijk", "Frankreich", "Francia", "França", "Francja", "Frankrike", "Frankrig", "Ranska"),
	"MC": ("Monaco", "Mónaco"),
	"GB": ("UK", "U.K.", "Great Britain", "Britain", "England", "Scotland", "Wales", "Northern Ireland",
		"United Kingdom of Great Britain and Northern Ireland", "Groot-Brittannië", "Verenigd Koninkrijk", "Engeland",
		"Großbritannien", "Vereinigtes Königreich", "Royaume-Uni", "Regno Unito", "Reino Unido", "Wielka Brytania",
		"Storbritannien", "Storbritannia"),
	"IE": ("Éire", "Ierland", "Irland", "Irlande", "Irlanda", "Republic of Ireland"),
	"IM": ("Isle of Man", "Ellan Vannin"),
	"ES": ("España", "Espanya", "Espainia", "Spanje", "Spanien", "Espagne", "Spagna", "Espanha", "Hiszpania", "Spania"),
	"AD": ("Andorra",),
	"PT": ("Portugal", "Portogallo", "Portugalia"),
	"GI": ("Gibraltar",),
	"IT": ("Italia", "Italië", "Italien", "Italie", "Itália", "Włochy", "Italija"),
	"SM": ("San Marino",),
	"VA": ("Vatican", "Holy See", "Città del Vaticano", "Vaticano", "Vatikan", "Vaticaanstad"),
	"MT": ("Malta",),
	"DK": ("Danmark", "Denemarken", "Dänemark", "Danemark", "Danimarca", "Dinamarca", "Dania", "Tanska"),
	"FO": ("Faroe Islands", "Føroyar", "Færøerne", "Faeroe Islands"),
	"GL": ("Kalaallit Nunaat", "Grønland", "Groenland", "Grönland"),
	"SE": ("Sverige", "Zweden", "Schweden", "Suède", "Svezia", "Suecia", "Szwecja", "Ruotsi"),
	"NO": ("Norge", "Noreg", "Noorwegen", "Norwegen", "Norvège", "Norvegia", "Noruega", "Norwegia", "Norja"),
	"FI": ("Suomi", "Finnland", "Finlande", "Finlandia", "Finlândia"),
	"AX": ("Aland", "Åland", "Ahvenanmaa"),
	"IS": ("Ísland", "IJsland", "Island", "Islande", "Islanda", "Islandia"),
	"PL": ("Polska", "Polen", "Pologne", "Polonia", "Polônia"),
	"CZ": ("Czech Republic", "Česko", "Česká republika", "Tsjechië", "Tschechien", "Tchéquie", "Czechy"),
	"SK": ("Slovensko", "Slowakije", "Slowakei", "Slovaquie", "Slovacchia", "Eslovaquia", "Słowacja"),
	"HU": ("Magyarország", "Hongarije", "Ungarn", "Hongrie", "Ungheria", "Hungría", "Węgry", "Maďarsko"),
	"SI": ("Slovenija", "Slovenië", "Slowenien", "Slovénie", "Eslovenia", "Słowenia"),
	"HR": ("Hrvatska", "Kroatië", "Kroatien", "Croatie", "Croazia", "Croacia", "Chorwacja"),
	"BA": ("Bosnia", "Bosna i Hercegovina", "Bosnië en Herzegovina", "Bosnien und Herzegowina", "Босна и Херцеговина"),
	"RS": ("Srbija", "Србија", "Servië", "Serbien", "Serbie", "Serbia"),
	"ME": ("Crna Gora", "Црна Гора", "Montenegro"),
	"MK": ("Macedonia", "Makedonija", "Severna Makedonija", "Северна Македонија", "Македонија", "Noord-Macedonië",
		"Nordmazedonien", "Republic of North Macedonia"),
	"AL": ("Shqipëria", "Shqipëri", "Albanië", "Albanien", "Albanie"),
	"GR": ("Ελλάδα", "Ελλάς", "Ellada", "Hellas", "Griekenland", "Griechenland", "Grèce", "Grecia", "Grécia", "Grecja"),
	"CY": ("Κύπρος", "Kıbrıs", "Kibris", "Cyprus", "Chypre", "Zypern", "Cipro", "Chipre"),
	"BG": ("България", "Balgariya", "Bulgarije", "Bulgarien", "Bulgarie"),
	"RO": ("România", "Roemenië", "Rumänien", "Roumanie", "Rumania", "Rumunia"),
	"MD": ("Republic of Moldova", "Republica Moldova", "Moldavië", "Moldawien", "Moldavie"),
	"UA": ("Україна", "Ukraina", "Oekraïne", "Ukraine", "Ucraina", "Ucrania"),
	"BY": ("Беларусь", "Belarus", "Wit-Rusland", "Weißrussland", "Biélorussie", "Bielorussia", "Białoruś"),
	"RU": ("Россия", "Rossiya", "Russian Federation", "Rusland", "Russland", "Russie", "Russia", "Rusia", "Rosja"),
	"LT": ("Lietuva", "Litouwen", "Litauen", "Lituanie", "Lituania", "Litwa"),
	"LV": ("Latvija", "Letland", "Lettland", "Lettonie", "Lettonia", "Letonia", "Łotwa"),
	"EE": ("Eesti", "Estland", "Estonie", "Estonia"),
	"TR": ("Türkiye", "Turkiye", "Turkije", "Türkei", "Turquie", "Turchia", "Turquía", "Turcja"),
	"GE": ("Sakartvelo", "საქართველო"),
	"AM": ("Hayastan", "Հայաստան"),
	"AZ": ("Azərbaycan", "Azerbaycan"),
	"US": ("USA", "U.S.A.", "U.S.", "America", "United States of America", "Verenigde Staten", "Vereinigte Staaten",
		"États-Unis", "Stati Uniti", "Estados Unidos"),
	"AE": ("UAE", "Emirates"),
	"CI": ("Ivory Coast",),
	"CV": ("Cabo Verde",),
	"SZ": ("Swaziland",),
	"MM": ("Burma",),
	"TL": ("East Timor",),
	"KR": ("Republic of Korea", "Korea, Republic of"),
	"KP": ("Democratic People's Republic of Korea",),
	"VN": ("Viet Nam",),
	"LA": ("Lao People's Democratic Republic",),
	"SY": ("Syrian Arab Republic",),
	"IR": ("Islamic Republic of Iran", "Iran, Islamic Republic of", "Persia"),
	"CD": ("DR Congo", "Democratic Republic of the Congo", "Congo-Kinshasa"),
	"CG": ("Republic of the Congo", "Congo-Brazzaville", "Congo"),
	"BN": ("Brunei Darussalam",),
	"PS": ("State of Palestine", "Palestine, State of"),
	"TZ": ("United Republic of Tanzania",),
	"BO": ("Plurinational State of Bolivia",),
	"VE": ("Bolivarian Republic of Venezuela",),
	"FM": ("Federated States of Micronesia",),
	"BQ": ("Bonaire", "Bonaire, Sint Eustatius and Saba"),
	"MF": ("Saint Martin (French part)",),
	"SX": ("Sint Maarten (Dutch part)",),
	"MO": ("Macau",),
	"HK": ("Hongkong",),
	"CN": ("People's Republic of China",),
	"TW": ("Taiwan, Province of China",),
	"UM": ("U.S. Outlying Islands",),
	"VI": ("U.S. Virgin Islands",),
}
# Other two-letter forms in use for a country (EU and Olympic style): only these, so a typo is not taken for a code.
OTHER_CODES = {"UK": "GB", "EL": "GR"}

# Language without a country part (rare in enigma2) -> the country where most of its speakers on these images live.
LANGUAGE_COUNTRY = {
	"nl": "NL", "fy": "NL", "de": "DE", "fr": "FR", "it": "IT", "es": "ES", "ca": "ES", "gl": "ES", "pt": "PT",
	"pl": "PL", "cs": "CZ", "sk": "SK", "hu": "HU", "sl": "SI", "hr": "HR", "sr": "RS", "bg": "BG", "ro": "RO",
	"el": "GR", "tr": "TR", "uk": "UA", "ru": "RU", "lt": "LT", "lv": "LV", "et": "EE", "fi": "FI", "sv": "SE",
	"da": "DK", "nb": "NO", "nn": "NO", "no": "NO", "is": "IS", "sq": "AL", "mk": "MK", "he": "IL", "fa": "IR",
	"th": "TH", "vi": "VN", "id": "ID",
}

# Time zones of Europe and its neighbours -> country, for boxes without /usr/share/zoneinfo/zone.tab.
TIMEZONES = {
	"Europe/Amsterdam": "NL", "Europe/Brussels": "BE", "Europe/Luxembourg": "LU", "Europe/Berlin": "DE",
	"Europe/Busingen": "DE", "Europe/Vienna": "AT", "Europe/Zurich": "CH", "Europe/Vaduz": "LI", "Europe/Paris": "FR",
	"Europe/Monaco": "MC", "Europe/London": "GB", "Europe/Dublin": "IE", "Europe/Isle_of_Man": "IM",
	"Europe/Jersey": "JE", "Europe/Guernsey": "GG", "Europe/Madrid": "ES", "Atlantic/Canary": "ES",
	"Africa/Ceuta": "ES", "Europe/Andorra": "AD", "Europe/Gibraltar": "GI", "Europe/Lisbon": "PT",
	"Atlantic/Madeira": "PT", "Atlantic/Azores": "PT", "Europe/Rome": "IT", "Europe/San_Marino": "SM",
	"Europe/Vatican": "VA", "Europe/Malta": "MT", "Europe/Copenhagen": "DK", "Atlantic/Faroe": "FO",
	"Europe/Stockholm": "SE", "Europe/Oslo": "NO", "Europe/Helsinki": "FI", "Europe/Mariehamn": "AX",
	"Atlantic/Reykjavik": "IS", "Europe/Warsaw": "PL", "Europe/Prague": "CZ", "Europe/Bratislava": "SK",
	"Europe/Budapest": "HU", "Europe/Ljubljana": "SI", "Europe/Zagreb": "HR", "Europe/Sarajevo": "BA",
	"Europe/Belgrade": "RS", "Europe/Podgorica": "ME", "Europe/Skopje": "MK", "Europe/Tirane": "AL",
	"Europe/Athens": "GR", "Europe/Sofia": "BG", "Europe/Bucharest": "RO", "Europe/Chisinau": "MD",
	"Europe/Kiev": "UA", "Europe/Kyiv": "UA", "Europe/Minsk": "BY", "Europe/Moscow": "RU", "Europe/Vilnius": "LT",
	"Europe/Riga": "LV", "Europe/Tallinn": "EE", "Europe/Nicosia": "CY", "Asia/Nicosia": "CY",
	"Europe/Istanbul": "TR", "Asia/Istanbul": "TR",
}
ZONE_TAB = ("/usr/share/zoneinfo/zone.tab",)
# Countries next to each other (land borders in Europe and around it, plus a few across a narrow sea where the
# terrestrial signal of the other side is common: DK-SE, FI-EE, FI/SE-AX). A box that takes the lists of one country
# offers these as "border area" (lists per country, docs/users/update-lists.md). Symmetric (NEIGHBOURS).
_BORDERS = """
AD-ES AD-FR AL-GR AL-ME AL-MK AL-RS AT-CH AT-CZ AT-DE AT-HU AT-IT AT-LI AT-SI AT-SK BA-HR BA-ME BA-RS BE-DE BE-FR
BE-LU BE-NL BG-GR BG-MK BG-RO BG-RS BG-TR BY-LT BY-LV BY-PL BY-RU BY-UA CH-DE CH-FR CH-IT CH-LI CZ-DE CZ-PL CZ-SK
DE-DK DE-FR DE-LU DE-NL DE-PL DK-SE EE-FI EE-LV EE-RU ES-FR ES-GI ES-PT FI-NO FI-RU FI-SE AX-FI AX-SE FR-IT FR-LU
FR-MC GB-IE GR-MK GR-TR HR-HU HR-ME HR-RS HR-SI HU-RO HU-RS HU-SI HU-SK HU-UA IT-SI IT-SM IT-VA LT-LV LT-PL LT-RU
LV-RU MD-RO MD-UA ME-RS MK-RS NO-RU NO-SE PL-RU PL-SK PL-UA RO-RS RO-UA RU-UA SK-UA RU-GE GE-TR AM-TR AM-GE AZ-GE
AZ-RU IL-JO IL-LB IL-EG IL-PS
""".split()


def _neighbours(pairs):
	out = {}
	for pair in pairs:
		a, b = pair.split("-")
		out.setdefault(a, []).append(b)
		out.setdefault(b, []).append(a)
	return {k: tuple(sorted(v)) for k, v in sorted(out.items())}


NEIGHBOURS = _neighbours(_BORDERS)
# ISO 3166-1 alpha-3, as cables.xml and terrestrial.xml name the country of a provider or region, of the countries above:
# the plugin finds the country of a tuner with it before its first update (after that the index of the lists has them).
ALPHA3 = dict(pair.split("-") for pair in """
AD-AND AL-ALB AM-ARM AT-AUT AX-ALA AZ-AZE BA-BIH BE-BEL BG-BGR BY-BLR CH-CHE CY-CYP CZ-CZE DE-DEU DK-DNK EE-EST EG-EGY
ES-ESP FI-FIN FO-FRO FR-FRA GB-GBR GE-GEO GG-GGY GI-GIB GR-GRC HR-HRV HU-HUN IE-IRL IL-ISR IM-IMN IS-ISL IT-ITA JE-JEY
JO-JOR LB-LBN LI-LIE LT-LTU LU-LUX LV-LVA MC-MCO MD-MDA ME-MNE MK-MKD MT-MLT NL-NLD NO-NOR PL-POL PS-PSE PT-PRT RO-ROU
RS-SRB RU-RUS SE-SWE SI-SVN SK-SVK SM-SMR TR-TUR UA-UKR VA-VAT
""".split())
CODE = re.compile(r"[A-Z]{2}")


def key(text):
	"""Text compared without letter case, accents, spaces and punctuation: "Côte d'Ivoire" -> "cotedivoire"."""
	text = unicodedata.normalize("NFKD", str(text or "")).replace("&", " and ")
	text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
	return "".join(c for c in text if c.isalnum())


def _index():
	out = {}
	for c, name in COUNTRIES.items():
		out[key(name)] = c
	for c, names in ALIASES.items():
		if c not in COUNTRIES:
			continue
		for name in names:
			out.setdefault(key(name), c)
	return out


INDEX = _index()
INDEX_ENGLISH = {name_: c for c, name_ in COUNTRIES.items()}


def valid(code_):
	"""True for an assigned code in capitals ("NL"); "nl", "Netherlands" or "XX" are not valid."""
	return isinstance(code_, str) and code_ in COUNTRIES


def code(text):
	"""The code of a code (any letter case), an English name or a usual own-language name; None when unknown or empty."""
	text = str(text or "").strip()
	if not text:
		return None
	if re.fullmatch(r"[A-Za-z]{2}", text):
		upper = text.upper()
		return upper if upper in COUNTRIES else OTHER_CODES.get(upper)
	return INDEX.get(key(text))


def name(code_):
	"""The English name of a code, or the code itself when unknown."""
	return COUNTRIES.get(code_, code_ or "")


def label(code_, translate=lambda text: text):
	"""What a list shows: "Netherlands (NL)", the name translated with translate."""
	return "%s (%s)" % (translate(name(code_)), code_)


def sort_key(text):
	text = unicodedata.normalize("NFKD", str(text))
	return "".join(c for c in text if not unicodedata.combining(c)).casefold()


def choices(translate=lambda text: text):
	"""[(code, "Name (CODE)")] of every country, sorted by the shown (translated) name."""
	out = [(c, label(c, translate)) for c in COUNTRIES]
	return sorted(out, key=lambda item: (sort_key(item[1]), item[0]))


def from_language(language):
	"""The country part of a language code: "nl_NL" -> "NL", "pt-BR.UTF-8" -> "BR", "de" -> "DE"; None when unknown."""
	text = str(language or "").split(".")[0].split("@")[0].replace("-", "_")
	lang, _sep, country = text.partition("_")
	if country:
		country = country.upper()
		return country if country in COUNTRIES else None
	return LANGUAGE_COUNTRY.get(lang.lower())


def timezone_countries(zone, zone_tab=ZONE_TAB):
	"""The countries of a time zone name, the first being where its city is: from zone.tab when the box has it (also in the
	zone1970.tab style, "DE,DK,NO\t...\tEurope/Berlin", and a zone on several lines), else from the built-in list; ()
	when unknown."""
	zone = str(zone or "").strip()
	if not zone:
		return ()
	for path in zone_tab:
		found = []
		try:
			with open(path, encoding="utf-8") as f:
				for line in f:
					parts = line.split("\t")
					if len(parts) >= 3 and not line.startswith("#") and parts[2].strip() == zone:
						found += [c for c in parts[0].split(",") if c in COUNTRIES and c not in found]
		except (OSError, UnicodeDecodeError):
			continue
		if found:
			return tuple(found)
	return (TIMEZONES[zone],) if zone in TIMEZONES else ()


def from_timezone(zone, zone_tab=ZONE_TAB):
	"""The country of a time zone name ("Europe/Amsterdam" -> "NL"): the first of timezone_countries, None when unknown."""
	found = timezone_countries(zone, zone_tab)
	return found[0] if found else None


def system_timezone(root=""):
	"""The time zone of the system: /etc/timezone, else where /etc/localtime points to (.../zoneinfo/Europe/Amsterdam);
	"" when unknown. Also the link when /etc/timezone names no place (Universal): older enigma2 (OpenPLi up to 7.2) sets
	only the link. box_zone of lists-common.sh does the same."""
	try:
		with open(root + "/etc/timezone", encoding="utf-8") as f:
			zone = f.readline().strip()
	except (OSError, UnicodeDecodeError):
		zone = ""
	if "/" in zone and not zone.startswith("Etc/"):
		return zone
	try:
		target = os.readlink(root + "/etc/localtime")
	except OSError:
		return zone
	return target.partition("zoneinfo/")[2] or zone


def neighbours(code_):
	"""The countries next to code_ (NEIGHBOURS), () when none are known."""
	return NEIGHBOURS.get(str(code_ or "").upper(), ())


def guess(language=None, timezone=None, zone_tab=ZONE_TAB):
	"""The country to offer when none is chosen yet. The time zone comes first: a language says little about the country
	(English, German, French or Spanish menus are used in many countries). The country part of the language ("nl_NL" ->
	"NL") only counts when the time zone tells nothing, or picks among the countries of a time zone of several countries
	(else the first of them). A language without a country part ("en", "de") is no guess. None when neither tells."""
	text = str(language or "").split(".")[0].split("@")[0].replace("-", "_")
	by_language = from_language(language) if "_" in text else None
	by_zone = timezone_countries(timezone, zone_tab)
	if by_zone:
		return by_language if by_language in by_zone else by_zone[0]
	return by_language
