"""Deterministic Markdown -> sanitized, balanced, chunked Telegram HTML renderer."""
from __future__ import annotations

import re

MESSAGE_LIMIT = 4096
CAPTION_LIMIT = 1024

ALLOWED_TAGS: dict[str, set[str]] = {
    "b": set(),
    "strong": set(),
    "i": set(),
    "em": set(),
    "u": set(),
    "ins": set(),
    "s": set(),
    "strike": set(),
    "del": set(),
    "span": {"class"},
    "tg-spoiler": set(),
    "a": {"href"},
    "code": {"class"},
    "pre": set(),
    "blockquote": {"expandable"},
    "tg-emoji": {"emoji-id"},
}

_TOKEN_RE = re.compile(r"<[^>]+>|[^<]+")
_TAG_RE = re.compile(r"^<(/?)([a-zA-Z-]+)((?:\s+[^>]*)?)>$")
_ATTR_RE = re.compile(r'([a-zA-Z-]+)\s*=\s*"([^"]*)"')
_UNESCAPED_RE = re.compile(r"&(?!amp;|lt;|gt;|#\d+;|\w+;)|<|>")
_INLINE_MD_RE = re.compile(
    r"(?P<bold>\*\*(?P<bold_text>.+?)\*\*)"
    r"|(?P<italic>(?<!\*)\*(?P<italic_text>[^*]+?)\*(?!\*))"
    r"|(?P<code>`(?P<code_text>[^`]+?)`)"
)


def escape_html_text(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _render_inline(line: str) -> str:
    parts: list[str] = []
    pos = 0
    for match in _INLINE_MD_RE.finditer(line):
        parts.append(escape_html_text(line[pos : match.start()]))
        if match.group("bold") is not None:
            parts.append(f"<b>{escape_html_text(match.group('bold_text'))}</b>")
        elif match.group("italic") is not None:
            parts.append(f"<i>{escape_html_text(match.group('italic_text'))}</i>")
        elif match.group("code") is not None:
            parts.append(f"<code>{escape_html_text(match.group('code_text'))}</code>")
        pos = match.end()
    parts.append(escape_html_text(line[pos:]))
    return "".join(parts)


def markdown_to_telegram_html(markdown: str) -> str:
    lines = markdown.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    for line in lines:
        bullet = re.match(r"^[-*]\s+(.*)$", line.strip())
        if bullet:
            out.append(f"• {_render_inline(bullet.group(1))}")
        else:
            out.append(_render_inline(line))
    return "\n".join(out)


def _parse_tag(token: str) -> tuple[bool, str, dict[str, str]] | None:
    match = _TAG_RE.match(token)
    if not match:
        return None
    is_closing = bool(match.group(1))
    name = match.group(2).lower()
    attrs = dict(_ATTR_RE.findall(match.group(3) or ""))
    return is_closing, name, attrs


def _filter_attrs(tag: str, attrs: dict[str, str]) -> dict[str, str]:
    allowed = ALLOWED_TAGS.get(tag, set())
    filtered = {k: v for k, v in attrs.items() if k in allowed}
    if tag == "span" and filtered.get("class") != "tg-spoiler":
        filtered.pop("class", None)
    return filtered


def _render_open_tag(tag: str, attrs: dict[str, str]) -> str:
    if not attrs:
        return f"<{tag}>"
    attr_str = " ".join(f'{k}="{v}"' for k, v in attrs.items())
    return f"<{tag} {attr_str}>"


def sanitize_telegram_html(html: str) -> str:
    """Whitelist tags/attributes, escape stray characters, and auto-close open tags."""
    out: list[str] = []
    stack: list[str] = []

    for token in _TOKEN_RE.findall(html):
        parsed = _parse_tag(token)
        if parsed is None:
            out.append(escape_html_text(token) if _UNESCAPED_RE.search(token) else token)
            continue

        is_closing, tag, attrs = parsed
        if tag not in ALLOWED_TAGS:
            continue

        if is_closing:
            if tag in stack:
                while stack and stack[-1] != tag:
                    out.append(f"</{stack.pop()}>")
                if stack:
                    out.append(f"</{stack.pop()}>")
        else:
            out.append(_render_open_tag(tag, _filter_attrs(tag, attrs)))
            stack.append(tag)

    while stack:
        out.append(f"</{stack.pop()}>")
    return "".join(out)


def _find_split_point(text: str, budget: int) -> int:
    if budget <= 0:
        return 0
    window = text[:budget]
    for sep in ("\n\n", "\n", " "):
        idx = window.rfind(sep)
        if idx > 0:
            return idx + len(sep)
    return budget


def chunk_html(html: str, limit: int = MESSAGE_LIMIT) -> list[str]:
    """Split HTML safely without breaking tags or exceeding `limit` after closing tags."""
    if not html:
        return []
    if len(html) <= limit:
        return [html]

    tokens = _TOKEN_RE.findall(html)
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    stack: list[tuple[str, dict[str, str]]] = []

    def _closing_overhead() -> int:
        return sum(len(f"</{tag}>") for tag, _ in stack)

    def _flush() -> None:
        nonlocal current, current_len
        for tag, _ in reversed(stack):
            current.append(f"</{tag}>")
        chunks.append("".join(current))
        current = [_render_open_tag(tag, attrs) for tag, attrs in stack]
        current_len = sum(len(part) for part in current)

    for token in tokens:
        parsed = _parse_tag(token)
        if parsed is not None:
            is_closing, tag, attrs = parsed
            extra = 0 if is_closing else len(f"</{tag}>")
            if current_len + len(token) + _closing_overhead() + extra > limit and current:
                _flush()
            current.append(token)
            current_len += len(token)
            if is_closing:
                if stack and stack[-1][0] == tag:
                    stack.pop()
            else:
                stack.append((tag, attrs))
            continue

        remaining = token
        while remaining:
            budget = limit - current_len - _closing_overhead()
            if len(remaining) <= budget:
                current.append(remaining)
                current_len += len(remaining)
                remaining = ""
                break
            if budget <= 0:
                if current:
                    _flush()
                    continue
                budget = limit
            split_at = _find_split_point(remaining, budget)
            current.append(remaining[:split_at])
            current_len += split_at
            remaining = remaining[split_at:]
            _flush()

    if current:
        for tag, _ in reversed(stack):
            current.append(f"</{tag}>")
        chunks.append("".join(current))

    return [c for c in chunks if c]


def chunk_caption(html: str, limit: int = CAPTION_LIMIT) -> list[str]:
    return chunk_html(html, limit=limit)


def strip_all_tags(html: str) -> str:
    return "".join(tok for tok in _TOKEN_RE.findall(html) if _parse_tag(tok) is None)


def render_message(markdown: str) -> list[str]:
    """Convert restricted markdown into sanitized, tag-balanced, chunked Telegram HTML."""
    return chunk_html(sanitize_telegram_html(markdown_to_telegram_html(markdown)))
