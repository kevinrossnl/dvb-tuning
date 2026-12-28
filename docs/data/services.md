# Services (channels)

These files give the channels per orbital position, cable provider or terrestrial region, with the exact IDs that enigma2
uses. With them you can make bouquets for places where you have no receiver.

A bouquet entry (`1:0:19:SID:TSID:ONID:NAMESPACE:0:0:0`) has no frequency. It only works when the service ID, transport
stream ID, original network ID and namespace are the same as on the receiver.

## Files

They are in the `results` branch, one folder per group. A folder is only there when a source reported channels.

| Folder | Group |
|---|---|
| `services/satellites/<position>/` | The real orbital position in lower case: `19.2e`, `0.8w`. C, Ku and Ka band together |
| `services/cables/<country>-<provider>/` | A provider of `cables.xml`, for example `AT-beispielnetz` |
| `services/terrestrial/<country>-<region>/` | A region of `terrestrial.xml` |

Each folder has four files. `services.json` is the source; the others are made from it.

| File | For |
|---|---|
| `services.json` | Your own program. Schema: [services.schema.json](../../schemas/services.schema.json) (`dvb-tuning-services`, version 1) |
| `lamedb5` | enigma2 |
| `channels.dvbv5` | libdvbv5 (`dvbv5-zap`, `dvbv5-scan`) |
| `channels.conf` | VDR; without PIDs. See [VDR](formats/vdr.md#what-we-can-offer-vdr-and-the-choice) |

All files are in `SHA256SUMS`.

## Using it

- **Bouquets:** make each line from `services.json`:
  `#SERVICE 1:0:<type in hex>:<sid in hex>:<tsid in hex>:<onid in hex>:<namespace>:0:0:0:`.
  The receiver must also have the transponder and the channel in its own list. Scan it, or add the `t:` and `s:` lines of
  our `lamedb5` to `/etc/enigma2/lamedb5` and reload the list.
- **libdvbv5:** `dvbv5-zap -c channels.dvbv5 "Das Erste HD"`. The program reads the PIDs from the signal.
- **VDR:** stop VDR, add the lines of `channels.conf` to its own `channels.conf`, and start VDR. The [VDR
  client](../../clients/vdr/README.md) can do this for you.
- **Anything else**, such as m3u or CSV: make it from `services.json`. A change that breaks readers gets a new version.

## services.json

```json
{"format": "dvb-tuning-services", "version": 1, "delivery": "satellite", "group": "19.2E", "generated": "2026-12-14",
 "summary": {"transponders": 87, "services": 1144, "new": 3, "gone": 1, "kept_missing": 2, "receivers": 2},
 "transponders": [
  {"namespace": "00c00000", "tsid": 1019, "onid": 1, "position": 192, "frequency": 11494000, "polarization": "H", "symbol_rate": 22000000, "fec": "2/3", "system": "DVB-S2", "modulation": "8PSK", "services": [
   {"sid": 10301, "name": "Das Erste HD", "provider": "ARD", "type": 25, "confirmations": {"kingofsat": 1, "lyngsat": 1, "receiver_accounts": 2, "receivers": 2}, "first_seen": "2026-12-14", "last_seen": "2026-12-14"}]}
 ]}
```

**Per transponder:**

| Key | Meaning |
|---|---|
| `namespace` | 8 hex digits, as in lamedb and in bouquets |
| `tsid`, `onid` | The IDs in the signal |
| Tuning values, satellite | As in `satellites.xml`: `frequency` in kHz, `position` in tenths of a degree. Optional `is_id`, `pls_mode`, `pls_code`, `t2mi_plp_id`, `t2mi_pid` |
| Tuning values, cable and terrestrial | The names and values of `cables.xml` and `terrestrial.xml`: `frequency` in kHz, `centre_frequency` in Hz |

**Per channel:**

| Key | Meaning |
|---|---|
| `sid`, `name`, `provider` | At most 100 characters; a `"` in a name becomes `'`, a `,` in a provider becomes `;` |
| `type` | 1 TV, 2 radio, 25 HD TV, 31 UHD TV, and so on |
| `lcn` | Optional: the channel number that the network broadcasts |
| `confirmations` | How often each source reported it. `receivers` is the number of scans, `receiver_accounts` the number of accounts; never their names |
| `first_seen`, `last_seen` | `last_seen` is the last day that enough sources confirmed it |
| `missing_days` | Only while it is missing, but kept for a few days |

The lines are sorted, so a new version only changes the lines that changed.

## How the generator decides

First the transponders are combined, as for the lists. Then, for every transponder in the output:

1. **IDs.** TSID and ONID by weighted vote. Only sources with the chosen IDs bring channels.
2. **Namespace.** Computed as enigma2 does it: [the namespace](#the-namespace).
3. **Channels.** A channel needs sources that weigh 2 or more together, like a transponder. Receivers alone need at least
   two accounts. The name, provider, type and number are voted too.
4. **Leaving.** A channel that is missing stays until it was missing on 3 days in a row. This is `REMOVE_AFTER_DAYS`, the
   same as for transponders.

### Channels on multistream transponders

A multistream transponder (MIS) has several streams on one frequency, each with its own channels. LyngSat says which stream a
channel is in; KingOfSat does not. So KingOfSat only confirms here:

- Position, frequency, polarization, TSID, ONID and service ID must be those of a channel of LyngSat.
- Exactly one stream of LyngSat on that frequency may have this TSID and ONID. With two, the channel stays out.
- KingOfSat adds no channel, stream or transponder.
- Channels in T2-MI are not confirmed this way.

These transponders have `is_id`, and `pls_mode` and `pls_code` with physical layer scrambling. You need a tuner that
can do multistream. VDR has no setting for PLS, so `channels.conf` leaves those out.

### Channels that are left out

Channels without a name are skipped. A channel list in the old format (lamedb v4) gives no channels.

Before publishing, every `lamedb5` is read as enigma2 reads it and must give exactly the content of its `services.json`
(`scripts/checks/services.py`). Otherwise the run publishes nothing. The repository variable `RESULTS_SERVICES` with the
value `off` switches the services off.

### The namespace

`dvbgen/namespace.py` computes it from the same rules as `lib/dvb/frontend.cpp` and `lib/dvb/scan.cpp` of enigma2:

- **Satellite:** the position in the upper 16 bits; west counts as 3600 minus the position. The lower 16 bits hold the
  frequency, and are only filled for an unusual ONID: 0, 0xFF00 or higher, or 1 with TSID 0 or 1.
- **Cable:** `ffff0000`. **Terrestrial:** `eeee0000`.

This is what a receiver gets with the default setting "subnetwork" on.

**Two transponders with the same IDs.** OpenATV then gives the one that is scanned later the full value with the frequency.
The generator does the same. The transponder that the receivers stored with the short value keeps it. After that a transponder
without multistream goes before a stream. A receiver that scanned them in another order can have the two values the other way
round.

Tested against the `lamedb5` of a real receiver with OpenATV 8.0.1: all 396 namespaces are explained
(`tests/formats/test_namespace.py`).

## From receivers

A [contribution](../plugin/what-is-uploaded.md#services-channels) has the channels of the scanned transponders, in one
fixed form:

```
s:SID:NAMESPACE:TSID:ONID:TYPE:0:0,"name"[,p:provider]
l:SID:NAMESPACE:TSID:ONID:NUMBER
```

The pull request check (`scripts/checks/receiver_pr.py`) refuses everything else:

- **A channel** must belong to a `t:` line of the same file. It needs a service ID from 1 to 65535, a type up to 255 and a
  name of at most 255 characters, and appears once.
- **The namespace** must be one that enigma2 computes for that transponder: the short form, or the full value with the
  frequency.
- **Not allowed:** cached PIDs (`c:`), CA IDs (`C:`) and flags (`f:`).
- **At most** 500 channels per transponder and 20000 per file.
- **Cable and terrestrial** only with the opt-in in the description. A maintainer reads a new or changed name of a provider
  or region.

What happens after the merge (`dvbgen/sources/lamedb.py`):

- The number of an `l:` line becomes the vote for `lcn`.
- Cable and terrestrial go to the network `<country>-<provider or region>`, the same as in the open lists. There they are
  voted together. Without the opt-in they are skipped.
- The inversion is always "auto", because what one tuner found is no property of the network.

## Privacy of cable and terrestrial contributions

A satellite scan says nothing about where a receiver is. A cable or terrestrial scan does. Therefore:

- it is a separate choice, off by default, and only possible with a tuner for it;
- the region is never smaller than a region, and a maintainer reads every new name;
- `services.json` and the reports only count receivers and never name them.

## Licence

GPL-2.0-or-later, as the lists. More: [Licences](licences.md).
