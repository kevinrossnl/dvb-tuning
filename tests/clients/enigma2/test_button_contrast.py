"""White text on every colour button has a contrast of at least 4.5:1 (WCAG AA), also the yellow one."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PLUGIN = os.path.join(ROOT, "clients", "enigma2", "plugin", "ChannelListsUpdate", "plugin.py")


def luminance(colour):
	def channel(c):
		c = c / 255
		return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
	r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
	return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast_with_white(colour):
	return 1.05 / (luminance(colour) + 0.05)


def test_white_text_on_every_button_colour_is_readable():
	source = open(PLUGIN, encoding="utf-8").read()
	buttons = re.search(r"^BUTTON_COLOURS = \{(.*)\}$", source, re.M).group(1)
	colours = set(re.findall(r"#[0-9a-fA-F]{6}", buttons)) | set(re.findall(r'backgroundColor="(#[0-9a-fA-F]{6})"', source))
	assert len(colours) >= 4
	weak = {c: round(contrast_with_white(c), 2) for c in colours if contrast_with_white(c) < 4.5}
	assert not weak, weak
	assert contrast_with_white("#a08000") < 4.5  # the usual yellow of the skins was too weak
