# Reception per country and dish size

Made 2027-01-02 08:28 UTC from main [a8fbd551](https://github.com/kevinrossnl/dvb-tuning/commit/a8fbd55100db08efe9c54ada393b67cb60c253de), run [53272274929](https://github.com/kevinrossnl/dvb-tuning/actions/runs/53272274929).

Made from the signal values of receiver scans (docs/how-it-works/signal-values.md, "Signal values"): per transponder of satellites.xml, country and dish band, how many receivers tried it, how many locked it, and the median margin above the SNR its modulation and code rate need. A cell is only published with receivers of at least 3 different accounts; nothing is published per receiver. Scans count for 90 days. The data is in `satellites-reception.json`.

No cell has receivers of 3 accounts yet.
