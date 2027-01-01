from __future__ import annotations

import html
import re
from dataclasses import dataclass

from bs4 import BeautifulSoup, NavigableString, Tag

BLOCK_TAGS = {
    "p",
    "div",
    "br",
    "li",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "blockquote",
    "tr",
    "section",
    "article",
    "hr",
    "pre",
}

SKIP_TAGS = {"script", "style", "noscript", "svg", "iframe", "nav", "footer", "header"}

SENTENCE_SPLIT = re.compile(r"(?:(?<=[.!?])|(?<=[.!?][\"”’']))\s+(?=[\"“'(\[]?[A-Z0-9])")
CLAUSE_SPLIT = re.compile(r"(?<=[,;:—–])\s+")
WHITESPACE = re.compile(r"[ \t\r\f\v]+")
MULTI_NL = re.compile(r"\n{3,}")


@dataclass
class TextChunk:
    index: int
    text: str
    paragraph_start: int
    paragraph_end: int


def clean_whitespace(text: str) -> str:
    text = html.unescape(text).replace("\xa0", " ").replace("\u200b", "")
    text = WHITESPACE.sub(" ", text)
    lines = [line.strip() for line in text.splitlines()]
    text = "\n".join(lines)
    text = MULTI_NL.sub("\n\n", text)
    return text.strip()


def html_to_paragraphs(raw_html: str) -> list[str]:
    soup = BeautifulSoup(raw_html, "lxml")
    for tag in soup.find_all(SKIP_TAGS):
        tag.decompose()

    pieces: list[str] = []

    def walk(node) -> None:
        if isinstance(node, NavigableString):
            text = str(node)
            if text.strip():
                pieces.append(text)
            return
        if not isinstance(node, Tag):
            return
        name = node.name.lower()
        if name in SKIP_TAGS:
            return
        if name == "br":
            pieces.append("\n")
            return
        if name in BLOCK_TAGS and pieces and not pieces[-1].endswith("\n"):
            pieces.append("\n")
        for child in node.children:
            walk(child)
        if name in BLOCK_TAGS:
            pieces.append("\n\n")

    walk(soup)
    text = clean_whitespace("".join(pieces))
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paragraphs and text:
        paragraphs = [text]
    return paragraphs


def _pack(units: list[str], max_chars: int) -> list[str]:
    parts: list[str] = []
    current = ""
    for unit in units:
        unit = unit.strip()
        if not unit:
            continue
        candidate = f"{current} {unit}".strip()
        if current and len(candidate) > max_chars:
            parts.append(current)
            current = unit
        else:
            current = candidate
    if current:
        parts.append(current)
    return parts


def _split_words(text: str, max_chars: int) -> list[str]:
    words = text.split()
    parts: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > max_chars:
            parts.append(current)
            current = word
        else:
            current = candidate
    if current:
        parts.append(current)
    return parts or [text]


def split_long_paragraph(paragraph: str, max_chars: int) -> list[str]:
    """Split only at sentence or clause boundaries, and only when the model limit requires it."""
    paragraph = paragraph.strip()
    if len(paragraph) <= max_chars:
        return [paragraph] if paragraph else []

    sentences = [part.strip() for part in SENTENCE_SPLIT.split(paragraph) if part.strip()]
    packed = _pack(sentences, max_chars) if len(sentences) > 1 else [paragraph]
    fitted: list[str] = []
    for part in packed:
        if len(part) <= max_chars:
            fitted.append(part)
            continue
        clauses = [clause.strip() for clause in CLAUSE_SPLIT.split(part) if clause.strip()]
        if len(clauses) > 1:
            for clause in _pack(clauses, max_chars):
                if len(clause) <= max_chars:
                    fitted.append(clause)
                else:
                    fitted.extend(_split_words(clause, max_chars))
        else:
            fitted.extend(_split_words(part, max_chars))
    return fitted


def chunk_paragraphs(paragraphs: list[str], max_chars: int = 240) -> list[TextChunk]:
    """Group narration into sentence-aware chunks and remember paragraph spans."""
    chunks: list[TextChunk] = []
    buf = ""
    start = 0
    end = 0

    def flush() -> None:
        nonlocal buf, start, end
        text = buf.strip()
        if text:
            chunks.append(
                TextChunk(
                    index=len(chunks),
                    text=text,
                    paragraph_start=start,
                    paragraph_end=end,
                )
            )
        buf = ""

    for i, paragraph in enumerate(paragraphs):
        pieces = split_long_paragraph(paragraph, max_chars)
        for piece in pieces:
            if not buf:
                buf = piece
                start = i
                end = i
                continue
            joined = f"{buf} {piece}"
            if len(joined) <= max_chars and i == end:
                buf = joined
                end = i
            elif len(joined) <= max_chars and len(buf) < max_chars // 2:
                buf = joined
                end = i
            else:
                flush()
                buf = piece
                start = i
                end = i
    flush()
    return chunks


# IndexTTS-2 often splits contractions ("don't" -> "don T", "we'll" -> "we l")
# and reads a possessive apostrophe as a separate syllable. Expanding the
# spoken form keeps the words intact. Order matters: longer forms first.
_CONTRACTIONS = (
    ("won't", "will not"),
    ("can't", "cannot"),
    ("shan't", "shall not"),
    ("ain't", "is not"),
    ("let's", "let us"),
    ("i'm", "I am"),
    ("you're", "you are"),
    ("we're", "we are"),
    ("they're", "they are"),
    ("i've", "I have"),
    ("you've", "you have"),
    ("we've", "we have"),
    ("they've", "they have"),
    ("i'll", "I will"),
    ("you'll", "you will"),
    ("he'll", "he will"),
    ("she'll", "she will"),
    ("it'll", "it will"),
    ("we'll", "we will"),
    ("they'll", "they will"),
    ("that'll", "that will"),
    ("there'll", "there will"),
    ("i'd", "I would"),
    ("you'd", "you would"),
    ("he'd", "he would"),
    ("she'd", "she would"),
    ("it'd", "it would"),
    ("we'd", "we would"),
    ("they'd", "they would"),
    ("who'd", "who would"),
    ("that's", "that is"),
    ("there's", "there is"),
    ("here's", "here is"),
    ("what's", "what is"),
    ("where's", "where is"),
    ("who's", "who is"),
    ("how's", "how is"),
    ("it's", "it is"),
    ("he's", "he is"),
    ("she's", "she is"),
    ("don't", "do not"),
    ("doesn't", "does not"),
    ("didn't", "did not"),
    ("isn't", "is not"),
    ("aren't", "are not"),
    ("wasn't", "was not"),
    ("weren't", "were not"),
    ("hasn't", "has not"),
    ("haven't", "have not"),
    ("hadn't", "had not"),
    ("couldn't", "could not"),
    ("shouldn't", "should not"),
    ("wouldn't", "would not"),
    ("mustn't", "must not"),
    ("needn't", "need not"),
)


def _match_case(source: str, replacement: str) -> str:
    if source.isupper():
        return replacement.upper()
    if source[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def prepare_tts_text(text: str) -> str:
    """Make fic text safe for IndexTTS-2 without dropping spoken words.

    Curly quotes and dashes are normalized, contractions are expanded, and
    hyphens between words become spaces. IndexTTS-2 otherwise says things like
    "don T" or garbles the word after a hyphen.
    """
    replacements = {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": ", ",
        "\u2014": ", ",
        "\u2026": ".",
    }
    for source, dest in replacements.items():
        text = text.replace(source, dest)
    for source, dest in _CONTRACTIONS:
        pattern = re.compile(rf"\b{re.escape(source)}\b", re.IGNORECASE)
        text = pattern.sub(lambda match, dest=dest: _match_case(match.group(0), dest), text)
    text = re.sub(r"(?<=[A-Za-z])'s\b", "s", text)
    text = re.sub(r"(?<=[A-Za-z])'(?=[A-Za-z])", "", text)
    text = re.sub(r"(?<=[A-Za-z])-(?=[A-Za-z])", " ", text)
    return clean_whitespace(text)


_NOTE_START = re.compile(r"^(author'?s notes?|notes?)\s*:", re.IGNORECASE)


def approval_preview_text(paragraphs: list[str], target_chars: int = 360, max_chars: int = 480) -> str:
    """First sentences of the fic, long enough for a 20–30 second listen."""
    usable: list[str] = []
    skipping_notes = True
    for part in paragraphs:
        text = (part or "").strip()
        if not text:
            continue
        if skipping_notes and _NOTE_START.match(text):
            continue
        skipping_notes = False
        usable.append(text)
    text = " ".join(usable)
    if not text:
        return ""
    sentences = [part.strip() for part in SENTENCE_SPLIT.split(text) if part.strip()]
    if not sentences:
        return text[:max_chars]
    chosen: list[str] = []
    total = 0
    for sentence in sentences:
        extra = len(sentence) + (1 if chosen else 0)
        if chosen and total >= target_chars:
            break
        if chosen and total + extra > max_chars:
            break
        chosen.append(sentence)
        total += extra
    return " ".join(chosen) if chosen else sentences[0][:max_chars]


def paragraphs_from_plain(text: str) -> list[str]:
    text = clean_whitespace(text)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paragraphs and text:
        return [text]
    return paragraphs
