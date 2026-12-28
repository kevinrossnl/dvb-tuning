# Languages

The screens of the plugin and the phone page follow the language of enigma2. A language without a translation, and any text that is not translated yet, is
shown in English.

- **German and Dutch** are in the package of the plugin. Each of the others is a [language pack](#language-packs).
- **Dutch was checked by hand.** All others except English (the source) are a machine translation.

Improvements by a native speaker are very welcome as a pull request: [Changing translations](#changing-translations).

**Translations exist for** the languages enigma2 images offer: Albanian, Arabic, Bulgarian, Catalan, Chinese (simplified, zh_CN; traditional, zh_HK),
Croatian, Czech, Danish, Dutch, Estonian, Finnish, French, Frisian, Galician, German, Greek, Hebrew, Hungarian, Icelandic, Indonesian, Italian,
Kurdish, Latvian, Lithuanian, Macedonian, Norwegian (nb, nn, no), Persian, Polish, Portuguese (pt, pt_BR), Romanian, Russian, Serbian, Slovak,
Slovenian, Spanish, Swedish, Tamil, Thai, Turkish, Ukrainian and Vietnamese.

## The note about the machine translation

The plugin says itself that a text is a machine translation. The Test screen and the foot of the phone page show, in that language: "These texts are a
machine translation; improvements are welcome on GitHub." `CHECKED` in `i18n.py` lists the languages a person checked.

## What stays English

Log lines, command-line output and the issue report stay English.

The tool saves known messages in `state.json`, such as "satellites.xml.previous restored" and "installed (...)". The Test screen shows these as the
translated status texts (`state_message` in `layout.py`).

## Country names

The country list takes a name from the first of these that has it:

1. The plugin's own names, for languages that have them. For Dutch that is `OWN_NAMES` in `countries.py`, checked by hand. A country that is not listed
   there has its English name.
2. The translation of the image.
3. The English name.

The own names come first because those of the image can be wrong. OpenATV translates only about half of them into Dutch, writes "El Savador" and
"Zwitzerland", and calls the Solomon Islands "Kaaiman Eilanden", like the Cayman Islands.

## Language packs

All translations together are 3.7 MB, three quarters of what the plugin took on the flash of the box. So
`build_ipk.py` splits them:

| Package | Holds |
|---|---|
| `enigma2-plugin-extensions-channellistsupdate` | the full translation of `FULL_LANGUAGES` (German, Dutch) and the core translation of every language (at most 8 kB each) |
| `channellistsupdate-locale-<language>` | the full translation of one language; the language code as OpenEmbedded writes it in package names, so `pt_BR` is `-locale-pt-br` |

- **The name** has no `enigma2-plugin-` in front: the plugin browsers of OpenATV,
  OpenPLi and OpenViX list the packages with that start, and 43 more lines there help nobody. The packs are in the opkg
  feed all the same (OpenATV shows them only in its list of all packages).
- **Lookup** (`i18n.py`): the full translation (domain `ChannelListsUpdate`), then the core translation
  (`ChannelListsUpdateCore`), then English.
- **The core translation** holds the texts up to the choice of the language: the description in the plugin browser, the
  first question, the main screen of a new installation and the texts about the language pack. `CORE_TEXTS` and
  `CORE_CONSTANTS` in `po_tools.py` name them; their translations are in the same `.po` files as all others. A test
  opens the main screen and fails when it shows a text that is not in the core.
- **The question on the box** (`languagepack.py`): when the language of the box has a pack that is not installed, the plugin asks once, in that language,
  whether to install it. This comes after the first question. Nothing is downloaded without a Yes.
- **After a No, or an installation that failed**, the answer is kept per language in `state.json`. The line **Install the language pack** stays on the main
  screen until the pack is there.
- **Installing** runs `opkg update`, `opkg remove` (a pack that opkg lists without its file) and `opkg install`. The new texts show at once, without a GUI
  restart.
- **Success** is that the translation is there afterwards, not the exit code of opkg: `opkg update` also fails when any other feed of the image does. The
  messages of opkg itself are not shown.
- **Versions**: a pack has the version of the plugin it was released with. Installing a pack never upgrades the plugin;
  `opkg upgrade` brings both up to date from the same feed. A text that an older pack does not have is in English.
- **Removing a pack** leaves the core translation and English.
- **No `Depends:` on the plugin.** With it, opkg would refuse to remove the plugin while a pack is installed, and the plugin browser does not show the
  pack that is in the way.
- **Removing the plugin** takes the file of the pack along. opkg may still list the pack, which does no harm.
- **The first installation of the plugin** clears a folder that an earlier removal left (`preinst` in `build_ipk.py`). It does not clear a folder with only
  `locale/`: that is a pack installed before the plugin.

## Changing translations

- The texts live in `clients/enigma2/plugin/ChannelListsUpdate/locale/<language>/LC_MESSAGES/ChannelListsUpdate.po` (gettext
  domain `ChannelListsUpdate`, the same language codes as enigma2). Edit the `msgstr` lines with any text editor or a .po
  editor; keep placeholders such as `%(count)d` as they are, and keep the lines of the setup screens short (at most 60
  characters with the values filled in; the tests check this).
- A new language: copy `locale/ChannelListsUpdate.pot` to `locale/<code>/LC_MESSAGES/ChannelListsUpdate.po`, set
  `Language` and `Plural-Forms` in the header, translate, and add the code to the list in `tests/clients/enigma2/test_i18n.py`.
- After changing texts in the code, run `python3 scripts/release/i18n_extract.py`: it rewrites the `.pot` and adds new texts
  (empty) to every `.po` file. Mark a text in the code with `_("...")`, or `N_("...")` where it is translated later.
- A text with a number uses `ngettext(one, more, n)`, also when both forms are the same in English ("1 added", "2 added").
  It picks the form by one number only: in a text with several, use words that do not depend on the others ("supprimés : 3").
- The lines of the changes files ("Changed: 11307 H frequency 11305 → 11307") are English in the data; `line_text` in
  `changes.py` translates their first word and the names of the fields.
- The `.mo` files are not in git: `build_ipk.py` compiles them into the packages (no gettext tools needed);
  `python3 clients/enigma2/build_ipk.py OUTDIR --language-packs` also builds the language packs.
- To move a language into the package of the plugin, add it to `FULL_LANGUAGES` in `build_ipk.py`.
