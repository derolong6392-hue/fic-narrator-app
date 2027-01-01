from __future__ import annotations

import io
import re
import time
import uuid
import zipfile
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse, urlunparse
from xml.etree import ElementTree

import httpx
from bs4 import BeautifulSoup

from ficnarrator.textutil import clean_whitespace, html_to_paragraphs, paragraphs_from_plain

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

AO3_HOSTS = {"archiveofourown.org", "www.archiveofourown.org", "archiveofourown.gay"}
FFN_HOSTS = {"fanfiction.net", "www.fanfiction.net", "m.fanfiction.net"}
OFTEN_BLOCKED_HOSTS = {
    "fanfiction.net",
    "www.fanfiction.net",
    "m.fanfiction.net",
    "fictionpress.com",
    "www.fictionpress.com",
    "royalroad.com",
    "www.royalroad.com",
    "forums.spacebattles.com",
    "spacebattles.com",
    "forums.sufficientvelocity.com",
}

CLOUDFLARE_MARKERS = (
    "just a moment",
    "cf-browser-verification",
    "attention required! | cloudflare",
    "enable javascript and cookies to continue",
    "checking your browser before accessing",
    "cf-challenge",
    "cloudflare ray id",
    "think you may be a robot",
    "bot servers are currently overloaded",
    "shields are up",
)


class FetchError(Exception):
    def __init__(self, message: str, code: str = "fetch_failed", status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


@dataclass
class FetchedChapter:
    index: int
    title: str
    paragraphs: list[str]

    @property
    def body(self) -> str:
        return "\n\n".join(self.paragraphs)


@dataclass
class FetchedStory:
    url: str
    title: str
    author: str
    source: str
    summary: str
    chapters: list[FetchedChapter] = field(default_factory=list)

    def as_store(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "title": self.title,
            "author": self.author,
            "source": self.source,
            "summary": self.summary,
            "chapters": [
                {
                    "index": chapter.index,
                    "title": chapter.title,
                    "body": chapter.body,
                    "paragraphs": chapter.paragraphs,
                }
                for chapter in self.chapters
            ],
        }


def normalize_url(url: str) -> str:
    url = url.strip()
    if not url:
        raise FetchError("Paste a fanfiction link first.", code="invalid_url", status_code=400)
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise FetchError("That does not look like a web link.", code="invalid_url", status_code=400)
    # Drop fragments; keep query because some sites need it.
    cleaned = parsed._replace(fragment="")
    return urlunparse(cleaned)


def site_name(url: str) -> str:
    host = urlparse(url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def ao3_work_id(url: str) -> str | None:
    match = re.search(r"archiveofourown\.(?:org|gay)/works/(\d+)", url, re.I)
    return match.group(1) if match else None


def looks_like_cloudflare(status_code: int, body: str, headers: dict[str, str] | None = None) -> bool:
    headers = {k.lower(): v for k, v in (headers or {}).items()}
    server = headers.get("server", "").lower()
    sample = body[:8000].lower()
    if any(marker in sample for marker in CLOUDFLARE_MARKERS):
        return True
    if status_code in {403, 503, 429} and ("cloudflare" in server or "cf-ray" in headers):
        return True
    return False


def blocked_message(url: str) -> str:
    host = site_name(url)
    fallback = (
        "Paste the chapter text in the app, or import an EPUB, HTML, or text file "
        "you saved from the site."
    )
    if host in FFN_HOSTS or host.endswith("fanfiction.net"):
        return (
            "fanfiction.net blocked this download (HTTP 403 / Cloudflare). "
            "Automated fetches are often refused. " + fallback
        )
    if host in OFTEN_BLOCKED_HOSTS or any(host.endswith(item) for item in ("fictionpress.com", "royalroad.com", "spacebattles.com")):
        return (
            f"{host} blocked this download (HTTP 403 / Cloudflare). " + fallback
        )
    return (
        f"{host} blocked this download (Cloudflare or a similar bot check). "
        "Open the page in a browser on the PC, then try the link again. " + fallback
    )


def rate_limited_message(url: str) -> str:
    return (
        f"{site_name(url)} asked the server to slow down (HTTP 429). "
        "The download was retried and still refused. Wait a minute and try again, "
        "or paste the text / import a saved file."
    )


def _is_rate_limited(status_code: int, body: str) -> bool:
    sample = body[:4000].lower()
    return status_code == 429 or "too many requests" in sample or "retry later" in sample


class _Response:
    def __init__(self, status_code: int, headers: dict, content: bytes, url: str):
        self.status_code = status_code
        self.headers = headers
        self.content = content
        self.url = url

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")


def _http_get(url: str, attempts: int = 4) -> _Response:
    """Fetch a page. AO3 often challenges plain clients, so cloudscraper is tried first.

    HTTP 429 responses are retried with backoff. A hard 403 is retried once, then
    reported as a block so the app can offer paste or file import.
    """
    last_error: Exception | None = None
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/epub+zip,*/*",
        "Accept-Language": "en-US,en;q=0.9",
    }
    delays = (0, 2, 5, 10)
    for attempt in range(attempts):
        if attempt:
            time.sleep(delays[min(attempt, len(delays) - 1)])
        try:
            try:
                import cloudscraper

                scraper = cloudscraper.create_scraper()
                raw = scraper.get(url, headers=headers, timeout=45)
                response = _Response(raw.status_code, dict(raw.headers), raw.content, str(raw.url))
            except ImportError:
                with httpx.Client(headers=headers, follow_redirects=True, timeout=45.0) as client:
                    raw = client.get(url)
                    response = _Response(raw.status_code, dict(raw.headers), raw.content, str(raw.url))
        except Exception as exc:
            last_error = exc
            continue
        sample = ""
        content_type = response.headers.get("content-type", "") or response.headers.get("Content-Type", "")
        if "html" in content_type or "text" in content_type or response.content[:1] in {b"<", b"T"}:
            sample = response.text
        if _is_rate_limited(response.status_code, sample):
            last_error = FetchError(rate_limited_message(url), code="rate_limited", status_code=429)
            continue
        if looks_like_cloudflare(response.status_code, sample, response.headers) or response.status_code == 403:
            last_error = FetchError(blocked_message(url), code="blocked", status_code=502)
            # One retry covers a transient challenge. A standing 403 should fail promptly.
            if attempt >= 1:
                raise last_error
            continue
        return response
    if isinstance(last_error, FetchError):
        raise last_error
    raise FetchError(f"Could not reach {site_name(url)}: {last_error}", code="network", status_code=502)


def fetch_story(url: str) -> FetchedStory:
    url = normalize_url(url)
    last_rate_limit: FetchError | None = None
    for attempt, delay in enumerate((0, 3, 8)):
        if delay:
            time.sleep(delay)
        try:
            return _fetch_story_once(url)
        except FetchError as exc:
            if exc.code == "rate_limited" or "429" in exc.message:
                last_rate_limit = exc if exc.code == "rate_limited" else FetchError(
                    rate_limited_message(url), code="rate_limited", status_code=429
                )
                if attempt < 2:
                    continue
                raise last_rate_limit from exc
            raise
    raise last_rate_limit or FetchError(rate_limited_message(url), code="rate_limited", status_code=429)


def _fetch_story_once(url: str) -> FetchedStory:
    errors: list[str] = []

    try:
        story = _fetch_with_fanficfare(url)
        if story.chapters:
            return story
        errors.append("FanFicFare returned no chapter text.")
    except FetchError as exc:
        if exc.code in {"blocked", "rate_limited"} and not ao3_work_id(url):
            raise
        if exc.code == "rate_limited":
            raise
        errors.append(exc.message)
    except Exception as exc:  # FanFicFare raises many site-specific errors
        message = str(exc)
        lowered = message.lower()
        if "429" in lowered or "too many requests" in lowered:
            raise FetchError(rate_limited_message(url), code="rate_limited", status_code=429) from exc
        if looks_like_cloudflare(0, message) or "cloudflare" in lowered or "403" in lowered:
            if not ao3_work_id(url):
                raise FetchError(blocked_message(url), code="blocked", status_code=502) from exc
        errors.append(f"FanFicFare: {message}")

    work_id = ao3_work_id(url)
    if work_id:
        for fallback in (_fetch_ao3_epub, _fetch_ao3_html):
            try:
                story = fallback(url, work_id)
                if story.chapters:
                    return story
                errors.append(f"{fallback.__name__} returned no chapter text.")
            except FetchError as exc:
                if exc.code == "blocked":
                    errors.append(exc.message)
                    continue
                errors.append(exc.message)
            except Exception as exc:
                errors.append(str(exc))

    detail = " ".join(errors).strip() or "No chapter text was found."
    raise FetchError(
        f"Could not extract the fic from that link. {detail}",
        code="extract_failed",
        status_code=502,
    )


def _fetch_with_fanficfare(url: str) -> FetchedStory:
    try:
        from fanficfare import adapters
        from fanficfare.configurable import Configuration
    except ImportError as exc:
        raise FetchError("FanFicFare is not installed on the server.", code="missing_dependency") from exc

    try:
        sections = adapters.getConfigSectionsFor(url)
    except Exception as exc:
        raise FetchError(
            f"FanFicFare does not recognize that site ({site_name(url)}).",
            code="unsupported",
            status_code=400,
        ) from exc

    configuration = Configuration(sections, "epub")
    for section in ("defaults", "archiveofourown.org"):
        if not configuration.has_section(section):
            configuration.add_section(section)
    configuration.set("defaults", "include_images", "false")
    configuration.set("defaults", "is_adult", "true")
    configuration.set("defaults", "use_cloudscraper", "true")
    configuration.set("defaults", "slow_down_sleep_time", "1")
    if ao3_work_id(url):
        configuration.set("archiveofourown.org", "use_archiveofourown_gay", "false")

    try:
        adapter = adapters.getAdapter(configuration, url)
        story = adapter.getStory()
    except Exception as exc:
        message = str(exc)
        lowered = message.lower()
        if "429" in lowered or "too many requests" in lowered:
            raise FetchError(rate_limited_message(url), code="rate_limited", status_code=429) from exc
        if "cloudflare" in lowered or "403" in lowered or "captcha" in lowered:
            raise FetchError(blocked_message(url), code="blocked", status_code=502) from exc
        raise FetchError(f"FanFicFare could not download the fic: {message}", code="fanficfare") from exc

    title = story.getMetadata("title") or "Untitled"
    author = story.getMetadata("author") or story.getMetadata("authorHTML") or "Unknown"
    author = BeautifulSoup(str(author), "lxml").get_text(" ", strip=True) or "Unknown"
    summary = story.getMetadata("description") or ""
    summary = BeautifulSoup(str(summary), "lxml").get_text(" ", strip=True)

    chapters: list[FetchedChapter] = []
    raw_chapters = story.getChapters() if hasattr(story, "getChapters") else []
    for i, item in enumerate(raw_chapters):
        chapter_html = item.get("html") or ""
        paragraphs = html_to_paragraphs(chapter_html) if chapter_html else []
        if not paragraphs and item.get("text"):
            paragraphs = paragraphs_from_plain(str(item.get("text")))
        if not paragraphs:
            continue
        chapter_title = item.get("title") or item.get("chapter") or f"Chapter {i + 1}"
        chapters.append(
            FetchedChapter(
                index=len(chapters),
                title=clean_whitespace(str(chapter_title)) or f"Chapter {i + 1}",
                paragraphs=paragraphs,
            )
        )

    if not chapters:
        raise FetchError("FanFicFare downloaded the page but found no chapter text.", code="empty")

    return FetchedStory(
        url=url,
        title=clean_whitespace(str(title)),
        author=clean_whitespace(str(author)),
        source=site_name(url),
        summary=clean_whitespace(summary),
        chapters=chapters,
    )


def _fetch_ao3_epub(url: str, work_id: str) -> FetchedStory:
    page = _http_get(f"https://archiveofourown.org/works/{work_id}?view_adult=true")
    if page.status_code >= 400:
        raise FetchError(f"AO3 returned HTTP {page.status_code} for this work.", code="not_found")
    soup = BeautifulSoup(page.text, "lxml")
    epub_link = None
    html_link = None
    for anchor in soup.select("a[href*='/downloads/']"):
        href = anchor.get("href") or ""
        label = anchor.get_text(" ", strip=True).upper()
        if ".epub" in href.lower() or label == "EPUB":
            epub_link = href
        elif ".html" in href.lower() or label == "HTML":
            html_link = href
    chosen = epub_link or html_link
    if not chosen:
        # AO3 download URLs include the work title; the HTML download is a stable fallback.
        chosen = f"/downloads/{work_id}/fic.html"
    if chosen.startswith("/"):
        chosen = "https://archiveofourown.org" + chosen
    response = _http_get(chosen)
    if response.content.startswith(b"PK"):
        return _story_from_epub(url, response.content, source="archiveofourown.org")
    if response.status_code < 400 and "userstuff" in response.text:
        return parse_ao3_html(url, response.text)
    raise FetchError("AO3 download was not available.", code="epub_unavailable")


def _story_from_epub(url: str, blob: bytes, source: str = "archiveofourown.org") -> FetchedStory:
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        names = zf.namelist()
        opf_name = next((n for n in names if n.endswith(".opf")), None)
        title = "Untitled"
        author = "Unknown"
        summary = ""
        html_names: list[str] = []
        if opf_name:
            opf = ElementTree.fromstring(zf.read(opf_name))
            ns = {"opf": "http://www.idpf.org/2007/opf", "dc": "http://purl.org/dc/elements/1.1/"}
            title_el = opf.find(".//dc:title", ns)
            creator_el = opf.find(".//dc:creator", ns)
            desc_el = opf.find(".//dc:description", ns)
            if title_el is not None and title_el.text:
                title = title_el.text
            if creator_el is not None and creator_el.text:
                author = creator_el.text
            if desc_el is not None and desc_el.text:
                summary = BeautifulSoup(desc_el.text, "lxml").get_text(" ", strip=True)
            manifest = {
                item.get("id"): item.get("href")
                for item in opf.findall(".//opf:manifest/opf:item", ns)
            }
            base = opf_name.rsplit("/", 1)[0] if "/" in opf_name else ""
            for itemref in opf.findall(".//opf:spine/opf:itemref", ns):
                href = manifest.get(itemref.get("idref"))
                if not href:
                    continue
                path = f"{base}/{href}" if base else href
                if path in names and path.endswith((".xhtml", ".html", ".htm")):
                    html_names.append(path)
        if not html_names:
            html_names = [n for n in names if n.endswith((".xhtml", ".html", ".htm"))]

        chapters: list[FetchedChapter] = []
        for name in html_names:
            raw = zf.read(name).decode("utf-8", errors="replace")
            soup = BeautifulSoup(raw, "lxml")
            heading = soup.find(["h1", "h2", "h3"])
            chapter_title = heading.get_text(" ", strip=True) if heading else f"Chapter {len(chapters) + 1}"
            # AO3 EPUBs include a title page; skip documents with almost no prose.
            paragraphs = html_to_paragraphs(raw)
            prose = " ".join(paragraphs)
            if len(prose) < 40:
                continue
            if chapter_title.lower() in {title.lower(), "title", "preface"} and len(prose) < 400:
                continue
            chapters.append(
                FetchedChapter(
                    index=len(chapters),
                    title=clean_whitespace(chapter_title) or f"Chapter {len(chapters) + 1}",
                    paragraphs=paragraphs,
                )
            )

    if not chapters:
        raise FetchError("The EPUB did not contain readable chapter text.", code="empty")
    return FetchedStory(
        url=url,
        title=clean_whitespace(title),
        author=clean_whitespace(author),
        source=source,
        summary=clean_whitespace(summary),
        chapters=chapters,
    )


def _fetch_ao3_html(url: str, work_id: str) -> FetchedStory:
    full_url = (
        f"https://archiveofourown.org/works/{work_id}"
        "?view_full_work=true&view_adult=true"
    )
    response = _http_get(full_url)
    if response.status_code == 404:
        raise FetchError("AO3 could not find that work.", code="not_found", status_code=404)
    if response.status_code >= 400:
        raise FetchError(f"AO3 returned HTTP {response.status_code}.", code="http_error")
    return parse_ao3_html(url, response.text)


def parse_ao3_html(url: str, page_html: str) -> FetchedStory:
    soup = BeautifulSoup(page_html, "lxml")
    title_el = soup.select_one("h2.title")
    title = title_el.get_text(" ", strip=True) if title_el else "Untitled"
    authors = [a.get_text(" ", strip=True) for a in soup.select("h3.byline a[rel='author'], a[rel='author']")]
    author = ", ".join(dict.fromkeys(authors)) or "Unknown"
    summary_el = soup.select_one("div.summary blockquote, div.summary")
    summary = summary_el.get_text(" ", strip=True) if summary_el else ""
    if summary.lower().startswith("summary"):
        summary = summary[7:].strip(" :")

    chapters: list[FetchedChapter] = []
    chapter_nodes = soup.select("#chapters > div.chapter, div.chapter")
    if not chapter_nodes:
        body = soup.select_one("#chapters div.userstuff, div.userstuff")
        if body:
            paragraphs = html_to_paragraphs(str(body))
            if paragraphs:
                chapters.append(FetchedChapter(index=0, title=title, paragraphs=paragraphs))
    else:
        seen: set[int] = set()
        for node in chapter_nodes:
            marker = id(node)
            if marker in seen:
                continue
            seen.add(marker)
            heading = node.select_one("h3.title, .chapter h3, h3")
            chapter_title = heading.get_text(" ", strip=True) if heading else f"Chapter {len(chapters) + 1}"
            chapter_title = re.sub(r"^Chapter\s+\d+\s*:\s*", "", chapter_title, flags=re.I).strip() or chapter_title
            body = node.select_one("div.userstuff")
            if not body:
                continue
            paragraphs = html_to_paragraphs(str(body))
            if not paragraphs:
                continue
            chapters.append(
                FetchedChapter(
                    index=len(chapters),
                    title=clean_whitespace(chapter_title),
                    paragraphs=paragraphs,
                )
            )

    if not chapters:
        raise FetchError("AO3 page loaded, but no chapter text was found.", code="empty")
    return FetchedStory(
        url=url,
        title=clean_whitespace(title),
        author=clean_whitespace(author),
        source="archiveofourown.org",
        summary=clean_whitespace(summary),
        chapters=chapters,
    )


def story_from_text(title: str, text: str, author: str = "Unknown") -> FetchedStory:
    paragraphs = paragraphs_from_plain(text)
    if not paragraphs or sum(len(p) for p in paragraphs) < 40:
        raise FetchError("Paste at least a short passage of the fic.", code="empty", status_code=400)
    clean_title = clean_whitespace(title) or "Pasted fic"
    return FetchedStory(
        url=f"pasted://{uuid.uuid4()}",
        title=clean_title,
        author=clean_whitespace(author) or "Unknown",
        source="pasted text",
        summary="",
        chapters=[FetchedChapter(index=0, title=clean_title, paragraphs=paragraphs)],
    )


def story_from_upload(filename: str, blob: bytes) -> FetchedStory:
    name = (filename or "import").lower()
    local_url = f"import://{uuid.uuid4()}"
    if name.endswith(".epub") or blob[:2] == b"PK":
        story = _story_from_epub(local_url, blob, source="imported file")
        story.url = local_url
        return story
    text = blob.decode("utf-8", errors="replace")
    if name.endswith((".html", ".htm", ".xhtml")) or "<html" in text[:500].lower() or "userstuff" in text:
        if "userstuff" in text and "archiveofourown" in text.lower():
            try:
                story = parse_ao3_html(local_url, text)
                story.url = local_url
                story.source = "imported file"
                return story
            except FetchError:
                pass
        paragraphs = html_to_paragraphs(text)
        if not paragraphs:
            raise FetchError("That HTML file did not contain readable chapter text.", code="empty", status_code=400)
        title = _import_title(filename)
        return FetchedStory(
            url=local_url,
            title=title,
            author="Unknown",
            source="imported file",
            summary="",
            chapters=[FetchedChapter(index=0, title=title, paragraphs=paragraphs)],
        )
    story = story_from_text(_import_title(filename), text)
    story.url = local_url
    story.source = "imported file"
    return story


def _import_title(filename: str) -> str:
    stem = (filename or "Imported fic").rsplit("/", 1)[-1]
    stem = re.sub(r"\.(epub|html|htm|xhtml|txt|md)$", "", stem, flags=re.I)
    return clean_whitespace(stem) or "Imported fic"
