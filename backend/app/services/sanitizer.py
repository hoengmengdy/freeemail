"""HTML email sanitisation.

Incoming HTML is untrusted. We use ``nh3`` (Rust ``ammonia``) with a strict
allowlist: no scripts, no event handlers, no forms, no iframes, no external
stylesheets. Remote images are removed by default because they are the
standard mechanism for tracking pixels. The frontend additionally renders the
result inside a fully sandboxed ``<iframe>`` with a restrictive CSP.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import nh3

ALLOWED_TAGS = {
    "a", "abbr", "b", "blockquote", "br", "caption", "center", "code", "col", "colgroup",
    "dd", "del", "div", "dl", "dt", "em", "font", "h1", "h2", "h3", "h4", "h5", "h6", "hr",
    "i", "img", "ins", "li", "ol", "p", "pre", "s", "small", "span", "strike", "strong",
    "sub", "sup", "table", "tbody", "td", "tfoot", "th", "thead", "tr", "u", "ul",
}

_COMMON = {"align", "valign", "width", "height", "bgcolor", "color", "dir", "title"}
ALLOWED_ATTRIBUTES = {
    "*": {"align", "dir", "title"},
    "a": {"href", "title"},
    "img": {"src", "alt", "width", "height"},
    "font": {"color", "face", "size"},
    "table": _COMMON | {"border", "cellpadding", "cellspacing"},
    "td": _COMMON | {"colspan", "rowspan"},
    "th": _COMMON | {"colspan", "rowspan"},
    "tr": _COMMON,
    "div": _COMMON,
    "p": _COMMON,
    "span": {"color"},
    "col": {"width", "span"},
    "colgroup": {"width", "span"},
}

URL_SCHEMES = {"http", "https", "mailto"}
_DATA_IMAGE = re.compile(r"^data:image/(png|gif|jpe?g|webp);base64,[a-z0-9+/=\s]+$", re.I)
_TEXT_LIMIT = 2_000_000


@dataclass
class SanitizedHtml:
    html: str | None
    blocked_remote_images: int


def sanitize_html(raw_html: str | None, block_remote_images: bool = True) -> SanitizedHtml:
    if not raw_html or not raw_html.strip():
        return SanitizedHtml(None, 0)

    blocked = 0

    def attribute_filter(tag: str, attr: str, value: str):
        nonlocal blocked
        if tag == "img" and attr == "src":
            v = value.strip()
            if _DATA_IMAGE.match(v):
                return v
            if v.lower().startswith(("http://", "https://", "//")):
                if block_remote_images:
                    blocked += 1
                    return None
                return v
            return None  # cid:, javascript:, file:, etc.
        if tag == "img" and attr in {"width", "height"}:
            # 1x1 tracking pixels are dropped even when images are allowed.
            return value if value.strip() not in {"0", "1", "1px", "0px"} else None
        return value

    cleaned = nh3.clean(
        raw_html[:_TEXT_LIMIT],
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        url_schemes=URL_SCHEMES,
        link_rel="noopener noreferrer nofollow",
        strip_comments=True,
        attribute_filter=attribute_filter,
        clean_content_tags={"script", "style", "title", "head", "noscript", "template"},
    )
    # Remove <img> tags left without a source.
    cleaned = re.sub(r"<img(?![^>]*\bsrc=)[^>]*>", "", cleaned, flags=re.I)
    return SanitizedHtml(cleaned.strip() or None, blocked)


_TAG_RE = re.compile(r"<[^>]+>")
_BLOCK_RE = re.compile(r"</?(p|div|br|tr|li|h[1-6]|table)\b[^>]*>", re.I)


def html_to_text(raw_html: str | None) -> str:
    """Rough plain-text fallback used when a message only has an HTML part."""
    if not raw_html:
        return ""
    import html as _html

    text = nh3.clean(raw_html[:_TEXT_LIMIT], tags={"p", "div", "br", "tr", "li", "h1", "h2", "h3",
                                                   "h4", "h5", "h6", "table"}, attributes={},
                     clean_content_tags={"script", "style", "title", "head"})
    text = _BLOCK_RE.sub("\n", text)
    text = _html.unescape(_TAG_RE.sub("", text))
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()
