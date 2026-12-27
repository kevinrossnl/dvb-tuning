# enigma2: satellites.xml, cables.xml, terrestrial.xml and atsc.xml

`formats/enigma2/` of the `results` branch holds `satellites.xml`, `cables.xml`, `terrestrial.xml` and `atsc.xml`, with the
layout of the files of the enigma2 images, so enigma2 reads them as its own. Where each part is described:

- How the values are chosen: [Matching and voting](../../how-it-works/voting.md).
- Read by enigma2's own reader before publishing: [Checks before publishing](../../how-it-works/checks.md).
- Cable and terrestrial: [Cable and terrestrial](../../how-it-works/cables-terrestrial.md).
- ATSC and QAM-B (North America, South Korea): [ATSC](../../how-it-works/atsc.md).
- How the plugin installs them on a box: [Update satellites.xml on the box](../../plugin/updating-the-lists.md).
- The services next to them as lamedb5: [Services (channels)](../services.md).
