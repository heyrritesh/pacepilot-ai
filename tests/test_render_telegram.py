from __future__ import annotations

from app.render.telegram import (
    chunk_html,
    escape_html_text,
    markdown_to_telegram_html,
    render_message,
    sanitize_telegram_html,
    strip_all_tags,
)


def test_escape_and_markdown_conversion():
    assert escape_html_text("A & B < C > D") == "A &amp; B &lt; C &gt; D"
    html = markdown_to_telegram_html("**Bold** *italic* `code`\n- item 1")
    assert "<b>Bold</b>" in html
    assert "<i>italic</i>" in html
    assert "<code>code</code>" in html
    assert "• item 1" in html


def test_sanitize_strips_disallowed_tags_and_closes_unbalanced():
    dirty = '<script>alert(1)</script><b>hi <i>there <span class="bad">x</span>'
    safe = sanitize_telegram_html(dirty)
    assert "<script>" not in safe
    assert 'class="bad"' not in safe
    assert safe.endswith("</i></b>")


def test_chunk_html_respects_closing_tag_overhead():
    # Every chunk including reopened/closing tags must stay <= limit.
    text = "<b><i>" + ("word " * 80) + "</i></b>"
    chunks = chunk_html(text, limit=60)
    assert len(chunks) > 1
    assert all(len(c) <= 60 for c in chunks)
    assert all(c.count("<b>") == c.count("</b>") for c in chunks)
    assert all(c.count("<i>") == c.count("</i>") for c in chunks)


def test_render_and_strip():
    chunks = render_message("**Summary**\n- 100kg x 5")
    assert len(chunks) == 1
    assert strip_all_tags(chunks[0]) == "Summary\n• 100kg x 5"
