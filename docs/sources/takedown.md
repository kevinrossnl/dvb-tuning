# Removal requests (takedown)

This project combines facts, such as transponder values and names, from [many sources](attribution.md). Do you own or publish one of
them, and do you not want its data here? Then the maintainers remove it. You do not have to explain your rights in detail.

## How to ask

- **In public:** open an issue with the template [Removal request](../../../issues/new?template=removal-request.md). Say which source,
  and what should be removed: everything, or for example only the services. Please put no personal data in the issue.
- **Not in public:** use the tab **Security** of this repository > **Report a vulnerability**. Start the title with "Removal request".
  Only the maintainers see it, and they answer there.

Requests go through GitHub only. The maintainers confirm the request, remove the data and tell you what was removed and when. An urgent
request is handled the same day. For older versions see [step 5](#5-older-published-versions).

## Steps for the maintainers

Every results run builds the output again from the sources. So a source is gone once it is no longer read. Three things keep its lines for
a while: the waiting days of the output, stored copies and the published history. `tests/workflows/test_takedown.py` tests steps 1 and 2.

## 1. Stop reading the source

| Source | What to do |
|---|---|
| LyngSat, KingOfSat or `sat-si` | delete `inputs/feeds/<name>.json` on `main`, and stop delivering it |
| HansSettings | repository variable `SETTINGS_WEIGHT_OPENPLI_COMMUNITY` = `0`. To stop the download too, remove it from `scripts/satellites/fetch_settings.py` |
| dtv-scan-tables | remove its `--source` from `scripts/results/compare.sh` and its download from `scripts/results/fetch_open_sources.sh` |
| an official cable or terrestrial source | [the steps for an official source](#when-a-source-asks-to-stop-takedown), then step 2 |
| a receiver scan | add it to [`inputs/denylist.json`](../how-it-works/receiver-scans.md#blocking-someone) |
| some lines only | a `remove` [correction](../maintainers/by-hand.md#corrections) per line, with the request as `evidence` |

## 2. Run the results now, without the waiting days

1. Set the repository variable `REMOVE_AFTER_DAYS` to `1`.
2. Start the workflow `results` by hand. When the check refuses the run because many lines leave at once, start it again with *force*.
3. Look at the `results` branch. The source has no file in `sources/`, and is not in `provenance/`. `SOURCES.md` says "not read in
   this run". `CHANGES.md` lists what was removed.
4. Remove the variable, or set it back to `3`.

The `results` branch has only the newest version, so the data is no longer there.

## 3. Stored copies

| Copy | When it is gone | When it is urgent |
|---|---|---|
| downloaded files in the GitHub Actions cache (never published) | at the next download: 24 hours or 30 days | delete the entries under Actions > Caches (`open-sources-`, `positions-sources-`) |
| the `cache` branch (derived data) | at the next run of the workflow that writes it | delete the file there |
| artifacts of the runs | after 30 days at most | delete them on the page of the run |
| a feed in the git history of `main` | never by itself | see step 5 |

## 4. Answer

Answer where the request was made, with what was removed and the date. Close it when the requester agrees. Do not copy a request from a
private report into a public issue. The commit message says what was removed, without details of the requester.

## 5. Older published versions

The `history` branch, the `lists-<date>` releases and the git history of `main` still have the lines. Removing them means rewriting a
branch or deleting a release. Decide this per request: what does the requester want, how much data is it, and is it more than facts?

A published [snapshot with a DOI](../data/citable-data-set.md) can not be changed. Zenodo lets the owner delete it only in the first 30
days; later, ask that site. Say so in the answer.

## When a source asks to stop (takedown)

For an official cable, terrestrial or ATSC source. The table at the end has the module, feed and contact.

1. **Remove its module** from `dvbgen/official/parsers/`. When a module has two feeds, remove only the `FEED...` block. The registry finds
   the sources in that folder, so the feed is no longer read, also not from the cache.
2. **Remove what belongs to it:** its test `tests/official/test_<country>_<source>.py`, its line in
   `dvbgen/official/guard-baseline.json` and what `docs/sources/` says about it. The tests name the rows that are left in the tables.
3. **Write the attribution again:** `python3 -m dvbgen attribution docs`. Commit all of this to `main`.
4. **A feed of the maintainers:** also delete `inputs/feeds/<folder>/<name>.json`, and the page in `curated/<type>/operators.json`.
5. **Remove the stored feed:** start `cables-terrestrial-sources` by hand. After that run the feed is gone from the `cache` branch.
6. **Go on with [step 2](#2-run-the-results-now-without-the-waiting-days)** (the results run), and then with steps 3 to 5.

| Source | Module | Feed / check | Contact |
|---|---|---|---|
| ČTÚ | `terrestrial_cz_ctu.py` | `terrestrial/cz-ctu.json` (maintainers), check CZ | the contact page of ctu.gov.cz |
| Traficom | `terrestrial_fi_traficom.py` | `terrestrial/fi-traficom.json`, check FI | Traficom open data (tieto.traficom.fi/en/open-data) |
| MTDFP | `terrestrial_es_mtdfp.py` | `terrestrial/es-mtdfp.json`, check ES | the ministry's contact page (digital.gob.es) |
| DVB-T2 HD | `terrestrial_de_dvbt2hd.py` | `terrestrial/de-dvbt2hd.json` | the imprint of dvb-t2hd.de (ARD Digital) |
| Teracom | `terrestrial_se_teracom.py` | `terrestrial/se-teracom.json` | Teracom customer service (teracom.se) |
| AiNet | `cables_at_ainet.py` | `cables/at-ainet.json` | the imprint of ainet.at |
| HiWay (Stadtwerke Kapfenberg) | `cables_at_hiway.py` | `cables/at-hiway.json` | the imprint of hiway.at |
| kabelplus | `cables_at_kabelplus.py` | `cables/at-kabelplus.json` | the imprint of kabelplus.at |
| Stadtwerke Kufstein | `cables_at_kufnet.py` | `cables/at-kufnet.json` (maintainers) and `curated/cables/start-values.json` | the contact page of kufnet.at |
| RKM | `cables_at_rkm.py` | `cables/at-rkm.json` | the imprint of rkm.at |
| Salzburg AG | `cables_at_salzburgag.py` | `cables/at-salzburgag.json` | the imprint of salzburg-ag.at |
| Magenta Telekom | `cables_at_magenta.py` | `cables/at-magenta.json` | the imprint of magenta.at |
| Ålcom | `cables_ax_alcom.py` | `cables/ax-alcom.json` | Ålcom support (alcom.ax) |
| Telenet | `cables_be_telenet.py` | `cables/be-telenet.json` | the contact page of telenet.be |
| VOO | `cables_be_voo.py` | `cables/be-voo.json` | the contact page of voo.be |
| Vivacom | `cables_bg_vivacomcable.py` | `cables/bg-vivacomcable.json` (maintainers) and `curated/cables/start-values.json` | the contact page of vivacom.bg |
| ImproWare AG (breitband.ch) | `cables_ch_breitband.py` | `cables/ch-breitband.json` (maintainers) and `curated/cables/start-values.json` | the contact page of breitband.ch |
| Quickline | `cables_ch_quickline.py` | `cables/ch-quickline.json` | the imprint of quickline.ch (Quickline AG) |
| GAG Burgstädt | `cables_de_burgstaedt.py` | `cables/de-burgstaedt.json` | the imprint of gag-burgstaedt.de |
| Dachau CityCom | `cables_de_dachau.py` | `cables/de-dachau.json` | the imprint of dachau-citycom.de |
| Antennengemeinschaft Dittersdorf | `cables_de_dittersdorf.py` | `cables/de-dittersdorf.json` (maintainers) and `curated/cables/de-dittersdorf.json` | the imprint of antennengemeinschaft-dittersdorf.de |
| Stadtwerke Engen | `cables_de_engen.py` | `cables/de-engen.json` | the imprint of stadtwerke-engen.de |
| Herzo Media | `cables_de_herzo.py` | `cables/de-herzo.json` | the imprint of herzomedia.de |
| Antenne Hohenmölsen | `cables_de_hohenmoelsen.py` | `cables/de-hohenmoelsen.json` | the imprint of antenne-hohenmoelsen.de |
| MDCC | `cables_de_mdcc.py` | `cables/de-mdcc.json` | the imprint of mdcc.de |
| NetCologne | `cables_de_netcologne.py` | `cables/de-netcologne.json` | the imprint of netcologne.de (NetCologne GmbH) |
| PŸUR | `cables_de_pyur.py` | `cables/de-pyur.json` | the imprint of pyur.com (Tele Columbus AG) |
| RFT kabel | `cables_de_rftkabel.py` | `cables/de-rftkabel.json` | the imprint of rftkabel.de |
| SAT-Kabel | `cables_de_satkabel.py` | `cables/de-satkabel.json` | the imprint of sat-kabel.de |
| S+K ServiceKabel | `cables_de_servicekabel.py` | `cables/de-servicekabel.json` | the imprint of servicekabel.de |
| Telekom Zuhause Kabel | `cables_de_telekom.py` | `cables/de-telekom.json` | the imprint of telekom.de |
| wilhelm.tel | `cables_de_wilhelmtel.py` | `cables/de-wilhelmtel.json` | the imprint of wilhelm-tel.de |
| RSM | `terrestrial_nz_rsm.py` | `terrestrial/nz-rsm.json` | RSM (rsm.govt.nz/about/contact-us) |
| Ofcom | `terrestrial_gb_ofcom.py` | `terrestrial/gb-ofcom.json` (maintainers), check GB | Ofcom (ofcom.org.uk/about-ofcom/contact-us) |
| ACMA | `terrestrial_au_acma.py` | `terrestrial/au-acma.json` (maintainers) | ACMA (acma.gov.au/contact-us) |
| RTRS | `terrestrial_ru_rtrs.py` | `terrestrial/ru-rtrs.json` (maintainers) | RTRS (the contact page of rtrs.ru) |
| teleoff.gov.sk | `terrestrial_sk_teleoff.py` | `terrestrial/sk-teleoff.json` | the contact page of teleoff.gov.sk |
| NMHH | `terrestrial_hu_nmhh.py` | `terrestrial/hu-nmhh.json` | NMHH (english.nmhh.hu, contact) |
| RDI | `terrestrial_nl_rdi.py` | `terrestrial/nl-rdi.json` | RDI (rdi.nl/contact) |
| MTDFP regional | `terrestrial_es_mtdfp.py` (`FEED_REGIONAL`) | `terrestrial/es-mtdfpregional.json` | as MTDFP |
| MEO | `terrestrial_pt_meo.py` | `terrestrial/pt-meo.json` | MEO customer service (meo.pt) |
| RRT | `terrestrial_lt_rrt.py` | `terrestrial/lt-rrt.json` | RRT (rrt.lt, contact) |
| Fjarskiptastofa | `terrestrial_is_fjarskiptastofa.py` | `terrestrial/is-fjarskiptastofa.json` | Fjarskiptastofa (fjarskiptastofa.is) |
| AURA | `cables_dk_aura.py` | `cables/dk-aura.json` (maintainers) and `curated/cables/start-values.json` | the contact page of aura.dk |
| Glenten | `cables_dk_glenten.py` | `cables/dk-glenten.json` (maintainers) and `curated/cables/start-values.json` | the contact page of glenten.dk |
| Jordrup Antenneforening | `cables_dk_jordrup.py` | `cables/dk-jordrup.json` (maintainers) and `curated/cables/start-values.json` | the contact page of jordrup.dk |
| Elisa (EE) | `cables_ee_elisa.py` | `cables/ee-elisa.json` | Elisa customer service (elisa.ee) |
| bandaancha.eu (Vodafone, Valencia) | `cables_es_vodafonevalencia.py` | `cables/es-vodafonevalencia.json` (maintainers) and `curated/cables/es-vodafone-valencia.json` | the contact page of bandaancha.eu |
| Elisa | `cables_fi_elisa.py` | `cables/fi-elisa.json` | Elisa customer service (elisa.fi) |
| Lounea | `cables_fi_lounea.py` | `cables/fi-lounea.json` | Lounea customer service (lounea.fi) |
| Telia | `cables_fi_telia.py` | `cables/fi-telia.json` | Telia Finland customer service (telia.fi) |
| Balticum TV | `cables_lt_balticum.py` | `cables/lt-balticum.json` (maintainers) and `curated/cables/start-values.json` | the contact page of balticum.lt |
| Balticum TV | `cables_lt_balticumregion.py` | `cables/lt-balticumregion.json` (maintainers) and `curated/cables/start-values.json` | the contact page of balticum.lt |
| Monaco Telecom | `cables_mc_monacotelecom.py` | `cables/mc-monacotelecom.json` (maintainers) and `curated/cables/start-values.json` | the contact page of monaco-telecom.mc |
| Telekabel | `cables_mk_telekabel.py` | `cables/mk-telekabel.json` | Telekabel (telekabel.com.mk, contact) |
| RTR (KommAustria) | `terrestrial_at_rtr.py` | `terrestrial/at-rtr.json` (never asked more than once in 7 days) | RTR (rtr.at, contact) |
| UKE | `terrestrial_pl_uke.py` | `terrestrial/pl-uke.json` | UKE (uke.gov.pl, contact form) |
| 2RN | `terrestrial_ie_2rn.py` | `terrestrial/ie-2rn.json` | 2RN (2rn.ie, contact) |
| Digitaliseringsstyrelsen | `terrestrial_dk_digst.py` | `terrestrial/dk-digst.json` | Digitaliseringsstyrelsen (digst.dk, contact) |
| Levira | `terrestrial_ee_levira.py` | `terrestrial/ee-levira.json` | Levira (levira.com, contact) |
| LVRTC | `terrestrial_lv_lvrtc.py` | `terrestrial/lv-lvrtc.json` | LVRTC (lvrtc.lv, contact) |
| Radiocom | `terrestrial_ro_radiocom.py` | `terrestrial/ro-radiocom.json` | Radiocom (radiocom.ro, contact) |
| HACA | `terrestrial_ma_haca.py` | `terrestrial/ma-haca.json` | HACA (haca.ma, contact) |
| DILA, Official Journal of France | `terrestrial_fr_jorf.py` | `terrestrial/fr-jorf.json` and `curated/terrestrial/fr-overseas-assignments.json` | DILA (dila.premier-ministre.gouv.fr, contact) |
| NBTC | `terrestrial_th_nbtc.py` | `terrestrial/th-nbtc.json` | NBTC (nbtc.go.th, contact) |
| Uzdigital TV | `terrestrial_uz_uzdtv.py` | `terrestrial/uz-uzdtv.json` | Uzdigital TV (uzdtv.uz, contact) |
| AGCOM | `terrestrial_it_agcom.py` | `terrestrial/it-agcom.json` (maintainers) and `curated/terrestrial/it-channel-plan.json` | AGCOM (agcom.it, contact) |
| HAKOM, EVOtv, OIV | `terrestrial_hr_hakom.py` | `terrestrial/hr-hakom.json` (maintainers) and `curated/terrestrial/hr-channel-plan.json` | HAKOM (hakom.hr, contact), Hrvatski Telekom, OIV (oiv.hr, contact) |
| Ålands Radio och TV | `terrestrial_ax_artv.py` | `terrestrial/ax-artv.json` (maintainers) and `curated/terrestrial/ax-channel-plan.json` | Ålands Radio och TV (alandsradio.ax, contact) |
| RTBF | `terrestrial_be_rtbf.py` | `terrestrial/be-rtbf.json` (maintainers) and `curated/terrestrial/be-channel-plan.json` | RTBF (rtbf.be, contact) |
| Vivacom | `terrestrial_bg_vivacom.py` | `terrestrial/bg-vivacom.json` (maintainers) and `curated/terrestrial/bg-channel-plan.json` | Vivacom (vivacom.bg, contact) |
| ANE | `terrestrial_co_ane.py` | `terrestrial/co-ane.json` (maintainers) and `curated/terrestrial/co-channel-plan.json` | ANE (ane.gov.co, contact) |
| Beltelecom | `terrestrial_by_beltelecom.py` | `terrestrial/by-beltelecom.json` (maintainers) and `curated/terrestrial/by-channel-plan.json` | Beltelecom (beltelecom.by, contact) |
| Dialogos | `terrestrial_cy_dvbt2.py` | `terrestrial/cy-dvbt2.json` (maintainers) and `curated/terrestrial/cy-channel-plan.json` | Dialogos (dialogos.com.cy, contact) |
| CyBC (RIK) | `terrestrial_cy_cybc.py` | `terrestrial/cy-cybc.json` (maintainers) | CyBC (rik.cy, contact) |
| GNCC | `terrestrial_ge_comcom.py` | `terrestrial/ge-comcom.json` (maintainers) and `curated/terrestrial/ge-channel-plan.json` | GNCC (comcom.ge, contact) |
| Gibraltar Chronicle | `terrestrial_gi_freeview.py` | `terrestrial/gi-freeview.json` (maintainers) and `curated/terrestrial/gi-channel-plan.json` | Gibraltar Chronicle (chronicle.gi, contact) |
| Government Gazette (ΦΕΚ) | `terrestrial_gr_fek.py` | `terrestrial/gr-fek.json` (maintainers) and `curated/terrestrial/gr-channel-plan.json` | National Printing House (et.gr, contact) |
| ERT | `terrestrial_gr_ert.py` | `terrestrial/gr-ert.json` | ERT (ert.gr, contact) |
| Ministère de la Communication (Algeria) | `terrestrial_dz_mincom.py` | `terrestrial/dz-mincom.json` (maintainers) and `curated/terrestrial/dz-channel-plan.json` | the contact page of ministerecommunication.gov.dz |
| ostaniha | `terrestrial_ir_ostaniha.py` | `terrestrial/ir-ostaniha.json` (maintainers) and `curated/terrestrial/ir-channel-plan.json` | the Telegram channel ostaniha |
| regardtv.net (Monaco, Mont Agel) | `terrestrial_mc_montagel.py` | `terrestrial/mc-montagel.json` (maintainers) and `curated/terrestrial/mc-channel-plan.json` | the contact page of regardtv.net |
| MCA | `terrestrial_mt_mca.py` | `terrestrial/mt-mca.json` (maintainers) and `curated/terrestrial/mt-channel-plan.json` | MCA (mca.org.mt, contact) |
| MST | `terrestrial_vn_mst.py` | `terrestrial/vn-mst.json` (maintainers) and `curated/terrestrial/vn-channel-plan.json` | the Official Gazette of Vietnam (congbao.chinhphu.vn, contact) |
| ICASA | `terrestrial_za_icasa.py` | `terrestrial/za-icasa.json` (maintainers) and `curated/terrestrial/za-channel-plan.json` | ICASA (icasa.org.za, contact), GCIS (gov.za, contact) |
| Komdigi | `terrestrial_id_komdigi.py` | `terrestrial/id-komdigi.json` (maintainers) and `curated/terrestrial/id-channel-plan.json` | Komdigi (komdigi.go.id, contact), JDIH BPK (peraturan.bpk.go.id, contact) |
| LCA | `terrestrial_ls_lca.py` | `terrestrial/ls-lca.json` (maintainers) and `curated/terrestrial/ls-channel-plan.json` | LCA (lca.org.ls, contact) |
| CRAN | `terrestrial_na_cran.py` | `terrestrial/na-cran.json` (maintainers) and `curated/terrestrial/na-channel-plan.json` | CRAN (cran.na, contact) |
| RATEL | `terrestrial_rs_ratel.py` | `terrestrial/rs-ratel.json` (maintainers) and `curated/terrestrial/rs-channel-plan.json` | RATEL (ratel.rs, contact) |
| RATEL | `terrestrial_xk_ratel.py` | `terrestrial/xk-ratel.json` (maintainers) and `curated/terrestrial/xk-channel-plan.json` | RATEL (ratel.rs, contact) |
| ILR | `terrestrial_lu_ilr.py` | `terrestrial/lu-ilr.json` (maintainers) and `curated/terrestrial/lu-channel-plan.json` | ILR (ilr.lu, contact) |
| MODA | `terrestrial_tw_moda.py` | `terrestrial/tw-moda.json` (maintainers) and `curated/terrestrial/tw-channel-plan.json` | MODA (moda.gov.tw, contact) |
| RTV Slovenija | `terrestrial_si_rtvslo.py` | `terrestrial/si-rtvslo.json` (maintainers) and `curated/terrestrial/si-channel-plan.json` | RTV Slovenija, Oddajniki in zveze (rtvslo.si/oz) |
| Arcom | `terrestrial_fr_arcom.py` | `terrestrial/fr-arcom.json` (maintainers) and `curated/terrestrial/fr-channel-plan.json` | Arcom (arcom.fr, contact) |
| Ziggo | `cables_nl_ziggo.py` | `cables/nl-ziggo.json` (maintainers) | Ziggo (ziggo.nl, klantenservice) |
| MPY | `cables_fi_mpy.py` | `cables/fi-mpy.json` (maintainers) | MPY customer service (mpy.fi) |
| IDC | `cables_md_idc.py` | `cables/md-idc.json` (maintainers) | IDC customer service (idc.md) |
| Telenet (help page) | `cables_be_telenetcompact.py` | `cables/be-telenetcompact.json` (maintainers) | the contact page of telenet.be |
| forum.adsl-bc.org (VOO, Namur) | `cables_be_voonamur.py` | `cables/be-voonamur.json` (maintainers) and `curated/cables/be-voo-namur.json` | the contact page of forum.adsl-bc.org |
| Leucom | `cables_ch_leucom.py` | `cables/ch-leucom.json` (maintainers) | the imprint of leucom.ch |
| Stadtwerke Barmstedt | `cables_de_barmstedt.py` | `cables/de-barmstedt.json` (maintainers) | the imprint of stadtwerke-barmstedt.de |
| komro | `cables_de_komro.py` | `cables/de-komro.json` (maintainers) | the imprint of komro.net |
| Oschatzer Wohnstätten | `cables_de_oschatz.py` | `cables/de-oschatz.json` (maintainers) | the imprint of oschatz-wohnen.de |
| R-KOM | `cables_de_rkom.py` | `cables/de-rkom.json` (maintainers) | the imprint of r-kom.de |
| KarrerNet | `cables_at_karrernet.py` | `cables/at-karrernet.json` (maintainers) | the imprint of karrernet.at |
| Vodafone-Kabel-Helpdesk | `cables_de_vodafone.py` | `cables/de-vodafone.json` (maintainers) | the imprint of helpdesk.vodafonekabelforum.de |
| Kaisanet | `cables_fi_kaisanet.py` | `cables/fi-kaisanet.json` (maintainers) | Kaisanet customer service (kaisanet.fi) |
| One | `cables_hu_one.py` | `cables/hu-one.json` (maintainers) | One customer service (one.hu) |
| Digi | `cables_ro_digi.py` | `cables/ro-digi.json` (maintainers) | Digi customer service (digi.ro) |
| Telemach | `cables_si_telemach.py` | `cables/si-telemach.json` (maintainers) | Telemach customer service (telemach.si) |
| ONT | `terrestrial_tn_ont.py` | `terrestrial/tn-ont.json` (maintainers) | ONT (telediffusion.net.tn, contact) |
| NTV | `terrestrial_no_ntv.py` | `terrestrial/no-ntv.json` (maintainers) | NTV (ntv.no, contact) |
| BAKOM | `terrestrial_ch_bakom.py` | `terrestrial/ch-bakom.json` (maintainers) | BAKOM (bakom.admin.ch, contact) |
| BAZ | `terrestrial_zw_baz.py` | `terrestrial/zw-baz.json` (maintainers) | BAZ (baz.co.zw, contact), ZBC (zbcnews.co.zw, contact) |
| Tarr | `cables_hu_tarr.py` | `cables/hu-tarr.json` | the imprint of tarr.hu |
| Dorfnetz | `cables_li_dorfnetz.py` | `cables/li-dorfnetz.json` | Dorfnetz / TV-COM AG (dorfnetz.li) |
| DELTA | `cables_nl_delta.py` | `cables/nl-delta.json` (maintainers) and `curated/cables/start-values.json` | the contact page of delta.nl |
| CAI Harderwijk | `cables_nl_harderwijk.py` | `cables/nl-harderwijk.json` (maintainers) and `curated/cables/start-values.json` | the contact page of caiharderwijk.nl |
| Kabelnoord | `cables_nl_kabelnoord.py` | `cables/nl-kabelnoord.json` (maintainers) and `curated/cables/start-values.json` | the contact page of kabelnoord.nl |
| SKP | `cables_nl_skp.py` | `cables/nl-skp.json` (maintainers) and `curated/cables/start-values.json` | the contact page of skpnet.nl |
| SKV | `cables_nl_skv.py` | `cables/nl-skv.json` (maintainers) and `curated/cables/start-values.json` | the contact page of skv.nl |
| TriNed | `cables_nl_trined.py` | `cables/nl-trined.json` (maintainers) and `curated/cables/start-values.json` | the contact page of trined.nl |
| providerforum.nl (Ziggo, channels in use) | `cables_nl_ziggoinuse.py` | `cables/nl-ziggoinuse.json` (maintainers) and `curated/cables/nl-ziggo-in-use.json` | the contact page of providerforum.nl |
| Grodziska Spółdzielnia Mieszkaniowa | `cables_pl_grodzisk.py` | `cables/pl-grodzisk.json` | the contact data on gsm-grodzisk.pl |
| Intelly | `cables_pl_intelly.py` | `cables/pl-intelly.json` (maintainers) and `curated/cables/start-values.json` | the contact page of intelly.pl |
| Koba | `cables_pl_koba.py` | `cables/pl-koba.json` (maintainers) and `curated/cables/start-values.json` | the contact page of koba.pl |
| Petrus | `cables_pl_petrus.py` | `cables/pl-petrus.json` (maintainers) and `curated/cables/start-values.json` | the contact page of petrus.pl |
| Play (P4) | `cables_pl_play.py` | `cables/pl-play.json` | the contact page of play.pl |
| Promax | `cables_pl_promax.py` | `cables/pl-promax.json` (maintainers) and `curated/cables/start-values.json` | the contact page of promax.media.pl |
| RTK Nowy Sącz | `cables_pl_rtk.py` | `cables/pl-rtk.json` (maintainers) and `curated/cables/start-values.json` | the contact page of rtk.pl |
| Stella | `cables_pl_stella.py` | `cables/pl-stella.json` | the contact page of stella.net.pl |
| Telpol | `cables_pl_telpol.py` | `cables/pl-telpol.json` (maintainers) and `curated/cables/start-values.json` | the contact page of telpol.net.pl |
| Toya | `cables_pl_toya.py` | `cables/pl-toya.json` (maintainers) and `curated/cables/start-values.json` | the contact page of toya.net.pl |
| ZW Media | `cables_pl_zwmedia.py` | `cables/pl-zwmedia.json` | the contact data on zwmedia.pl |
| Köpings Kabel-TV | `cables_se_koping.py` | `cables/se-koping.json` (maintainers) and `curated/cables/start-values.json` | the contact page of koping.net |
| Türksat KabloTV | `cables_tr_turksat.py` | `cables/tr-turksat.json` | the contact page of turksatkablo.com.tr |
| Maxnet | `cables_ua_maxnet.py` | `cables/ua-maxnet.json` | the contact page of maxnet.ua |
| ISED | `atsc_ca_ised.py` | `atsc/ca-ised.json` | ISED (ised-isde.canada.ca, contact) |
| INE | `atsc_mx_ine.py` | `atsc/mx-ine.json` (maintainers) | INE, Dirección Ejecutiva de Prerrogativas y Partidos Políticos (ine.mx) |
| FCC | `atsc_us_fcc.py` | `atsc/us-fcc.json` | the FCC, developer page (publicfiles.fcc.gov/developer) |
| FCC, TV Query | `atsc_us_fcc.py` (`FEED_QUERY`) | `atsc/us-fcctvq.json` (maintainers), also `MARKS_ATSC3` in `usstates.py` | the contact page of fcc.gov |
