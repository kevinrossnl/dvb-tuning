# What our lists have more than the image's

`cables.xml` and `terrestrial.xml` have the layout enigma2 reads. Three attributes per provider or region are ours. enigma2 skips
what it does not know, so every image reads the lists as before.

```xml
<terrestrial name="Åland Islands: channels in use (Europe DVB-T)" flags="5" countrycode="ALA"
	id="ax:in-use" channelplan="europe" oldnames="Smedsbole|Åland Islands: all channels in use">
```

| Attribute | In | What it is |
|---|---|---|
| `id` | both lists | The [ID of the region or provider](cables-terrestrial-regions.md#region-ids). It stays the same when the name changes |
| `oldnames` | both lists | The names it had before, with `\|` between them. Not there when it has none |
| `channelplan` | `terrestrial.xml` | The [channel plan](channel-plans.md) of the region: which channel has which frequency. Not there for a country without a plan |

`atsc.xml` and `satellites.xml` do not have them.

## The names

- `<Country>: channels in use`: every channel we know to be in use in the country. ID `<cc>:in-use`.
- `<Country>: all possible channels`: a [list to search every channel](scan-lists.md). ID `<cc>:possible`.

In `terrestrial.xml` the words of the channel plan stand behind the name, for example "(Europe DVB-T)". enigma2 shows channel
numbers only when it finds such words ([why](channel-plans.md#why-the-words-stand-in-the-name)).

`countrycode` has three letters, as enigma2 expects. Everything we make ourselves has the two-letter code.

## Using them in a program

- **Keep a choice by `id`**, not by name. A choice kept by name is found again through `oldnames`.
- **An old name can be there more than once**: a region that was split gives its old name to all its parts. The
  [table of old and new names](cables-terrestrial-regions.md#old-and-new-names) says which part is the most likely one.
- **The list of a whole country** also has the old names of the regions that are gone.
- **Skip an element you do not know**, such as `<channelplan>`. enigma2 skips an element without a name.

The names in `oldnames` count as still there when a receiver compares a new list with the one it has. So a list that only
changed its names is not refused as a list that lost its regions.
