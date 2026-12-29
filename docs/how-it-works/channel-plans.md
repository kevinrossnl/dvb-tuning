# Channel plans

A channel plan says which TV channel has which frequency: in Europe channel 21 is 474 MHz, in Australia channel 28 is 529.5 MHz.
`dvbgen/official/channelplan.py` has the plans, `tests/official/test_channelplan.py` compares them with the official documents.

## The plans

The frequency is the middle of the channel. A country uses only a part of its plan: the upper limit is in the
[band limits](cables-terrestrial-values.md#band-limits).

| Plan | Channels | Countries | Words in the name |
|---|---|---|---|
| `australia` | 6-9: 177.5-198.5 MHz, 7 MHz wide; 10-12: 212.5-226.5 MHz, 7 MHz wide; 28-69: 529.5-816.5 MHz, 7 MHz wide; 9A: 205.5 MHz | AU | Australia DVB-T |
| `colombia` | 14-36: 473-605 MHz, 6 MHz wide; 38-51: 617-695 MHz, 6 MHz wide | CO | none |
| `europe` | 5-12: 177.5-226.5 MHz, 7 MHz wide; 21-69: 474-858 MHz, 8 MHz wide | AD AL AT AX BA BE BG CH CY CZ DE DK EE ES FI FO FR GB GI GR HR HU IE IS IT LI LT LU LV MC ME MK MT NL NO PL PT RO RS SE SI SK SM TR VA XK | Europe DVB-T |
| `europe-uhf-only` | 21-69: 474-858 MHz, 8 MHz wide | AM AZ BL BY DZ EH GE GF GP ID IR LS MA MD MF MQ NC PF PM RE TN UA UZ VN WF YT ZA ZW | Europe DVB-T |
| `namibia` | 5-9: 178-210 MHz, 8 MHz wide; 21-69: 474-858 MHz, 8 MHz wide | NA | none |
| `new-zealand` | 25-48: 506-690 MHz, 8 MHz wide | NZ | New Zealand DVB-T |
| `russia` | 6-12: 178-226 MHz, 8 MHz wide; 21-69: 474-858 MHz, 8 MHz wide | RU | Europe DVB-T |
| `taiwan` | 24-34: 533-593 MHz, 6 MHz wide | TW | none |
| `thailand` | 21-48: 474-690 MHz, 8 MHz wide | TH | none |

## What they are for

- **All possible channels:** the [list to search every channel](scan-lists.md) of a country is every channel of its plan, up to
  the band limit.
- **A check of the open lists:** a frequency that is [no TV channel of the country](cables-terrestrial-values.md#channel-plan) leaves.
- **Channel numbers:** the official sources that give a channel get its frequency from the plan.

## In terrestrial.xml

Every plan in use stands once before the first region. A region names its plan in `channelplan`.

```xml
<channelplan id="australia">
	<band first="6" last="9" frequency="177500000" step="7000000" />
	<band first="10" last="12" frequency="212500000" step="7000000" />
	<band first="28" last="69" frequency="529500000" step="7000000" />
	<channel number="9A" frequency="205500000" />
</channelplan>
```

- `band`: channels `first` to `last`. Channel n is at `frequency` + (n - `first`) x `step`, in Hz.
- `channel`: one channel outside the numbers of the bands.

The element has no `name`, so enigma2 skips it.

## Why the words stand in the name

enigma2 does not read `channelplan` today. It finds the plan by words in the name of the region: "Europe" or "Australia" (OpenATV also
"Zealand") together with "DVB-T" (`lib/python/Tools/Transponder.py`). Without them the scan screen shows no channel numbers. So we put
the words behind the name where the calculation of enigma2 fits the plan. A plan with "none" in the table has no
calculation in enigma2.
