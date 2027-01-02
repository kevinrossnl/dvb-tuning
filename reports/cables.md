# Cable (cables.xml)

Made 2027-01-02 08:28 UTC from main [a8fbd551](https://github.com/kevinrossnl/dvb-tuning/commit/a8fbd55100db08efe9c54ada393b67cb60c253de), run [53272274929](https://github.com/kevinrossnl/dvb-tuning/actions/runs/53272274929).

How cables.xml was made in this run: its sources, the checks and what the numbers mean.

[The list](../formats/enigma2/cables.xml) · [what changed](../CHANGES.md) · [every country](README.md#cable)

| What | Now |
|---|---|
| Providers | 234 |
| Lines | 11680 |
| Last change | 2026-12-31: 1 provider removed |
| Lines that wait to be removed | 0 |
| Sources disagree, rows on the pages | 16 |
| Not in the list, rows on the pages | 240 |
| To check, rows on the pages | 683 |

## Cable (cables.xml)

234 providers in 35 countries plus 7 lists for any country, 11680 transponders (start frequencies for a scan; enigma2 finds the rest through the network information). Sources: at-ainet, at-hiway, at-kabelplus, at-karrernet, at-kufnet, at-magenta, at-rkm, at-salzburgag, ax-alcom, be-telenet, be-telenetcompact, be-voo, be-voonamur, bg-vivacomcable, ch-breitband, ch-leucom, ch-quickline, de-barmstedt, de-burgstaedt, de-dachau, de-dittersdorf, de-engen, de-herzo, de-komro, de-mdcc, de-netcologne, de-oschatz, de-pyur, de-rftkabel, de-rkom, de-satkabel, de-servicekabel, de-telekom, de-vodafone, de-wilhelmtel, dk-aura, dk-glenten, dk-jordrup, dtv-scan-tables, ee-elisa, es-vodafonevalencia, fi-elisa, fi-kaisanet, fi-lounea, fi-mpy, fi-telia, hu-one, hu-tarr, li-dorfnetz, lt-balticum, lt-balticumregion, mc-monacotelecom, md-idc, mk-telekabel, nl-delta, nl-harderwijk, nl-kabelnoord, nl-skp, nl-skv, nl-trined, nl-ziggo, nl-ziggoinuse, pl-grodzisk, pl-intelly, pl-koba, pl-petrus, pl-play, pl-promax, pl-rtk, pl-stella, pl-telpol, pl-toya, pl-zwmedia, ro-digi, scan-lists, se-koping, si-telemach, tr-turksat, ua-maxnet. One open list is enough for a line here; lines of the same provider from several sources are voted like satellite transponders.

Scan lists of every channel of a country: 15 providers, 3895 transponders (AT-allchannelsscanlist, BE-allchannelsscanlist, BR-allchannelsscanlist, CH-allchannelsscanlist, DE-allchannelsscanlist, ES-allchannelsscanlist, FI-allchannelsscanlist, FR-allchannelsscanlist, GB-allchannelsscanlist, IE-allchannelsscanlist, IL-allchannelsscanlist, NL-allchannelsscanlist, PL-allchannelsscanlist, PT-allchannelsscanlist, RO-allchannelsscanlist). A choice to scan the whole country, no confirmation that a channel is in use: not compared with the complete official lists.

Names, countries and flags: 102 providers from curated/cables/names.json; not in curated/cables/names.json: 132 (they keep the name, country and flags of the sources; a maintainer adds them, docs/maintainers/): Austria: all possible channels (AT-allchannelsscanlist), KufNet (start frequency) (AT-kufnet), Magenta Graz (AT-magentagraz), Magenta Klagenfurt, Friesach (AT-magentaklagenfurtfriesach), Magenta Lienz (AT-magentalienz), Magenta Oberösterreich Ennstal (AT-magentaoberosterreichennstal), Magenta Oberösterreich West (AT-magentaoberosterreichwest), Magenta Tirol (AT-magentatirol), Magenta Vorarlberg (AT-magentavorarlberg), Magenta Wien (AT-magentawien), Magenta Wr. Neustadt/Baden (AT-magentawrneustadtbaden), RKM Mölltal (AT-rkmmolltal), Alcom (AX-alcom), Belgium: all possible channels (BE-allchannelsscanlist), Vivacom (start frequency) (BG-vivacom), Brazil: all possible channels (BR-allchannelsscanlist), Switzerland: all possible channels (CH-allchannelsscanlist), breitband.ch (start frequency) (CH-breitband), Leucom, Eschlikon (start frequency) (CH-leucomeschlikon), Leucom, Stafag (start frequency) (CH-leucomstafag), Germany: all possible channels (DE-allchannelsscanlist), Antennengemeinschaft Dittersdorf (DE-antennengemeinschaftdittersdorf), Dachau CityCom (DE-dachaucitycom), GAG Burgstädt Lunzenau (DE-gagburgstadtlunzenau), Herzo Media (DE-herzomedia), MDCC Magdeburg (DE-mdccmagdeburg), MDCC Magdeburg (old channel raster) (DE-mdccmagdeburgoldchannelraster), Oschatzer Wohnstätten (DE-oschatzerwohnstatten), R-KOM Deggendorf (DE-rkomdeggendorf), R-KOM Regensburg (DE-rkomregensburg), R-KOM Straubing (DE-rkomstraubing), SAT-Kabel Chemnitz-Adelsberg (DE-satkabelchemnitzadelsberg), SAT-Kabel Geithain (DE-satkabelgeithain), SAT-Kabel Niederfrohna (DE-satkabelniederfrohna), SAT-Kabel Wittgensdorf Chemnitzer Str. (DE-satkabelwittgensdorfchemnitzerstr), SAT-Kabel Wittgensdorf Herzogshöhe (DE-satkabelwittgensdorfherzogshohe), SAT-Kabel Wittgensdorf Oberdorf (DE-satkabelwittgensdorfoberdorf), SAT-Kabel Wittgensdorf Steinberg (DE-satkabelwittgensdorfsteinberg), S+K ServiceKabel (DE-skservicekabel), Stadtwerke Barmstedt (DE-stadtwerkebarmstedt), Stadtwerke Engen (DE-stadtwerkeengen), Telekom Zuhause Kabel Mitte (DE-telekomzuhausekabelmitte), Telekom Zuhause Kabel Nord (DE-telekomzuhausekabelnord), Telekom Zuhause Kabel Ost (DE-telekomzuhausekabelost), Telekom Zuhause Kabel Süd (DE-telekomzuhausekabelsud), Telekom Zuhause Kabel West (DE-telekomzuhausekabelwest), Vodafone Deutschland (DE-vodafone), wilhelm.tel (DE-wilhelmtel), AURA (start frequency) (DK-aura), Glenten (start frequency) (DK-glenten) and 82 more.

Lines a source lists twice in one provider with the same values: 2, counted once.

<details>
<summary>Show the 36 countries</summary>

| Country | Providers | Transponders |
|---|---|---|
| Austria (AT) | 23 | 478 |
| Åland Islands (AX) | 1 | 32 |
| Belgium (BE) | 6 | 826 |
| Bulgaria (BG) | 1 | 1 |
| Brazil (BR) | 2 | 115 |
| Switzerland (CH) | 14 | 394 |
| Czechia (CZ) | 2 | 44 |
| Germany (DE) | 40 | 1599 |
| Denmark (DK) | 8 | 49 |
| Estonia (EE) | 2 | 49 |
| Spain (ES) | 3 | 219 |
| Finland (FI) | 22 | 970 |
| France (FR) | 2 | 511 |
| United Kingdom (GB) | 1 | 187 |
| Croatia (HR) | 1 | 39 |
| Hungary (HU) | 3 | 22 |
| Ireland (IE) | 1 | 396 |
| Israel (IL) | 1 | 94 |
| Liechtenstein (LI) | 1 | 31 |
| Lithuania (LT) | 2 | 2 |
| Luxembourg (LU) | 1 | 16 |
| Monaco (MC) | 1 | 1 |
| Moldova (MD) | 1 | 23 |
| North Macedonia (MK) | 17 | 370 |
| Netherlands (NL) | 30 | 1173 |
| Norway (NO) | 2 | 33 |
| Poland (PL) | 25 | 494 |
| Portugal (PT) | 2 | 213 |
| Romania (RO) | 4 | 264 |
| Sweden (SE) | 3 | 46 |
| Slovenia (SI) | 1 | 1 |
| Slovakia (SK) | 1 | 29 |
| Turkey (TR) | 1 | 29 |
| Ukraine (UA) | 1 | 6 |
| Vietnam (VN) | 1 | 15 |
| any country | 7 | 2909 |

</details>

### Cable: sources disagree (16)

16 transponders, 16 values: modulation 16. The heaviest value is used. Every value with its weight and sources: `reports/cables/<country>.md`.

### Cable: maintainers' corrections (46)

curated/cables/corrections.json: corrections the maintainers made by hand, each with its reason and evidence ("add": a line as it should be, a vote of the source "maintainers' corrections" that outweighs all other sources; "remove": the matching lines are left out).

| Action | Provider | Line | Reason | Evidence | Effect |
|---|---|---|---|---|---|
| remove | NL-kabeltex | frequency 272000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 280000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 288000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 296000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 304000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 312000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 320000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 328000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 336000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 344000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 352000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 360000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 368000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 376000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 384000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 392000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 400000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 408000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 416000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 424000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 440000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 448000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 456000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 464000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 472000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 480000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 488000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 496000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 512000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 520000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 528000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 536000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 544000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 552000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 560000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 568000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 576000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 584000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 592000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 608000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 616000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 624000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 632000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 640000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 648000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |
| remove | NL-kabeltex | frequency 652000 | Kabeltex ended its television service on 1 December 2026 | https://www.kabeltex.nl/ (services ended on 1 December); https://www.texelsecourant.nl/nieuws/algemeen/337730/einde-aan-digitaal-tijdperk-kabeltex-over-maand-uit-de-lucht (30 October 2026) | no line matched |

Left out: 237 lines without enough sources (removed by the maintainers' corrections: this network is part of DELTA Midden-Holland (Gouda) (start frequency) now; removed by the maintainers' corrections: this network is part of Vodafone Deutschland now). Every line with the reason: `reports/cables/<country>.md`.

### Cable: kept for now (0)

Lines of the previous cables.xml that their sources no longer give; they stay until they have been missing on 3 different days in a row (REMOVE_AFTER_DAYS).

None.

### Cable: services (0 providers)

No receiver scan with the opt-in for cable reported services of a provider in this run (services of receivers alone need receivers of 2 accounts).

### Cable: one file per source

| File | Providers | Transponders | Source | Licence |
|---|---|---|---|---|
| [sources/cables/at-ainet.xml](../sources/cables/at-ainet.xml) | 1 | 51 | [AiNet, Kabel-TV Frequenzliste (PDF)](https://www.ainet.at/download), feed cables/at-ainet.json of the workflow cables-terrestrial-sources | no terms of use stated (© AiNet); only facts are taken; Source: AiNet |
| [sources/cables/at-hiway.xml](../sources/cables/at-hiway.xml) | 1 | 22 | [HiWay, Kabel TV Digital Programme (PDF)](https://www.hiway.at/programmlisten.html), feed cables/at-hiway.json of the workflow cables-terrestrial-sources | the imprint calls the content free to use ("frei nutzbar"), without a licence; only facts are taken; Source: HiWay (Stadtwerke Kapfenberg) |
| [sources/cables/at-kabelplus.xml](../sources/cables/at-kabelplus.xml) | 1 | 23 | [kabelplus, Programmliste TV-Programme digital (PDF)](https://www.kabelplus.at/kabelplus/media/Drucksorten/Programmlisten/Programme-digital_Sendeplatz.pdf), feed cables/at-kabelplus.json of the workflow cables-terrestrial-sources | no licence stated (© kabelplus GmbH); only facts are taken; Source: kabelplus |
| [sources/cables/at-karrernet.xml](../sources/cables/at-karrernet.xml) | 1 | 27 | [KarrerNet, Digitalkabelfernsehkanäle (PDF)](https://www.karrernet.at/service/downloadmenue/kabel-tv), feed cables/at-karrernet.json of the maintainers | the imprint asks for written consent before the texts and works are reused; only facts are taken; Source: KarrerNet |
| [sources/cables/at-kufnet.xml](../sources/cables/at-kufnet.xml) | 1 | 1 | [KufNet, TV FAQs (help page): start frequency only](https://www.kufnet.at/en/faqs/tv-faqs/), feed cables/at-kufnet.json of the maintainers | no licence stated (© Stadtwerke Kufstein); only facts are taken; Source: Stadtwerke Kufstein |
| [sources/cables/at-magenta.xml](../sources/cables/at-magenta.xml) | 9 | 9 | [Magenta Telekom, TV CI+ Modul Quickguide (PDF)](https://www.magenta.at/content/dam/magenta_at/pdfs/consumer/faq/Kurzanleitung_Magenta_CI-Modul.pdf), feed cables/at-magenta.json of the workflow cables-terrestrial-sources | no licence stated (© T-Mobile Austria GmbH); only facts are taken; Source: Magenta Telekom (T-Mobile Austria GmbH) |
| [sources/cables/at-rkm.xml](../sources/cables/at-rkm.xml) | 1 | 26 | [RKM Regional Kabel-TV Mölltal, TV Programmübersicht (PDF)](https://www.rkm.at/fernsehen-radio), feed cables/at-rkm.json of the workflow cables-terrestrial-sources | no licence stated (© RKM Regional Kabel-TV Mölltal); only facts are taken; Source: RKM Regional Kabel-TV Mölltal |
| [sources/cables/at-salzburgag.xml](../sources/cables/at-salzburgag.xml) | 1 | 10 | [Salzburg AG, Senderliste (HTML)](https://www.salzburg-ag.at/internet-tv-telefon/fuer-privat/tv/senderliste.html), feed cables/at-salzburgag.json of the workflow cables-terrestrial-sources | no licence stated (© Salzburg AG); only facts are taken; Source: Salzburg AG |
| [sources/cables/ax-alcom.xml](../sources/cables/ax-alcom.xml) | 1 | 32 | [Ålcom, Kanalplatser Kabel-TV (HTML)](https://www.alcom.ax/foretag/tv/kanalplatser-kabel-tv), feed cables/ax-alcom.json of the workflow cables-terrestrial-sources | no licence stated (© Ålcom); only facts are taken; Source: Ålcom |
| [sources/cables/be-telenet.xml](../sources/cables/be-telenet.xml) | 1 | 1 | [Telenet, "Hoe stem ik de zenders af op mijn Samsung-tv?" (PDF)](https://www2.telenet.be/content/dam/www-telenet-be/klantenservice/kijken/zenderszoekensamsung.pdf), feed cables/be-telenet.json of the workflow cables-terrestrial-sources | no licence stated (© Telenet BV); only facts are taken; Source: Telenet |
| [sources/cables/be-telenetcompact.xml](../sources/cables/be-telenetcompact.xml) | 1 | 1 | [Telenet, "Compact signaal instellen op je tv" (help page): start frequency only](https://www2.telenet.be/residential/nl/klantenservice/tv-en-entertainment/installatie/compact-signaal-instellen-op-je-tv/), feed cables/be-telenetcompact.json of the maintainers | © Telenet BV; only facts are taken; Source: Telenet |
| [sources/cables/be-voo.xml](../sources/cables/be-voo.xml) | 1 | 1 | [VOO, CI+ user guide (PDF)](https://assistance.voo.be/content/dam/voo/support/documents/2201_VOO_CI+_UG_FR_NL_DE.pdf), feed cables/be-voo.json of the workflow cables-terrestrial-sources | no licence stated (© VOO SA); only facts are taken; Source: VOO |
| [sources/cables/be-voonamur.xml](../sources/cables/be-voonamur.xml) | 1 | 23 | [VOO, the frequencies near Namur in January 2020 (a post on a forum, not VOO)](https://forum.adsl-bc.org/viewtopic.php?t=91067&start=100), feed cables/be-voonamur.json of the maintainers | no rule about copying found on the forum; only facts are taken; not confirmed by VOO; Source: a member of forum.adsl-bc.org (unofficial) |
| [sources/cables/bg-vivacomcable.xml](../sources/cables/bg-vivacomcable.xml) | 1 | 1 | [Vivacom, rescan instructions for cable television (PDF): start frequency only](https://www.vivacom.bg/bg/files/21039-instrukcija-za-preskanirane.pdf), feed cables/bg-vivacomcable.json of the maintainers | no licence stated (© Vivacom); only facts are taken; Source: Vivacom |
| [sources/cables/ch-breitband.xml](../sources/cables/ch-breitband.xml) | 1 | 1 | [breitband.ch, Sendersuchlauf (help page): start frequency only](https://www.breitband.ch/sendersuchlauf), feed cables/ch-breitband.json of the maintainers | no licence stated (© ImproWare AG (breitband.ch)); only facts are taken; Source: ImproWare AG (breitband.ch) |
| [sources/cables/ch-leucom.xml](../sources/cables/ch-leucom.xml) | 2 | 2 | [Leucom, Digital-TV Suchlauf (help page): start frequencies only](https://www.leucom.ch/faqs/digital-tv/), feed cables/ch-leucom.json of the maintainers | © Leucom; only facts are taken; Source: Leucom |
| [sources/cables/ch-quickline.xml](../sources/cables/ch-quickline.xml) | 3 | 114 | [Quickline, Frequenzlisten and parameters of its partner networks (PDF)](https://www.quickline.ch/tv/frequenzlisten), feed cables/ch-quickline.json of the workflow cables-terrestrial-sources | no terms of use stated (© Quickline); only facts are taken; the symbol rate is from the lists of these networks in oe-alliance and dtv-scan-tables; Source: Quickline (symbol rate: oe-alliance and dtv-scan-tables) |
| [sources/cables/de-barmstedt.xml](../sources/cables/de-barmstedt.xml) | 1 | 30 | [Stadtwerke Barmstedt, Senderliste Digital (PDF)](https://www.stadtwerke-barmstedt.de/fileadmin/user_upload/PDF/Xitylight/Senderliste_digital.pdf), feed cables/de-barmstedt.json of the maintainers | © Stadtwerke Barmstedt; only facts are taken; Source: Stadtwerke Barmstedt |
| [sources/cables/de-burgstaedt.xml](../sources/cables/de-burgstaedt.xml) | 1 | 39 | [GAG Burgstädt, Digitalprogramme Lunzenau (PDF)](https://gag-burgstaedt.de/programm.html), feed cables/de-burgstaedt.json of the workflow cables-terrestrial-sources | imprint: downloads and copies only for personal, non-commercial use (© GAG Burgstädt); only facts are taken; Source: Großantennengemeinschaft Burgstädt |
| [sources/cables/de-dachau.xml](../sources/cables/de-dachau.xml) | 1 | 25 | [Dachau CityCom, Kabel TV-/Radio-Senderliste (PDF)](https://www.dachau-citycom.de/service-hilfe/downloadcenter), feed cables/de-dachau.json of the workflow cables-terrestrial-sources | imprint: the content of the site may not be copied or passed on for commercial purposes (© Dachau CityCom GmbH); only facts are taken; Source: Dachau CityCom GmbH |
| [sources/cables/de-dittersdorf.xml](../sources/cables/de-dittersdorf.xml) | 1 | 49 | [Antennengemeinschaft Dittersdorf, Kanalbelegungen (entered by hand)](https://www.antennengemeinschaft-dittersdorf.de/kanaele.htm), feed cables/de-dittersdorf.json of the maintainers | no terms of use stated; only facts are taken; Source: Antennengemeinschaft Dittersdorf |
| [sources/cables/de-engen.xml](../sources/cables/de-engen.xml) | 1 | 23 | [Stadtwerke Engen, Technische Programmliste (PDF)](https://www.stadtwerke-engen.de/produkte/kabelfernsehen/), feed cables/de-engen.json of the workflow cables-terrestrial-sources | imprint: the content of the site may not be copied or passed on for commercial purposes (© Stadtwerke Engen GmbH); only facts are taken; Source: Stadtwerke Engen GmbH |
| [sources/cables/de-herzo.xml](../sources/cables/de-herzo.xml) | 1 | 36 | [Herzo Media, Programmbelegung HERZOkabel (PDF)](https://www.herzomedia.de/de/leistungen/tv/programmbelegung/), feed cables/de-herzo.json of the workflow cables-terrestrial-sources | terms not read: the imprint did not answer (© Herzo Media GmbH & Co. KG); only facts are taken; Source: Herzo Media GmbH & Co. KG |
| [sources/cables/de-komro.xml](../sources/cables/de-komro.xml) | 1 | 27 | [komro, Senderliste (PDF)](https://www.komro.net/sites/default/files/downloads/komro_senderliste_rosenheim.pdf), feed cables/de-komro.json of the maintainers | © komro GmbH; only facts are taken; Source: komro GmbH |
| [sources/cables/de-mdcc.xml](../sources/cables/de-mdcc.xml) | 2 | 69 | [MDCC, TV-Programmangebot und Frequenzliste (two PDFs)](https://www.mdcc.de/privatkunden/service/hilfe/downloadcenter), feed cables/de-mdcc.json of the workflow cables-terrestrial-sources | no terms of use stated (© MDCC GmbH); only facts are taken; Source: MDCC GmbH |
| [sources/cables/de-netcologne.xml](../sources/cables/de-netcologne.xml) | 1 | 36 | [NetCologne, digitale Kanalbelegung (PDF)](https://www.netcologne.de/cms/api/fileadmin/user_upload/privatkunden/pdf/programmbelegungen-senderlisten/digitale-kanalbelegung.pdf), feed cables/de-netcologne.json of the workflow cables-terrestrial-sources | no licence stated (© NetCologne GmbH); only facts are taken; the symbol rate is from the list of this network in oe-alliance; Source: NetCologne (symbol rate: oe-alliance) |
| [sources/cables/de-oschatz.xml](../sources/cables/de-oschatz.xml) | 1 | 37 | [Oschatzer Wohnstätten, Kabelfernsehanlage Oschatz (PDF)](https://www.oschatz-wohnen.de/service/kabelfernsehen), feed cables/de-oschatz.json of the maintainers | © Oschatzer Wohnstätten GmbH; only facts are taken; Source: Oschatzer Wohnstätten GmbH |
| [sources/cables/de-pyur.xml](../sources/cables/de-pyur.xml) | 1 | 35 | [PŸUR, Frequenzliste Backbone (PDF)](https://www.pyur.com/privat/fernsehen/senderliste), feed cables/de-pyur.json of the workflow cables-terrestrial-sources | no licence stated (© Tele Columbus AG); only facts are taken; Source: PŸUR (Tele Columbus AG) |
| [sources/cables/de-rftkabel.xml](../sources/cables/de-rftkabel.xml) | 1 | 32 | [RFT kabel, Senderliste (PDF)](https://www.rftkabel.de/files/content/Downloads%20NEU/Senderliste/Senderliste-BRB.pdf), feed cables/de-rftkabel.json of the workflow cables-terrestrial-sources | no licence stated (© RFT Kabel Brandenburg GmbH); only facts are taken; Source: RFT Kabel Brandenburg GmbH |
| [sources/cables/de-rkom.xml](../sources/cables/de-rkom.xml) | 3 | 120 | [R-KOM, Kanalbelegungsplan KabelTV of three areas (PDF)](https://www.r-kom.de/downloads), feed cables/de-rkom.json of the maintainers | © R-KOM; only facts are taken; Source: R-KOM |
| [sources/cables/de-satkabel.xml](../sources/cables/de-satkabel.xml) | 7 | 256 | [SAT-Kabel, Kanalbelegungen of seven places (PDF)](https://sat-kabel.de/support/kanalbelegungen/), feed cables/de-satkabel.json of the workflow cables-terrestrial-sources | imprint: copies only for personal, non-commercial use, other use of its works with written consent (© SAT-Kabel); only facts are taken; Source: SAT-Kabel |
| [sources/cables/de-servicekabel.xml](../sources/cables/de-servicekabel.xml) | 1 | 38 | [S+K ServiceKabel, Digitales TV-Angebot (PDF)](https://www.servicekabel.de/service), feed cables/de-servicekabel.json of the workflow cables-terrestrial-sources | imprint: no use of its texts and graphics in other publications without consent (© S+K ServiceKabel GmbH); only facts are taken; Source: S+K ServiceKabel GmbH |
| [sources/cables/de-telekom.xml](../sources/cables/de-telekom.xml) | 5 | 232 | [Telekom Zuhause Kabel, Programmübersicht of five regions (PDF)](https://ebs01.telekom.de/resout/senderlisten/), feed cables/de-telekom.json of the workflow cables-terrestrial-sources | no terms of use stated (© Telekom Deutschland GmbH); only facts are taken; the symbol rate of four regions is from the list of the fifth, West; Source: Telekom Deutschland GmbH |
| [sources/cables/de-vodafone.xml](../sources/cables/de-vodafone.xml) | 1 | 27 | [Vodafone-Kabel-Helpdesk (volunteers, not Vodafone), DVB-C after the change of 2025/2026](https://helpdesk.vodafonekabelforum.de/wiki/DVB-C/2026_%28nach_der_Umbelegung%29), feed cables/de-vodafone.json of the maintainers | imprint: texts and pictures of the authors may only be used with their consent; only facts are taken; the symbol rate is from the pages per town of the same site; Source: Vodafone-Kabel-Helpdesk (unofficial) |
| [sources/cables/de-wilhelmtel.xml](../sources/cables/de-wilhelmtel.xml) | 1 | 48 | [wilhelm.tel, Digitale TV-Senderliste mit Frequenzen (PDF)](https://www.wilhelm-tel.de/fileadmin/user_upload/Documents/Fernsehen/Digitale_Senderliste_mit_Frequenzen.pdf), feed cables/de-wilhelmtel.json of the workflow cables-terrestrial-sources | no licence stated (© wilhelm.tel GmbH); only facts are taken; Source: wilhelm.tel |
| [sources/cables/dk-aura.xml](../sources/cables/dk-aura.xml) | 1 | 1 | [AURA, Kabel-TV (help page): start frequency only](https://www.aura.dk/viden/tv-streaming/kabel-tv/), feed cables/dk-aura.json of the maintainers | no licence stated (© AURA); only facts are taken; Source: AURA |
| [sources/cables/dk-glenten.xml](../sources/cables/dk-glenten.xml) | 1 | 1 | [Glenten, Kanalsøgning på TV (help page): start frequency only](https://glenten.dk/om-glenten/guides/kanalsoegning-paa-tv-trin-for-trin-til-samsung-lg-m-fl/), feed cables/dk-glenten.json of the maintainers | no licence stated (© Glenten); only facts are taken; Source: Glenten |
| [sources/cables/dk-jordrup.xml](../sources/cables/dk-jordrup.xml) | 1 | 1 | [Jordrup Antenneforening (page of the association): start frequency only](https://jordrup.dk/jordrup-antenneforening/), feed cables/dk-jordrup.json of the maintainers | no licence stated (© Jordrup Antenneforening); only facts are taken; Source: Jordrup Antenneforening |
| [sources/cables/dtv-scan-tables.xml](../sources/cables/dtv-scan-tables.xml) | 94 | 1855 | [tvheadend/dtv-scan-tables](https://github.com/tvheadend/dtv-scan-tables) (branch tvheadend), dvb-c/: one file per provider or region | GPL-2.0, the licence of that repository |
| [sources/cables/ee-elisa.xml](../sources/cables/ee-elisa.xml) | 1 | 22 | [Elisa, Klassik kaabliga teenuse lisainfo (HTML)](https://www.elisa.ee/et/abi/abikeskus/televisioon/vanemad-tv-teenused/klassik/klassik-kaabliga-teenuse-lisainfo), feed cables/ee-elisa.json of the workflow cables-terrestrial-sources | no licence stated (© Elisa Eesti AS); only facts are taken; Source: Elisa Eesti |
| [sources/cables/es-vodafonevalencia.xml](../sources/cables/es-vodafonevalencia.xml) | 1 | 17 | [Vodafone Spain, a scan in Burjassot near Valencia, August 2026 (a post on a forum, not Vodafone)](https://bandaancha.eu/foros/listado-frecuencias-canales-vodafone-tv-1760853), feed cables/es-vodafonevalencia.json of the maintainers | the legal notice of the forum has no rule about copying facts; only facts are taken; not confirmed by Vodafone; Source: a member of bandaancha.eu (unofficial) |
| [sources/cables/fi-elisa.xml](../sources/cables/fi-elisa.xml) | 1 | 32 | [Elisa, Kaapeli-TV:n verkkomääritykset (HTML)](https://elisa.fi/asiakaspalvelu/tv-palvelut/verkkomaaritykset/), feed cables/fi-elisa.json of the workflow cables-terrestrial-sources | no licence stated (© Elisa Oyj); only facts are taken; Source: Elisa Oyj |
| [sources/cables/fi-kaisanet.xml](../sources/cables/fi-kaisanet.xml) | 1 | 31 | [Kaisanet, Kaapeli-TV kanavat (PDF)](https://www.kaisanet.fi/tv-viihde/kaapeli-tv/), feed cables/fi-kaisanet.json of the maintainers | © Kaisanet Oy; only facts are taken; the symbol rate is not from Kaisanet but from a post on darkball.net (10 December 2020), not confirmed by Kaisanet; Source: Kaisanet (symbol rate: darkball.net, not confirmed by Kaisanet) |
| [sources/cables/fi-lounea.xml](../sources/cables/fi-lounea.xml) | 8 | 291 | [Lounea, Kanavaniput & taajuudet Kaapeli-TV (PDF)](https://lounea.fi/fi/tuki-ja-ohjeet/palveluiden-kayttoohjeet-vikatilanteet/lounean-kaapeli-tvn-tekniset-tiedot-ja-alueelliset-sisallot/), feed cables/fi-lounea.json of the workflow cables-terrestrial-sources | no licence stated (© Lounea Oy); only facts are taken; Source: Lounea |
| [sources/cables/fi-mpy.xml](../sources/cables/fi-mpy.xml) | 1 | 36 | [MPY, kanavaniput ja taajuudet (PDF)](https://mpy.fi/wp-content/uploads/2022/09/mpy_ktv_kanavaniput_taajuudet_uusin.pdf), feed cables/fi-mpy.json of the maintainers | no terms for the content found; only facts are taken; Source: MPY |
| [sources/cables/fi-telia.xml](../sources/cables/fi-telia.xml) | 1 | 22 | [Telia, kaapeli-tv:n kanavapaikat ja -taajuudet (HTML)](https://www.telia.fi/asiakastuki/tv-ja-viihde/kanavapaikat), feed cables/fi-telia.json of the workflow cables-terrestrial-sources | no licence stated (© Telia Finland Oyj); only facts are taken; Source: Telia Finland |
| [sources/cables/hu-one.xml](../sources/cables/hu-one.xml) | 1 | 1 | [One, guide of the Mediacard (PDF): start frequency only](https://multimedia.one.hu/pdf/one/beuzemeles/tv/One-VF-MEDIACARD-hasznalati-utmutato-65x100-Online.pdf), feed cables/hu-one.json of the maintainers | © One Magyarország; only facts are taken; Source: One Magyarország |
| [sources/cables/hu-tarr.xml](../sources/cables/hu-tarr.xml) | 1 | 1 | [Tarr, Újrahangolás (HTML)](https://www.tarr.hu/lakossagi/ujrahangolas), feed cables/hu-tarr.json of the workflow cables-terrestrial-sources | no licence stated (© TARR Kft.); only facts are taken; Source: Tarr |
| [sources/cables/li-dorfnetz.xml](../sources/cables/li-dorfnetz.xml) | 1 | 31 | [Dorfnetz (TV-COM AG), TV-Senderliste mit Frequenzen (PDF)](https://dorfnetz.li/downloads/), feed cables/li-dorfnetz.json of the workflow cables-terrestrial-sources | no licence stated (© TV-COM AG); only facts are taken; Source: Dorfnetz (TV-COM AG) |
| [sources/cables/lt-balticum.xml](../sources/cables/lt-balticum.xml) | 1 | 1 | [Balticum TV, tuning of digital television in the city (PDF): start frequency only](https://www.balticum.lt/file/manual/Failai/skaitmenines-tv-derinimas-mieste.pdf), feed cables/lt-balticum.json of the maintainers | no licence stated (© Balticum TV); only facts are taken; Source: Balticum TV |
| [sources/cables/lt-balticumregion.xml](../sources/cables/lt-balticumregion.xml) | 1 | 1 | [Balticum TV, tuning of digital television outside the city (PDF): start frequency only](https://www.balticum.lt/file/manual/Failai/skaitmenines-tc-derinimas-uzmiestyje.pdf), feed cables/lt-balticumregion.json of the maintainers | no licence stated (© Balticum TV); only facts are taken; Source: Balticum TV |
| [sources/cables/mc-monacotelecom.xml](../sources/cables/mc-monacotelecom.xml) | 1 | 1 | [Monaco Telecom, universal television service (help page): start frequency only](https://monaco-telecom.mc/en/support-mt/television-support/the-universal-television-service-support/), feed cables/mc-monacotelecom.json of the maintainers | no licence stated (© Monaco Telecom); only facts are taken; Source: Monaco Telecom |
| [sources/cables/md-idc.xml](../sources/cables/md-idc.xml) | 1 | 23 | [IDC (Interdnestrcom), steps for migrating (PDF)](https://idc.md/support/tv/instructions), feed cables/md-idc.json of the maintainers | no terms for the content found (© IDC, all rights reserved); only facts are taken; Source: IDC (idc.md) |
| [sources/cables/mk-telekabel.xml](../sources/cables/mk-telekabel.xml) | 17 | 303 | [Telekabel, frequencies per town and premium channels (HTML)](https://telekabel.com.mk/frekvencii-po-gradovi/), feed cables/mk-telekabel.json of the workflow cables-terrestrial-sources | no licence stated (© Telekabel DOOEL); only facts are taken; Source: Telekabel |
| [sources/cables/nl-delta.xml](../sources/cables/nl-delta.xml) | 21 | 21 | [DELTA, Frequenties en netwerkwaarden (help page): start frequencies only](https://www.delta.nl/klantenservice/televisie/frequenties-en-netwerkwaarden/), feed cables/nl-delta.json of the maintainers | disclaimer: no copying, and no storing in a database, without consent (© DELTA); only facts are taken; Source: DELTA |
| [sources/cables/nl-harderwijk.xml](../sources/cables/nl-harderwijk.xml) | 1 | 1 | [CAI Harderwijk, Veelgestelde vragen (help page): start frequency only](https://www.caiharderwijk.nl/ons-cai-netwerk/veelgestelde-vragen/), feed cables/nl-harderwijk.json of the maintainers | terms of the site not read (© CAI Harderwijk); only facts are taken; Source: CAI Harderwijk |
| [sources/cables/nl-kabelnoord.xml](../sources/cables/nl-kabelnoord.xml) | 1 | 1 | [Kabelnoord, Netwerkcode 9100 (news page): start frequency only](https://www.kabelnoord.nl/nieuws/algemeen/netwerkcode-9100), feed cables/nl-kabelnoord.json of the maintainers | disclaimer: no copying of any part of the site without consent (© Kabelnoord); only facts are taken; Source: Kabelnoord |
| [sources/cables/nl-skp.xml](../sources/cables/nl-skp.xml) | 1 | 1 | [SKP Pijnacker, Instellen televisiezenders (help page): start frequency only](https://skpnet.nl/support/instellen-televisiezenders-digitale-televisie/), feed cables/nl-skp.json of the maintainers | disclaimer of the site not read (© SKP); only facts are taken; Source: SKP |
| [sources/cables/nl-skv.xml](../sources/cables/nl-skv.xml) | 1 | 1 | [SKV, Zenderlijst 2026 (PDF): start frequency only](https://www.skv.nl/zenderlijst/Zenderlijst_Basis+Plus%202026.pdf), feed cables/nl-skv.json of the maintainers | no terms in the document (© SKV); only facts are taken; Source: SKV |
| [sources/cables/nl-trined.xml](../sources/cables/nl-trined.xml) | 1 | 1 | [TriNed, Instellingen (help page): start frequency only](https://trined.nl/particulier/instellingen/), feed cables/nl-trined.json of the maintainers | terms of the site not read (© TriNed); only facts are taken; Source: TriNed |
| [sources/cables/nl-ziggo.xml](../sources/cables/nl-ziggo.xml) | 1 | 1 | [Ziggo, Frequentiewijziging (help page, the settings when the TV asks)](https://www.ziggo.nl/klantenservice/televisie-radio/frequentiewijziging), feed cables/nl-ziggo.json of the maintainers | no licence stated (© VodafoneZiggo); only facts are taken; Source: Ziggo |
| [sources/cables/nl-ziggoinuse.xml](../sources/cables/nl-ziggoinuse.xml) | 1 | 28 | [Ziggo, the frequencies in use in July 2025 (a post on a forum, not Ziggo)](https://www.providerforum.nl/topics/ziggo-zenderaanbod-technische-wijzigingen.90406/page-87), feed cables/nl-ziggoinuse.json of the maintainers | terms of the forum not read; only facts are taken; not confirmed by Ziggo; Source: a member of providerforum.nl (unofficial) |
| [sources/cables/pl-grodzisk.xml](../sources/cables/pl-grodzisk.xml) | 1 | 16 | [Grodziska Spółdzielnia Mieszkaniowa, Telewizja kablowa GSM (HTML)](https://gsm-grodzisk.pl/strona/telewizja-kablowa-gsm/), feed cables/pl-grodzisk.json of the workflow cables-terrestrial-sources | no terms of use on the page (© Grodziska Spółdzielnia Mieszkaniowa); only facts are taken; Source: Grodziska Spółdzielnia Mieszkaniowa |
| [sources/cables/pl-intelly.xml](../sources/cables/pl-intelly.xml) | 1 | 1 | [Intelly, technical support for television (help page): start frequency only](https://www.arkusnet.pl/pomoc/telewizja/wsparcie-techniczne-3), feed cables/pl-intelly.json of the maintainers | no licence stated (© intelly.pl); only facts are taken; Source: Intelly |
| [sources/cables/pl-koba.xml](../sources/cables/pl-koba.xml) | 1 | 1 | [Koba, advice for DVB-C (help page): start frequency only](https://www.koba.pl/porady/), feed cables/pl-koba.json of the maintainers | no licence stated (© KOBA Sp. z o.o.); only facts are taken; Source: Koba |
| [sources/cables/pl-petrus.xml](../sources/cables/pl-petrus.xml) | 1 | 1 | [Petrus, tuning with a CAM module (help page): start frequency only](https://petrus.pl/strona/pomoc-cam/), feed cables/pl-petrus.json of the maintainers | no licence stated (© Petrus); only facts are taken; Source: Petrus |
| [sources/cables/pl-play.xml](../sources/cables/pl-play.xml) | 14 | 14 | [Play, Moduł CI+ 4K (help page): start frequencies only](https://www.play.pl/pomoc/aum/telewizja/modul-ci-plus-4k), feed cables/pl-play.json of the workflow cables-terrestrial-sources | no licence stated (© P4 Sp. z o.o.); only facts are taken; the symbol rate and modulation are not on the page but in the manual of the same module of 2024-07-01; Source: Play (P4 Sp. z o.o.) |
| [sources/cables/pl-promax.xml](../sources/cables/pl-promax.xml) | 1 | 1 | [Promax, examples of scanning (PDF): start frequency only](https://www.promax.media.pl/wp-content/uploads/2020/11/Przyklady_skanowania_pasma.pdf), feed cables/pl-promax.json of the maintainers | no licence stated (© Promax); only facts are taken; Source: Promax |
| [sources/cables/pl-rtk.xml](../sources/cables/pl-rtk.xml) | 1 | 1 | [RTK Nowy Sącz, change of the frequencies (page): start frequency only](https://rtk.pl/wsparcie-techniczne/zmiana-czestotliwosci/), feed cables/pl-rtk.json of the maintainers | no licence stated (© RTK Nowy Sącz); only facts are taken; Source: RTK Nowy Sącz |
| [sources/cables/pl-stella.xml](../sources/cables/pl-stella.xml) | 1 | 49 | [Stella, Wykaz kanałów cyfrowych (PDF)](https://www.stella.net.pl/files/wykaz-programow-telewizyjnych-i-radiowych-dtv.pdf), feed cables/pl-stella.json of the workflow cables-terrestrial-sources | no licence stated in the document (© Stella); only facts are taken; Source: Stella |
| [sources/cables/pl-telpol.xml](../sources/cables/pl-telpol.xml) | 1 | 1 | [Telpol, change of the frequency of some channels (page): start frequency only](https://telpol.net.pl/strefa-abonenta/1438-zmiana-czestotliwosci-nadawania-niektorych-kanalow), feed cables/pl-telpol.json of the maintainers | no licence stated (© Telpol); only facts are taken; Source: Telpol |
| [sources/cables/pl-toya.xml](../sources/cables/pl-toya.xml) | 1 | 1 | [Toya, instructions for the CI+ module (PDF): start frequency only](https://toya.net.pl/dokumenty/pobierz/instrukcja-modulu-cam-toya-ci), feed cables/pl-toya.json of the maintainers | no licence stated (© Toya); only facts are taken; Source: Toya |
| [sources/cables/pl-zwmedia.xml](../sources/cables/pl-zwmedia.xml) | 1 | 32 | [ZW Media, Wymogi techniczne telewizji cyfrowej (DOCX)](https://zwmedia.pl/dokumenty/), feed cables/pl-zwmedia.json of the workflow cables-terrestrial-sources | no licence stated (© ZW Media); the site asks to name ZW Media, Zduńska Wola; only facts are taken; Source: ZW Media, Zduńska Wola |
| [sources/cables/ro-digi.xml](../sources/cables/ro-digi.xml) | 1 | 1 | [Digi, guide for scanning (PDF): start frequency only](https://www.digi.ro/grila), feed cables/ro-digi.json of the maintainers | © Digi Romania S.A.; only facts are taken; Source: Digi Romania |
| [sources/cables/scan-lists.xml](../sources/cables/scan-lists.xml) | 25 | 7916 | [curated/dvb-c/scan-lists.json](https://github.com/kevinrossnl/dvb-tuning/blob/main/curated/dvb-c/scan-lists.json): every channel that is possible, by calculation | GPL-2.0-or-later, the licence of this project |
| [sources/cables/se-koping.xml](../sources/cables/se-koping.xml) | 1 | 1 | [Köpings Kabel-TV, TV (help page): start frequency only](https://koping.net/tv/), feed cables/se-koping.json of the maintainers | no licence stated (© Köpings Kabel-TV); only facts are taken; Source: Köpings Kabel-TV |
| [sources/cables/si-telemach.xml](../sources/cables/si-telemach.xml) | 1 | 1 | [Telemach, guide of the D3 module (PDF): start frequency only](https://telemach.si/wp-content/uploads/2020/08/D3cam-navodila.pdf), feed cables/si-telemach.json of the maintainers | © Telemach; only facts are taken; Source: Telemach |
| [sources/cables/tr-turksat.xml](../sources/cables/tr-turksat.xml) | 1 | 29 | [Türksat KabloTV, Frekans Listesi (HTML)](https://www.turksatkablo.com.tr/Frekans-Listesi), feed cables/tr-turksat.json of the workflow cables-terrestrial-sources | no terms for the list found (© Türksat); only facts are taken; the symbol rate is not from Türksat but from the newspaper Posta (24 January 2018), not confirmed by Türksat; Source: Türksat KabloTV (symbol rate: Posta, not confirmed by Türksat) |
| [sources/cables/ua-maxnet.xml](../sources/cables/ua-maxnet.xml) | 1 | 6 | [Maxnet, Digital television DVB-C (HTML)](https://maxnet.ua/en/b2c/tsifrovoye-tv/), feed cables/ua-maxnet.json of the workflow cables-terrestrial-sources | no licence stated (© LLC MAXNET); only facts are taken; Source: Maxnet |


### Cable: age of the lists

The year in which the content of the providers last changed at the newest of their sources that has a date. It is never the day we read it. "Not known": no source says when, or it changed after the dates were last looked up. "Worked out": a list of every channel, made by this project.

| Last changed | Providers |
|---|---:|
| 2026 | 40 |
| 2022 | 1 |
| 2020 | 1 |
| 2019 | 9 |
| 2018 | 2 |
| 2017 | 2 |
| 2016 | 2 |
| 2015 | 2 |
| 2013 | 8 |
| 2011 | 5 |
| 2010 | 2 |
| 2009 | 5 |
| 2008 | 6 |
| 2007 | 3 |
| 2006 | 1 |
| 2005 | 4 |
| 2004 | 5 |
| worked out | 22 |
| not known | 114 |

Old providers: 49, marked on the page of their country. Every source we name for them is more than 3 years without a change. Lists of every channel do not count.

### Cable: complete official lists (0)

A feed of an official list that covers every multiplex of its country (set per source) makes the lines that only the open lists (dtv-scan-tables) give in the regions it lists unconfirmed, when it voted in this run, was read at most 45 days ago (COMPLETE_FEED_MAX_AGE_DAYS), passes the guard against its baseline and is no list of one channel per site (unless its module declares fewer multiplexes in its country). They are left out of this run's result; a line of the previous file stays until it has been missing on REMOVE_AFTER_DAYS different days in a row ("kept for now" above). Regions the list does not know are not touched.

| Feed | Country | State | Read | Regions it lists | Lines unconfirmed |
|---|---|---|---|---|---|
| at-magenta | AT | not complete | 2026-12-28 | 9 | 0 |
| be-telenet | BE | not complete | 2026-12-28 | 1 | 0 |
| be-voo | BE | not complete | 2026-12-28 | 1 | 0 |
| fi-lounea | FI | not complete | 2026-12-28 | 8 | 0 |
| fi-telia | FI | not complete | 2026-12-28 | 1 | 0 |
| mk-telekabel | MK | not complete | 2026-12-28 | 17 | 0 |
| li-dorfnetz | LI | not complete | 2026-12-28 | 1 | 0 |
| nl-ziggo | NL | not complete | 2026-12-28 | 1 | 0 |
| at-ainet | AT | not complete | 2026-12-28 | 1 | 0 |
| at-hiway | AT | not complete | 2026-12-28 | 1 | 0 |
| at-kabelplus | AT | not complete | 2026-12-26 | 1 | 0 |
| at-karrernet | AT | not complete | 2026-12-28 | 1 | 0 |
| at-kufnet | AT | not complete | 2026-12-23 | 1 | 0 |
| at-rkm | AT | not complete | 2026-12-26 | 1 | 0 |
| at-salzburgag | AT | not complete | 2026-12-26 | 1 | 0 |
| ax-alcom | AX | not complete | 2026-12-26 | 1 | 0 |
| be-telenetcompact | BE | not complete | 2026-12-26 | 1 | 0 |
| be-voonamur | BE | not complete | 2026-12-29 | 1 | 0 |
| bg-vivacomcable | BG | not complete | 2026-12-23 | 1 | 0 |
| ch-breitband | CH | not complete | 2026-12-23 | 1 | 0 |
| ch-leucom | CH | not complete | 2026-12-26 | 2 | 0 |
| ch-quickline | CH | not complete | 2026-12-26 | 3 | 0 |
| de-barmstedt | DE | not complete | 2026-12-26 | 1 | 0 |
| de-burgstaedt | DE | not complete | 2026-12-28 | 1 | 0 |
| de-dachau | DE | not complete | 2026-12-26 | 1 | 0 |
| de-dittersdorf | DE | not complete | 2026-12-23 | 1 | 0 |
| de-engen | DE | not complete | 2026-12-26 | 1 | 0 |
| de-herzo | DE | not complete | 2026-12-28 | 1 | 0 |
| de-komro | DE | not complete | 2026-12-26 | 1 | 0 |
| de-mdcc | DE | not complete | 2026-12-26 | 2 | 0 |
| de-netcologne | DE | not complete | 2026-12-26 | 1 | 0 |
| de-oschatz | DE | not complete | 2026-12-26 | 1 | 0 |
| de-pyur | DE | not complete | 2026-12-26 | 1 | 0 |
| de-rftkabel | DE | not complete | 2026-12-26 | 1 | 0 |
| de-rkom | DE | not complete | 2026-12-26 | 3 | 0 |
| de-satkabel | DE | not complete | 2026-12-28 | 7 | 0 |
| de-servicekabel | DE | not complete | 2026-12-28 | 1 | 0 |
| de-telekom | DE | not complete | 2026-12-28 | 5 | 0 |
| de-vodafone | DE | not complete | 2026-12-28 | 1 | 0 |
| de-wilhelmtel | DE | not complete | 2026-12-26 | 1 | 0 |
| dk-aura | DK | not complete | 2026-12-23 | 1 | 0 |
| dk-glenten | DK | not complete | 2026-12-23 | 1 | 0 |
| dk-jordrup | DK | not complete | 2026-12-23 | 1 | 0 |
| ee-elisa | EE | not complete | 2026-12-26 | 1 | 0 |
| es-vodafonevalencia | ES | not complete | 2026-12-29 | 1 | 0 |
| fi-elisa | FI | not complete | 2026-12-26 | 1 | 0 |
| fi-kaisanet | FI | not complete | 2026-12-26 | 1 | 0 |
| fi-mpy | FI | not complete | 2026-12-24 | 1 | 0 |
| hu-one | HU | not complete | 2026-12-26 | 1 | 0 |
| hu-tarr | HU | not complete | 2026-12-26 | 1 | 0 |
| lt-balticum | LT | not complete | 2026-12-23 | 1 | 0 |
| lt-balticumregion | LT | not complete | 2026-12-23 | 1 | 0 |
| mc-monacotelecom | MC | not complete | 2026-12-23 | 1 | 0 |
| md-idc | MD | not complete | 2026-12-24 | 1 | 0 |
| nl-delta | NL | not complete | 2026-12-29 | 21 | 0 |
| nl-harderwijk | NL | not complete | 2026-12-29 | 1 | 0 |
| nl-kabelnoord | NL | not complete | 2026-12-29 | 1 | 0 |
| nl-skp | NL | not complete | 2026-12-29 | 1 | 0 |
| nl-skv | NL | not complete | 2026-12-29 | 1 | 0 |
| nl-trined | NL | not complete | 2026-12-29 | 1 | 0 |
| nl-ziggoinuse | NL | not complete | 2026-12-29 | 1 | 0 |
| pl-grodzisk | PL | not complete | 2026-12-29 | 1 | 0 |
| pl-intelly | PL | not complete | 2026-12-29 | 1 | 0 |
| pl-koba | PL | not complete | 2026-12-29 | 1 | 0 |
| pl-petrus | PL | not complete | 2026-12-29 | 1 | 0 |
| pl-play | PL | not complete | 2026-12-29 | 14 | 0 |
| pl-promax | PL | not complete | 2026-12-29 | 1 | 0 |
| pl-rtk | PL | not complete | 2026-12-29 | 1 | 0 |
| pl-stella | PL | not complete | 2026-12-29 | 1 | 0 |
| pl-telpol | PL | not complete | 2026-12-29 | 1 | 0 |
| pl-toya | PL | not complete | 2026-12-23 | 1 | 0 |
| pl-zwmedia | PL | not complete | 2026-12-26 | 1 | 0 |
| ro-digi | RO | not complete | 2026-12-26 | 1 | 0 |
| se-koping | SE | not complete | 2026-12-23 | 1 | 0 |
| si-telemach | SI | not complete | 2026-12-26 | 1 | 0 |
| tr-turksat | TR | not complete | 2026-12-29 | 1 | 0 |
| ua-maxnet | UA | not complete | 2026-12-26 | 1 | 0 |

## Cable: not in the list of operators (62)

curated/cables/operators.json knows 137 of the 227 providers of this list; 28 were looked up and have no entry for a reason. Information only: a maintainer looks for the official page of the others (docs/sources/operators.md).

<details>
<summary>Show the 62 providers</summary>

| Provider | Name |
|---|---|
| `AT-allchannelsscanlist` | Austria: all possible channels |
| `AT-magentagraz` | Magenta Graz |
| `AT-magentaklagenfurtfriesach` | Magenta Klagenfurt, Friesach |
| `AT-magentalienz` | Magenta Lienz |
| `AT-magentaoberosterreichennstal` | Magenta Oberösterreich Ennstal |
| `AT-magentaoberosterreichwest` | Magenta Oberösterreich West |
| `AT-magentatirol` | Magenta Tirol |
| `AT-magentavorarlberg` | Magenta Vorarlberg |
| `AT-magentawien` | Magenta Wien |
| `AT-magentawrneustadtbaden` | Magenta Wr. Neustadt/Baden |
| `BE-allchannelsscanlist` | Belgium: all possible channels |
| `BR-allchannelsscanlist` | Brazil: all possible channels |
| `CH-allchannelsscanlist` | Switzerland: all possible channels |
| `DE-allchannelsscanlist` | Germany: all possible channels |
| `DE-gagburgstadtlunzenau` | GAG Burgstädt Lunzenau |
| `DE-mdccmagdeburgoldchannelraster` | MDCC Magdeburg (old channel raster) |
| `DE-satkabelchemnitzadelsberg` | SAT-Kabel Chemnitz-Adelsberg |
| `DE-satkabelgeithain` | SAT-Kabel Geithain |
| `DE-satkabelniederfrohna` | SAT-Kabel Niederfrohna |
| `DE-satkabelwittgensdorfchemnitzerstr` | SAT-Kabel Wittgensdorf Chemnitzer Str. |
| `DE-satkabelwittgensdorfherzogshohe` | SAT-Kabel Wittgensdorf Herzogshöhe |
| `DE-satkabelwittgensdorfoberdorf` | SAT-Kabel Wittgensdorf Oberdorf |
| `DE-satkabelwittgensdorfsteinberg` | SAT-Kabel Wittgensdorf Steinberg |
| `DE-telekomzuhausekabelmitte` | Telekom Zuhause Kabel Mitte |
| `DE-telekomzuhausekabelnord` | Telekom Zuhause Kabel Nord |
| `DE-telekomzuhausekabelost` | Telekom Zuhause Kabel Ost |
| `DE-telekomzuhausekabelsud` | Telekom Zuhause Kabel Süd |
| `DE-telekomzuhausekabelwest` | Telekom Zuhause Kabel West |
| `ES-allchannelsscanlist` | Spain: all possible channels |
| `FI-allchannelsscanlist` | Finland: all possible channels |
| `FI-louneaforssa` | Lounea Forssa |
| `FI-louneaharjavalta` | Lounea Harjavalta |
| `FI-louneahuittinen` | Lounea Huittinen |
| `FI-louneakaarinankeskusta` | Lounea Kaarinan keskusta |
| `FI-lounealohja` | Lounea Lohja |
| `FI-louneanokia` | Lounea Nokia |
| `FI-louneaoulainen` | Lounea Oulainen |
| `FI-louneaturenki` | Lounea Turenki |
| `FR-allchannelsscanlist` | France: all possible channels |
| `GB-allchannelsscanlist` | United Kingdom: all possible channels |
| `IE-allchannelsscanlist` | Ireland: all possible channels |
| `IL-allchannelsscanlist` | Israel: all possible channels |
| `MK-telekabelresen` | Telekabel Resen |
| `MK-telekabelvalandovo` | Telekabel Valandovo |
| `NL-allchannelsscanlist` | Netherlands: all possible channels |
| `PL-allchannelsscanlist` | Poland: all possible channels |
| `PL-playdolnoslaskie` | Play Dolnośląskie (start frequency) |
| `PL-playkujawskopomorskie` | Play Kujawsko-Pomorskie (start frequency) |
| `PL-playlodzkie` | Play Łódzkie (start frequency) |
| `PL-playlubelskie` | Play Lubelskie (start frequency) |
| `PL-playlubuskie` | Play Lubuskie (start frequency) |
| `PL-playmalopolskie` | Play Małopolskie (start frequency) |
| `PL-playmazowieckie` | Play Mazowieckie (start frequency) |
| `PL-playopolskie` | Play Opolskie (start frequency) |
| `PL-playpodkarpackie` | Play Podkarpackie (start frequency) |
| `PL-playpomorskie` | Play Pomorskie (start frequency) |
| `PL-playslaskie` | Play Śląskie (start frequency) |
| `PL-playswietokrzyskie` | Play Świętokrzyskie (start frequency) |
| `PL-playwielkopolskie` | Play Wielkopolskie (start frequency) |
| `PL-playzachodniopomorskie` | Play Zachodniopomorskie (start frequency) |
| `PT-allchannelsscanlist` | Portugal: all possible channels |
| `RO-allchannelsscanlist` | Romania: all possible channels |

</details>

<details>
<summary>Show the 28 providers without an entry for a reason</summary>

| Provider | Name | Why it has no entry |
|---|---|---|
| `AT-innsbruck` | Innsbruck | city name only: the provider cannot be told from the name |
| `AT-kabelbraunau` | Kabel Braunau | Kabel Braunau did not answer over https (connection refused); no official page to list |
| `AT-vienna` | Vienna | city name only: the provider cannot be told from the name |
| `CH-bernupccablecom` | Bern upc cablecom | UPC Cablecom is now Sunrise; Sunrise's cable support pages (channel list, channel search) answer 'page not found', and its channel list (sunrise.ch/en/internet-tv/channel-list) is for Sunrise TV (box, app), without frequencies and without a word on cable |
| `CH-oberwallisewcom` | Oberwallis ewcom | provider not found (no website under the name); possibly a Quickline partner in the Upper Valais, not proven |
| `CH-sionesr` | Sion esr | the Sion network belongs to the netplus group, but no official page with frequencies or a channel list for it was found |
| `CH-video2000` | Video2000 | provider's website does not answer over https (certificate error); no official page found |
| `CH-zuerichupccablecom` | Zuerich upc cablecom | UPC Cablecom is now Sunrise; Sunrise's cable support pages (channel list, channel search) answer 'page not found', and its channel list (sunrise.ch/en/internet-tv/channel-list) is for Sunrise TV (box, app), without frequencies and without a word on cable |
| `CZ-moravianet` | Moravianet | provider not found; no official page |
| `DE-berlin` | Berlin | city name only: several providers run cable networks in Berlin |
| `DE-brandenburghavel` | Brandenburg Havel | city name only: the provider cannot be told from the name (RFT kabel serves the town, but that is not proven for this list) |
| `DE-muenchen` | Muenchen | city name only: the provider cannot be told from the name |
| `DE-neftv` | Neftv | provider not found; its likely domain is for sale |
| `DK-aarhusantenneforening` | Aarhus Antenneforening | no official page found (the likely domains belong to other organisations) |
| `DK-copenhagenafdk` | Copenhagen AFDK | provider not identified: afdk.dk belongs to another organisation |
| `DK-odense` | Odense | city name only: the provider cannot be told from the name |
| `DK-stofa` | Stofa | Stofa is now Norlys; no Norlys page with cable frequencies or a cable channel list found (its cable TV pages give no scan settings) |
| `FI-htv` | HTV | provider not identified with certainty (possibly the former Helsinki cable company, now DNA); no official page |
| `FI-jkl` | jkl | abbreviation only (Jyväskylä?): the provider cannot be told from the name |
| `FI-joensuutikka` | Joensuu Tikka | provider not found; no official page |
| `FI-ttv` | TTV (FI) | abbreviation only: the provider cannot be told from the name |
| `FI-turku` | Turku | city name only: the provider cannot be told from the name |
| `FI-vaasaoncable` | vaasa oncable | provider not identified with certainty (an old Vaasa cable brand); no official page |
| `LU-ettelbruckace` | Ettelbruck ACE | no official page: the likely domain is parked |
| `NO-oslocanaldigital` | Oslo CanalDigital | the cable business of Canal Digital changed hands; the current provider of this list is not proven |
| `SE-comhem` | Com Hem (SWE) | Com Hem is now Tele2; no Tele2 page with cable frequencies or a full channel list found |
| `SE-gothnet` | Gothnet | no official page with frequencies or a channel list found |
| `SK-upc` | UPC | UPC Slovakia (bought by O2 Slovakia); upc.sk gives no frequencies or channel list to a script |

</details>

In `not_listed` and no longer needed there (gone, or recognised now): `AT-ggapratteln`, `AT-innline`, `AT-kabelvienna`, `AT-pircher`, `CH-cablecom`, `DE-aggrossschoenauev`, `DE-antennengemeinschaftmarbach`, `DE-antennentechnikweserems`, `DE-boschhamburg`, `DE-ewtbreitbandnetz`, `DE-faks`, `DE-jskdresden`, `DE-kabelberlin`, `DE-kabelcomrheinhessen`, `DE-kabelnetzguben`, `DE-kmsmuenchen`, `DE-lehrbaumkabeltv`, `DE-marienfeldmmduisburg`, `DE-martenstvhamburg`, `DE-netzwerksuche`, `DE-rksberlin`, `DE-wtcberlin`, `DE-wwzzug`, `FI-elmonet`, `IE-cablesurfdungarvan`, `IL-hot`, `NL-kabeltex`, `NL-kpnitnstelfortenevoverigeiptvprovidersvi`, `PL-ttv`.

In `other_keys` of a provider and no longer in this list: `AT-cablecomvorarlberg`, `AT-ktvkrems`, `AT-stadtwerkekapfenberghiway`, `AT-telesystemtirol`, `AT-tvnopp`, `AT-upckabelwien`, `BE-numericable`, `BE-voovod`, `BR-netbrasil`, `DE-hessenunitymedia`, `DE-iesy`, `DE-kabelbw`, `DE-kabelhannover`, `DE-kabelvodafonedresden`, `DE-kevagtelekomgmbhneuwiedkoblenz`, `DE-kevagtelekomgmbhwesterwaldkreis`, `DE-kksmoecklmittweida`, `DE-neuswmedianet`, `DE-nrwvodafone`, `DE-regensburgvodafone`, `DE-telecolumbusberlin`, `DE-telecolumbusplauen`, `DE-unitymedia`, `DE-vodafonekd`, `DE-vodafonemuenchen`, `DE-vodafoneold`, `DE-wtnet`, `ES-ono`, `FI-dnawelho`, `FR-numericablereffreqxxx000`, `FR-numericablereffreqxxx000alternative`, `FR-numericablereffreqxxx125`, `FR-numericablereffreqxxx250`, `FR-numericablereffreqxxx375`, `GB-virginmediaallsystems`, `GB-virginmediaexcw`, `GB-virginmediapure`, `GB-virginmediatelewest`, `IE-virginmediabruteforce`, `NL-caiway2000hendrikidoambachtenalbrandswaa`, `NL-caiway2222krimpenadijssel`, `NL-caiway224922572273366765367244`, `NL-caiway4458hilvarenbeek`, `NL-caiway4683middengouda`, `NL-caiway5636loenen`, `NL-caiway62276228maassluis`, `NL-caiway7224ijsselstein`, `NL-caiway7524stkabeltelevisiebrabantgelderl`, `NL-caiway8387test`, `NL-cogas`, `NL-deltadoorlopendkanaalraster`, `NL-rekamcaiwgouda`, `NL-ziggodoorlopendkanaalraster`, `PT-noslisbon`, `PT-nowo`, `RO-digibucharest`.

## Output check: cables.xml (0)

Errors stop the publication: a line outside 47-999 MHz.

None.

## Plausibility: cables.xml (683)

Values of a line that can not exist together by the standards (dvbgen/plausibility.py). Impossible values are errors that stop the publication; the other checks are warnings only. Every line: "Check these lines" on the page of its country in reports/cables/.

| Check | Lines |
|---|---|
| carriers of one cable network less than 6 MHz apart | 677 |
| symbol rate too wide for an 8 MHz cable channel | 6 |
