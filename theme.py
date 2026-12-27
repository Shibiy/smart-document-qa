"""Global look and feel for the app.

Only visual styling lives here. Call apply_theme() once per run, right after
st.set_page_config(); every page (login, chat, admin) is rendered by the same
main() run, so one call themes all of them.
"""
import html
import re
from functools import lru_cache
from pathlib import Path

import streamlit as st

_CSS_FILE = Path(__file__).parent / "assets" / "style.css"


@lru_cache(maxsize=1)
def _load_css() -> str:
    try:
        return _CSS_FILE.read_text(encoding="utf-8")
    except OSError:
        return ""  # if the file is missing, fall back to the default look


def apply_theme() -> None:
    css = _load_css()
    if css:
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def sidebar_brand(title: str = "Smart Document Q&A",
                  subtitle: str = "AI document assistant") -> None:
    """Logo + project name at the top of the sidebar (display only)."""
    st.markdown(
        '<div class="sb-brand"><div class="sb-logo"></div><div>'
        f'<div class="sb-title">{html.escape(title)}</div>'
        f'<div class="sb-sub">{html.escape(subtitle)}</div>'
        '</div></div>',
        unsafe_allow_html=True,
    )


_ICONS = {"users", "upload", "question"}


def _clip(value, limit: int = 90) -> str:
    """Single-line, HTML-safe text for display (long text is shortened)."""
    if value is None or value != value:  # None or NaN
        return ""
    text = " ".join(str(value).split())
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "\u2026"
    return html.escape(text).replace("$", "&#36;")


def stat_card(label: str, value, icon: str = "users") -> str:
    """HTML for one dashboard statistic card. Display only."""
    icon = icon if icon in _ICONS else "users"
    shown = f"{value:,}" if isinstance(value, (int, float)) else _clip(value)
    return (
        f'<div class="stat-card"><div class="stat-icon stat-icon--{icon}"></div>'
        f'<div class="stat-body"><div class="stat-label">{_clip(label)}</div>'
        f'<div class="stat-value">{shown}</div></div></div>'
    )


def activity_card(title: str, icon: str, rows, empty_text: str) -> str:
    """HTML for a 'recent items' card. rows = [(main_text, [meta, meta, ...]), ...]."""
    icon = icon if icon in _ICONS else "question"
    if rows:
        items = "".join(
            f'<div class="act-item" role="listitem"><div class="act-ico act-ico--{icon}"></div>'
            f'<div class="act-text"><div class="act-title">{_clip(main)}</div>'
            f'<div class="act-meta">{" &middot; ".join(m for m in (_clip(p, 60) for p in meta) if m)}</div>'
            "</div></div>"
            for main, meta in rows
        )
        body = f'<div class="act-list" role="list">{items}</div>'
    else:
        body = f'<div class="act-empty">{_clip(empty_text)}</div>'
    return f'<div class="act-card"><div class="act-head">{_clip(title)}</div>{body}</div>'


def _human_size(num_bytes) -> str:
    try:
        n = float(num_bytes)
    except (TypeError, ValueError):
        return ""
    for unit in ("B", "KB", "MB"):
        if n < 1024:
            return f"{int(n)} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def document_strip(files, status: str = "Processed") -> None:
    """Cards for the documents being analysed (name, type, size, status). Display only."""
    files = list(files or [])
    if not files:
        return
    cards = "".join(
        '<div class="doc-card"><div class="doc-ico"></div><div class="doc-info">'
        f'<div class="doc-name" title="{html.escape(str(f.name))}">{_clip(f.name, 60)}</div>'
        f'<div class="doc-meta">{html.escape(Path(str(f.name)).suffix.lstrip(".").upper() or "FILE")}'
        f'{" &middot; " + _human_size(getattr(f, "size", None)) if getattr(f, "size", None) is not None else ""}'
        f'</div></div><span class="doc-status">{_clip(status)}</span></div>'
        for f in files
    )
    st.markdown(
        '<div class="doc-strip"><div class="doc-strip-head">Active documents'
        f'<span class="doc-count">{len(files)}</span></div>'
        f'<div class="doc-grid">{cards}</div></div>',
        unsafe_allow_html=True,
    )


def empty_state(message: str) -> None:
    """Friendly empty state shown before any document is uploaded."""
    st.markdown(
        '<div class="empty-state"><div class="es-logo"></div>'
        '<div class="es-title">Chat with your documents</div>'
        f'<div class="es-text">{_clip(message, 200)}</div>'
        '<div class="es-steps">'
        '<div class="es-step"><span class="es-num">1</span><span>Upload up to 5 files (PDF, scanned PDF, Word or image) from the sidebar (on a phone, tap the arrow at the top left)</span></div>'
        '<div class="es-step"><span class="es-num">2</span><span>Ask questions in the chat box</span></div>'
        '<div class="es-step"><span class="es-num">3</span><span>Explore statistics, summaries, comparisons and quizzes</span></div>'
        '</div></div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Summary / comparison tool layouts (display only: they receive the text that
# extras.summarize() / extras.compare() already returned and only arrange it)
# ---------------------------------------------------------------------------
_TONES = {"", "a", "b", "sim", "diff", "uniq"}


def panel(key: str):
    """A styled container. Falls back to a plain container on older Streamlit."""
    try:
        return st.container(key=key)
    except TypeError:
        return st.container()


def tool_header(title: str, subtitle: str = "") -> None:
    sub = f'<div class="tool-sub">{_clip(subtitle, 200)}</div>' if subtitle else ""
    st.markdown(f'<div class="tool-head"><div class="tool-title">{_clip(title)}</div>{sub}</div>',
                unsafe_allow_html=True)


def section_label(text: str, tone: str = "") -> None:
    tone = tone if tone in _TONES else ""
    cls = f"sec-label sec-label--{tone}" if tone else "sec-label"
    st.markdown(f'<div class="{cls}">{_clip(text)}</div>', unsafe_allow_html=True)


def vs_badge() -> None:
    st.markdown('<div class="vs-badge">VS</div>', unsafe_allow_html=True)


def result_placeholder(text: str) -> None:
    st.markdown(f'<div class="res-empty"><div class="res-empty-ico"></div><div>{_clip(text)}</div></div>',
                unsafe_allow_html=True)


_BULLET = re.compile(r"^\s*(?:[-*\u2022]|\d+[.)])\s+")
_KEY_HEAD = re.compile(r"^\W*(?:key\s+(?:points?|takeaways?)|highlights?)\W*$", re.I)


def render_summary(text) -> None:
    """Show a summary as an 'Overview' part and a numbered 'Key points' part."""
    if not isinstance(text, str) or not text.strip():
        st.write(text)
        return
    lines = text.splitlines()
    first = next((i for i, ln in enumerate(lines) if _BULLET.match(ln)), None)
    if first is None:
        st.markdown(text)
        return
    overview = lines[:first]
    while overview and not overview[-1].strip():
        overview.pop()
    if overview and _KEY_HEAD.match(overview[-1].strip()):
        overview.pop()
    overview_text = "\n".join(overview).strip()
    if overview_text:
        section_label("Overview")
        st.markdown(overview_text)
    section_label("Key points")
    st.markdown("\n".join(lines[first:]).strip())


_CMP_SECTIONS = (
    ("sim", "Similarities", re.compile(r"^similarit(?:y|ies)$")),
    ("diff", "Differences", re.compile(r"^differences?$")),
    ("uniq", "Key points unique to each", re.compile(r"^(?:key points )?unique(?: points| to each)?(?: document)?$|^key points unique(?: to each)?(?: document)?$")),
)
_NUMBER_PREFIX = re.compile(r"^\d+[.)]\s+")


def _comparison_heading(line: str):
    s = line.strip()
    if not s or len(s) > 60 or re.match(r"^[-*\u2022]\s+", s):
        return None  # bullets are content, never headings
    s = _NUMBER_PREFIX.sub("", s.lstrip("#*_ ")).strip(" *_:#").lower()
    for kind, _, rx in _CMP_SECTIONS:
        if rx.match(s):
            return kind
    return None


def render_comparison(text) -> None:
    """Show a comparison as colour-coded Similarities / Differences / Unique sections."""
    if not isinstance(text, str) or not text.strip():
        st.write(text)
        return
    intro, sections = [], []
    for line in text.splitlines():
        kind = _comparison_heading(line)
        if kind:
            sections.append((kind, []))
        elif sections:
            sections[-1][1].append(line)
        else:
            intro.append(line)
    if not sections:
        st.markdown(text)
        return
    if "\n".join(intro).strip():
        st.markdown("\n".join(intro).strip())
    titles = {k: title for k, title, _ in _CMP_SECTIONS}
    for i, (kind, body) in enumerate(sections):
        with panel(f"cmp-sec-{i}-{kind}"):
            section_label(titles[kind], kind)
            body_text = "\n".join(body).strip()
            if body_text:
                st.markdown(body_text)


# ---------------------------------------------------------------------------
# Quiz progress and login branding (display only)
# ---------------------------------------------------------------------------
def quiz_progress(questions, answers, key_prefix: str = "quiz_q") -> None:
    """Progress bar and running score, read from the quiz and the radio answers."""
    try:
        total = len(questions)
        if not total:
            return
        answered = correct = 0
        for i, q in enumerate(questions):
            choice = answers.get(f"{key_prefix}{i}")
            if choice is None or choice not in q["options"]:
                continue
            answered += 1
            if q["options"].index(choice) == q["answer"]:
                correct += 1
        pct = round(100 * answered / total)
        done = answered == total
        score = (f'<span class="qp-chip">Score {correct}/{answered}</span>' if answered else "")
        banner = ""
        if done:
            banner = (f'<div class="qp-done">Quiz complete: {correct} of {total} correct '
                      f'({round(100 * correct / total)}%)</div>')
        st.markdown(
            f'<div class="qp{" qp--done" if done else ""}">'
            '<div class="qp-top"><div class="qp-title">Quiz progress</div>'
            f'<div class="qp-stats"><span>{answered} of {total} answered</span>{score}</div></div>'
            f'<div class="qp-bar" role="progressbar" aria-label="Quiz progress" aria-valuemin="0" '
            f'aria-valuemax="{total}" aria-valuenow="{answered}">'
            f'<div class="qp-fill" style="width:{pct}%"></div></div>{banner}</div>',
            unsafe_allow_html=True,
        )
    except Exception:
        pass  # progress is decoration: never let it break the quiz


def auth_brand(tagline: str = "AI document assistant") -> None:
    """Logo above the login title."""
    st.markdown(
        '<div class="auth-brand"><div class="sb-logo"></div>'
        f'<div class="auth-tag">{_clip(tagline)}</div></div>',
        unsafe_allow_html=True,
    )


def auth_footer() -> None:
    chips = ("Chat with documents", "Summaries", "Comparison", "Quizzes")
    st.markdown('<div class="auth-features">'
                + "".join(f'<span class="auth-chip">{c}</span>' for c in chips) + "</div>",
                unsafe_allow_html=True)
