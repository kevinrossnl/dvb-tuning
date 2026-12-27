"""Draws the plugin icons plugin.png (100x40) and plugin_fhd.png (150x60): python3 clients/enigma2/icon/draw_icon.py (needs
cairocffi). A dark blue tile with a satellite dish, a coax plug and a terrestrial antenna (the three kinds of channel
lists) and the green arrow of an update. With an output path as argument it draws a square 400x400 logo instead."""
import math
import os
import sys

import cairocffi as cairo

WHITE = (.95, .96, .98)
LIGHT = (.78, .82, .90)
BLUE = (.55, .80, 1)
GREEN = (.30, .85, .45)


def rounded(c, x, y, w, h, r):
	c.new_sub_path()
	c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
	c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
	c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
	c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
	c.close_path()


def tile(c, x, y, w, h, k):
	g = cairo.LinearGradient(0, y, 0, y + h)
	g.add_color_stop_rgb(0, .13, .22, .40)
	g.add_color_stop_rgb(1, .07, .12, .24)
	rounded(c, x, y, w, h, 5 * k)
	c.set_source(g)
	c.fill_preserve()
	c.set_source_rgba(1, 1, 1, .25)
	c.set_line_width(1 * k)
	c.stroke()


def dish(c, cx, cy, k):
	"""A dish on a stand, the feed arm and LNB, two signal arcs; (cx, cy) is the centre of the bowl."""
	for start, colour in ((0, WHITE), (math.pi, LIGHT)):
		c.save()
		c.translate(cx, cy)
		c.rotate(-0.6)
		c.scale(1, 0.55)
		c.arc(0, 0, 8 * k, start, start + math.pi)
		c.restore()
		c.set_source_rgb(*colour)
		c.fill()
	c.set_source_rgb(*WHITE)
	c.set_line_width(1.3 * k)
	c.move_to(cx - .5 * k, cy + .5 * k)
	c.line_to(cx + 6.5 * k, cy - 6.5 * k)
	c.stroke()
	c.arc(cx + 7 * k, cy - 7 * k, 1.5 * k, 0, 2 * math.pi)
	c.fill()
	c.set_line_width(1.6 * k)
	c.move_to(cx, cy + 3 * k)
	c.line_to(cx - 2.5 * k, cy + 12 * k)
	c.move_to(cx, cy + 3 * k)
	c.line_to(cx + 3 * k, cy + 12 * k)
	c.stroke()
	c.set_source_rgba(*BLUE, .9)
	c.set_line_width(1.1 * k)
	for r in (3.5, 6):
		c.arc(cx + 7 * k, cy - 7 * k, r * k, -1.35, -0.25)
		c.stroke()


def coax(c, cx, cy, k):
	"""A coax plug seen from the side: cable from below, nut, body and the centre pin; (cx, cy) its middle."""
	c.set_source_rgb(*LIGHT)
	c.set_line_width(2.4 * k)
	c.move_to(cx, cy + 13 * k)
	c.curve_to(cx, cy + 9 * k, cx, cy + 8 * k, cx, cy + 5 * k)
	c.stroke()
	c.set_source_rgb(*WHITE)
	rounded(c, cx - 3 * k, cy - 1 * k, 6 * k, 6.5 * k, 1 * k)  # body
	c.fill()
	rounded(c, cx - 4.5 * k, cy - 7.5 * k, 9 * k, 6.5 * k, 1 * k)  # nut
	c.fill()
	c.set_source_rgb(.10, .17, .32)
	c.set_line_width(.8 * k)
	for dx in (-1.5, 1.5):
		c.move_to(cx + dx * k, cy - 7.5 * k)
		c.line_to(cx + dx * k, cy - 1 * k)
		c.stroke()
	c.set_source_rgb(*BLUE)
	c.set_line_width(1.2 * k)
	c.move_to(cx, cy - 7.5 * k)
	c.line_to(cx, cy - 11.5 * k)  # centre pin
	c.stroke()


def antenna(c, cx, cy, k):
	"""A terrestrial (Yagi) antenna on a mast: a boom with elements of falling length; (cx, cy) the middle of the boom."""
	c.set_source_rgb(*WHITE)
	c.set_line_width(1.4 * k)
	c.move_to(cx, cy)
	c.line_to(cx, cy + 13 * k)  # mast
	c.move_to(cx - 8 * k, cy)
	c.line_to(cx + 8 * k, cy)  # boom
	c.stroke()
	c.set_line_width(1.1 * k)
	for i, half in enumerate((6, 5, 4.2, 3.5, 2.8)):
		x = cx - 7 * k + i * 3.5 * k
		c.move_to(x, cy - half * k)
		c.line_to(x, cy + half * k)
		c.stroke()


def arrow(c, ax, top, k):
	c.set_source_rgb(*GREEN)
	c.move_to(ax, top)
	c.line_to(ax + 8 * k, top + 9 * k)
	c.line_to(ax + 3.5 * k, top + 9 * k)
	c.line_to(ax + 3.5 * k, top + 22 * k)
	c.line_to(ax - 3.5 * k, top + 22 * k)
	c.line_to(ax - 3.5 * k, top + 9 * k)
	c.line_to(ax - 8 * k, top + 9 * k)
	c.close_path()
	c.fill()


def symbols(c, x, y, k):
	"""The four symbols in a 100x40 box at (x, y), scaled by k."""
	dish(c, x + 16 * k, y + 17 * k, k)
	coax(c, x + 39 * k, y + 20 * k, k)
	antenna(c, x + 60 * k, y + 19 * k, k)
	arrow(c, x + 85 * k, y + 8 * k, k)


def draw(W, H, path):
	s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
	c = cairo.Context(s)
	k = H / 40.0
	tile(c, 1 * k, 1 * k, W - 2 * k, H - 2 * k, k)
	symbols(c, (W - 100 * k) / 2, 0, k)
	s.write_to_png(path)


def logo(path, size=400):
	"""The square logo (for the GitHub OAuth App): the tile on a dark background with the name under it."""
	s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
	c = cairo.Context(s)
	c.set_source_rgb(0x16 / 255, 0x1b / 255, 0x22 / 255)
	c.paint()
	k = size / 112.0
	x, y = (size - 104 * k) / 2, 30 * k
	tile(c, x, y, 104 * k, 44 * k, k)
	symbols(c, x + 2 * k, y + 2 * k, k)
	c.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
	c.set_font_size(7.5 * k)
	c.set_source_rgb(*WHITE)
	text = "Channel Lists Update"
	ext = c.text_extents(text)
	c.move_to((size - ext[2]) / 2 - ext[0], 90 * k)
	c.show_text(text)
	s.write_to_png(path)


if __name__ == "__main__":
	if len(sys.argv) > 1:
		logo(sys.argv[1])
	else:
		out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "plugin", "ChannelListsUpdate")
		draw(100, 40, os.path.join(out, "plugin.png"))
		draw(150, 60, os.path.join(out, "plugin_fhd.png"))
