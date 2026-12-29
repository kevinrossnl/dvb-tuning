# Terrestrial data

**Is a channel missing after a scan?** Start at [`channel-plans.md`](channel-plans.md): the channels and frequencies per country, with their source.

| File | What | Readable | Schema | Who edits |
|---|---|---|---|---|
| `<cc>-channel-plan.json` | the channels of a country, entered by hand: see below | [`channel-plans.md`](channel-plans.md) and a page per country | [channel-plan](../../schemas/channel-plan.schema.json) | [a maintainer](../../docs/sources/cables-terrestrial-by-hand.md) |
| `fr-overseas-assignments.json` | the channels per site and network of the [French overseas territories](../../docs/sources/cables-terrestrial-overseas.md#french-overseas-territories-the-official-journal) on the day of `read_to`; the workflow applies later decisions itself | | [fr-overseas-assignments](../../schemas/fr-overseas-assignments.schema.json) | made from the archive of the Official Journal; a maintainer when a decision is not understood |
| `band-limits.json` | the [highest broadcasting frequency](../../docs/how-it-works/cables-terrestrial-values.md#band-limits) per country, and the [channels still in use](../../docs/how-it-works/cables-terrestrial-values.md#channels-no-longer-in-use) where all are known | [`band-limits.md`](band-limits.md) | [band-limits](../../schemas/band-limits.schema.json) | [a maintainer](../../docs/maintainers/by-hand.md#band-limits) |
| `operators.json` | the network operators, platforms and regulators per country with their official pages; the generator does not read it | [`operators.md`](operators.md) | [operators](../../schemas/operators.schema.json) | [a maintainer](../../docs/sources/operators.md) |
| `scan-lists.json` | what the [lists to search every channel](../../docs/how-it-works/scan-lists.md) are calculated from | | [scan-lists](../../schemas/scan-lists.schema.json) | [a maintainer](../../docs/how-it-works/scan-lists.md#changing-one) |
| `region-map.json` | the [old names and the region they are now](../../docs/how-it-works/cables-terrestrial-regions.md#old-and-new-names); a copy of `terrestrial-region-map.json` of a run | [`region-map.md`](region-map.md) | [region-map](../../schemas/region-map.schema.json) | made by `scripts/results/region_ids.py` |
| `region-overrides.json` | corrections of that table: the old name with the network key of its region | in `region-map.md` | [region-overrides](../../schemas/region-overrides.schema.json) | a maintainer |
| `region-ids.json` | the [stable ID](../../docs/how-it-works/cables-terrestrial-regions.md#region-ids) of every region | in `region-map.md` | [region-ids](../../schemas/region-ids.schema.json) | made by `scripts/results/region_ids.py`; a maintainer for `former_keys` |
| `regions.json` | which sites keep a region of their own and which go into the list of their area or country ([how](../../docs/how-it-works/cables-terrestrial-regions.md#regions-per-country)) | | [regions](../../schemas/regions.schema.json) | [a maintainer](../../docs/maintainers/by-hand.md#terrestrial-regions) |
| `names.json` | the name, country and flags of every region in `terrestrial.xml`; not used for the countries of `regions.json` | | [names](../../schemas/names.schema.json) | [a maintainer](../../docs/maintainers/by-hand.md#names) |
| `corrections.json` | corrections of `terrestrial.xml` made by hand, each with a reason and evidence | | [corrections](../../schemas/corrections.schema.json) | [a maintainer](../../docs/maintainers/by-hand.md#corrections) |

Edit the JSON, never a page (`.md`): after a change run `python3 scripts/docs/curated_md.py`. Pages, schemas and a new channel plan:
[Readable pages and schemas of the data](../../docs/maintainers/readable-data.md).

## Channel plans

| Country | File | Page |
|---|---|---|
| Åland, the whole country | `ax-channel-plan.json` | [`ax-channel-plan.md`](ax-channel-plan.md) |
| Belgium, the whole country | `be-channel-plan.json` | [`be-channel-plan.md`](be-channel-plan.md) |
| Bulgaria, per zone | `bg-channel-plan.json` | [`bg-channel-plan.md`](bg-channel-plan.md) |
| Belarus, per transmitter site | `by-channel-plan.json` | [`by-channel-plan.md`](by-channel-plan.md) |
| Colombia, per municipality | `co-channel-plan.json` | [`co-channel-plan.md`](co-channel-plan.md) |
| Cyprus | `cy-channel-plan.json` | [`cy-channel-plan.md`](cy-channel-plan.md) |
| France, per transmitter site | `fr-channel-plan.json` | [`fr-channel-plan.md`](fr-channel-plan.md) |
| Georgia, per zone and transmitter site | `ge-channel-plan.json` | [`ge-channel-plan.md`](ge-channel-plan.md) |
| Gibraltar, one channel | `gi-channel-plan.json` | [`gi-channel-plan.md`](gi-channel-plan.md) |
| Greece, per area | `gr-channel-plan.json` | [`gr-channel-plan.md`](gr-channel-plan.md) |
| Croatia, per digital region | `hr-channel-plan.json` | [`hr-channel-plan.md`](hr-channel-plan.md) |
| Indonesia, per service area | `id-channel-plan.json` | [`id-channel-plan.md`](id-channel-plan.md) |
| Algeria, per wilaya | `dz-channel-plan.json` | [`dz-channel-plan.md`](dz-channel-plan.md) |
| Iran, per town | `ir-channel-plan.json` | [`ir-channel-plan.md`](ir-channel-plan.md) |
| Italy, per group of provinces | `it-channel-plan.json` | [`it-channel-plan.md`](it-channel-plan.md) |
| Kosovo, the whole country | `xk-channel-plan.json` | [`xk-channel-plan.md`](xk-channel-plan.md) |
| Lesotho, the sites on air | `ls-channel-plan.json` | [`ls-channel-plan.md`](ls-channel-plan.md) |
| Luxembourg, the whole country | `lu-channel-plan.json` | [`lu-channel-plan.md`](lu-channel-plan.md) |
| Monaco, two channels | `mc-channel-plan.json` | [`mc-channel-plan.md`](mc-channel-plan.md) |
| Malta, one channel | `mt-channel-plan.json` | [`mt-channel-plan.md`](mt-channel-plan.md) |
| Namibia, per site | `na-channel-plan.json` | [`na-channel-plan.md`](na-channel-plan.md) |
| Serbia, per area | `rs-channel-plan.json` | [`rs-channel-plan.md`](rs-channel-plan.md) |
| Slovenia, per programme area | `si-channel-plan.json` | [`si-channel-plan.md`](si-channel-plan.md) |
| Taiwan, the whole country | `tw-channel-plan.json` | [`tw-channel-plan.md`](tw-channel-plan.md) |
| Vietnam, per zone | `vn-channel-plan.json` | [`vn-channel-plan.md`](vn-channel-plan.md) |
| South Africa, per province | `za-channel-plan.json` | [`za-channel-plan.md`](za-channel-plan.md) |
