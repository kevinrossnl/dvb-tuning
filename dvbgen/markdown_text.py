"""Text from a source, a feed or a receiver in the Markdown files of the results (README.md, CHANGES.md, the reports, the
text of a release): shown as it is, never read as Markdown or HTML."""
import re

SPECIAL = re.compile(r"([\\|`*_\[\]])")
WWW = re.compile(r"\bwww\.", re.I)


def cell(text):
	"""Text the maintainers wrote (the reason and evidence of a correction): no table breaks, code spans or HTML; a
	link stays a link."""
	text = " ".join(str(text).splitlines()).replace("\\", "\\\\").replace("|", "\\|").replace("`", "\\`")
	return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def escape(text):
	"""Text of others: as cell(), and no link, picture, emphasis, address that becomes a link or @mention."""
	text = SPECIAL.sub(r"\\\1", " ".join(str(text).splitlines()))
	text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
	text = WWW.sub(lambda m: m.group(0)[:-1] + "\\.", text.replace("://", ":\\//"))
	return text.replace("@", "@<!-- -->")  # GitHub reads a mention or an e-mail address only in one piece of text
