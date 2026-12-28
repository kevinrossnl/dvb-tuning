"""The pages of docs/users/ on the website (dvbgen/markdown_html.py)."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dvbgen import markdown_html, site  # noqa: E402


def test_the_parts_of_a_page():
	text = "# A `b` page\n\nOne line\nand **more [here](x.md)**.\n\n1. First\n   goes on\n2. Second\n\n- a\n- b\n\n| H | I |\n|---|---|\n| `c` | d |\n\n```\nx < y\n\n# no heading\n```\nEnd"
	assert markdown_html.convert(text, lambda t: "/" + t) == (
		'<h1 id="a-b-page">A <code>b</code> page</h1>\n<p>One line and <strong>more <a href="/x.md">here</a></strong>.</p>\n'
		"<ol>\n<li>First goes on</li>\n<li>Second</li>\n</ol>\n<ul>\n<li>a</li>\n<li>b</li>\n</ul>\n"
		'<div class="scroll"><table>\n<thead><tr><th>H</th><th>I</th></tr></thead>\n<tbody>\n<tr><td><code>c</code></td><td>d</td></tr>\n'
		"</tbody></table></div>\n<pre>x &lt; y\n\n# no heading</pre>\n<p>End</p>")


def test_html_in_a_page_is_shown_and_not_used():
	assert markdown_html.convert('<b onclick="x">hi</b> `<i>`') == "<p>&lt;b onclick=&quot;x&quot;&gt;hi&lt;/b&gt; <code>&lt;i&gt;</code></p>"
	assert '"><script' not in markdown_html.convert('[a](x"><script>)')


@pytest.mark.parametrize("target", ("javascript:alert`1`", "JavaScript:x", "data:text/html,x", "\x01javascript:x", "vbscript:x"))
def test_a_link_only_goes_to_a_website_or_a_page(target):
	assert "<a " not in markdown_html.convert(f"[a]({target})")
	assert "[a](" in markdown_html.convert(f"[a]({target})")


@pytest.mark.parametrize("target", ("https://example.org/a?b=c:d", "http://example.org", "#part", "../data/a.md#b", "a.html"))
def test_a_link_to_a_website_or_a_page_works(target):
	assert f'<a href="{target}">a</a>' in markdown_html.convert(f"[a]({target})")


def test_the_same_heading_twice_gets_two_anchors():
	made = markdown_html.convert("## Same\n\n## Same\n\n## Same-1\n\n## Same")
	assert re.findall(r'id="([^"]+)"', made) == ["same", "same-1", "same-1-1", "same-2"]


def test_a_numbered_list_keeps_its_first_number():
	assert markdown_html.convert("3. a\n4. b").startswith('<ol start="3">\n<li>a</li>')


@pytest.mark.parametrize("meter", site.METERS)
def test_nothing_of_a_meter_page_is_lost(meter):
	"""Every word of the page in docs/users/ is on the page of the site, and no Markdown is left."""
	source = (ROOT / "docs" / "users" / f"{meter}.md").read_text(encoding="utf-8")
	made = markdown_html.convert(source)
	shown = re.sub(r"<pre>.*?</pre>|<code>.*?</code>", " ", made, flags=re.S)
	shown = re.sub(r"<[^>]+>", " ", shown)
	assert "**" not in shown and "](" not in shown and "`" not in shown and "|" not in shown
	import html

	def words(text):
		return re.findall(r"\w+", html.unescape(text))
	plain = re.sub(r"\]\([^)\s]+\)", " ", source)
	plain = re.sub(r"(?m)^\d+\. ", "", plain)
	assert words(plain) == words(re.sub(r"<[^>]+>", " ", made))
	assert made.count("<h1") == 1 and made.count("<h2") == len(re.findall(r"(?m)^## ", source))
