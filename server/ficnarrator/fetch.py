from __future__ import annotations

import io
import json
import os
import re
import time
import uuid
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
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


def ao3_series_id(url: str) -> str | None:
    match = re.search(r"archiveofourown\.(?:org|gay)/series/(\d+)", url, re.I)
    return match.group(1) if match else None


def ao3_collection_name(url: str) -> str | None:
    match = re.search(r"archiveofourown\.(?:org|gay)/collections/([^/?#]+)", url, re.I)
    if not match:
        return None
    name = match.group(1)
    if name.lower() in {"works", "bookmarks"}:
        return None
    return name


def canonical_ao3_url(url: str) -> str:
    """Chapter links name one chapter. The library stores the whole work."""
    work_id = ao3_work_id(url)
    if work_id and re.search(r"/works/\d+/chapters/\d+", url, re.I):
        return f"https://archiveofourown.org/works/{work_id}"
    series_id = ao3_series_id(url)
    if series_id:
        return f"https://archiveofourown.org/series/{series_id}"
    collection = ao3_collection_name(url)
    if collection:
        return f"https://archiveofourown.org/collections/{collection}"
    return url


def looks_like_cloudflare(status_code: int, body: str, headers: dict[str, str] | None = None) -> bool:
    headers = {k.lower(): v for k, v in (headers or {}).items()}
    server = headers.get("server", "").lower()
    sample = body[:8000].lower()
    # AO3 returns HTTP 429 with "bot servers are currently overloaded" and "think you may be a robot".
    # That page is rate limiting. A Cloudflare challenge is a separate interstitial.
    if status_code == 429:
        return False
    if any(marker in sample for marker in CLOUDFLARE_MARKERS):
        return True
    if status_code in {403, 503} and ("cloudflare" in server or "cf-ray" in headers):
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
    if status_code == 429 or "too many requests" in sample or "retry later" in sample:
        return True
    return "bot servers are currently overloaded" in sample and "try again later" in sample


def login_required(url: str, body: str) -> bool:
    if "/users/login" in (url or ""):
        return True
    sample = body[:8000].lower()
    return (
        "only available to registered users" in sample
        or "this work is only available to registered" in sample
        or "log in to view this" in sample
        or "you must be logged in" in sample
    )


def login_required_message() -> str:
    return (
        "AO3 says this page is only available to logged-in users. "
        "Add an AO3 username and password in settings on the PC. "
        "They stay on the PC and are used only to open an AO3 session."
    )


_fetch_progress = ""
_ao3_store: Path | None = None
_session = None
_last_ao3_request = 0.0
_AO3_GAP_SECONDS = 2.0


def fetch_progress() -> str:
    return _fetch_progress


def set_fetch_progress(message: str) -> None:
    global _fetch_progress
    _fetch_progress = message


def configure_ao3_store(path: Path) -> None:
    global _ao3_store
    _ao3_store = path


def load_ao3_login() -> dict[str, str]:
    if _ao3_store is None or not _ao3_store.exists():
        return {}
    try:
        data = json.loads(_ao3_store.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    username = str(data.get("username") or "").strip()
    password = str(data.get("password") or "")
    if not username or not password:
        return {}
    return {"username": username, "password": password}


def save_ao3_login(username: str, password: str) -> None:
    if _ao3_store is None:
        raise FetchError("AO3 login storage is not ready.", code="config", status_code=500)
    _ao3_store.parent.mkdir(parents=True, exist_ok=True)
    payload = {"username": username.strip(), "password": password}
    _ao3_store.write_text(json.dumps(payload), encoding="utf-8")
    try:
        os.chmod(_ao3_store, 0o600)
    except OSError:
        pass
    _reset_session()


def clear_ao3_login() -> None:
    if _ao3_store is not None and _ao3_store.exists():
        _ao3_store.unlink()
    _reset_session()


def _reset_session() -> None:
    global _session
    _session = None


class _Response:
    def __init__(self, status_code: int, headers: dict, content: bytes, url: str):
        self.status_code = status_code
        self.headers = headers
        self.content = content
        self.url = url

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")


def _headers() -> dict[str, str]:
    return {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/epub+zip,*/*",
        "Accept-Language": "en-US,en;q=0.9",
    }


def _client():
    global _session
    if _session is None:
        try:
            import cloudscraper

            _session = cloudscraper.create_scraper()
        except ImportError:
            _session = httpx.Client(follow_redirects=True, timeout=45.0)
        _session.headers.update(_headers())
    return _session


def _pace(url: str) -> None:
    global _last_ao3_request
    if "archiveofourown." not in url:
        return
    wait = _AO3_GAP_SECONDS - (time.time() - _last_ao3_request)
    if wait > 0:
        time.sleep(wait)
    _last_ao3_request = time.time()


def _countdown(seconds: int, template: str) -> None:
    seconds = max(1, int(seconds))
    end = time.time() + seconds
    while True:
        left = max(0, int(round(end - time.time())))
        set_fetch_progress(template.format(left))
        if left <= 0:
            break
        time.sleep(min(1.0, max(0.05, end - time.time())))


def _retry_wait(response: _Response | None, attempt: int) -> int:
    retry_after = ""
    if response is not None:
        retry_after = str(response.headers.get("Retry-After") or response.headers.get("retry-after") or "")
    if retry_after.isdigit():
        return max(1, min(int(retry_after), 120))
    return min(120, 4 * (2 ** attempt))


def _raw_get(url: str) -> _Response:
    _pace(url)
    raw = _client().get(url, headers=_headers(), timeout=45)
    return _Response(raw.status_code, dict(raw.headers), raw.content, str(raw.url))


def ao3_login(username: str | None = None, password: str | None = None) -> None:
    creds = load_ao3_login()
    username = (username or creds.get("username") or "").strip()
    password = password if password is not None else creds.get("password") or ""
    if not username or not password:
        raise FetchError(login_required_message(), code="login_required", status_code=401)
    set_fetch_progress("Signing in to AO3…")
    page = _raw_get("https://archiveofourown.org/users/login")
    soup = BeautifulSoup(page.text, "lxml")
    token_el = soup.select_one("input[name='authenticity_token']")
    token = token_el.get("value") if token_el else ""
    if not token:
        raise FetchError("AO3 login page did not include a sign-in token.", code="login_failed", status_code=502)
    _pace("https://archiveofourown.org/users/login")
    raw = _client().post(
        "https://archiveofourown.org/users/login",
        data={
            "authenticity_token": token,
            "user[login]": username,
            "user[password]": password,
            "user[remember_me]": "1",
            "commit": "Log In",
        },
        headers=_headers(),
        timeout=45,
    )
    body = raw.content.decode("utf-8", errors="replace").lower()
    if raw.status_code >= 400 or "incorrect" in body or "/users/login" in str(raw.url) and "log out" not in body:
        if "log out" not in body and "logout" not in body:
            raise FetchError("AO3 did not accept that username or password.", code="login_failed", status_code=401)
    set_fetch_progress("Signed in to AO3.")


def _http_get(url: str, attempts: int = 5) -> _Response:
    """Fetch a page with a browser User-Agent.

    HTTP 429 is retried with Retry-After or exponential backoff. A Cloudflare
    challenge is reported separately from rate limiting and from a login wall.
    """
    last_error: Exception | None = None
    logged_in = False
    for attempt in range(attempts):
        try:
            response = _raw_get(url)
        except Exception as exc:
            last_error = exc
            _countdown(min(30, 2 ** attempt), "Could not reach the site, retrying in {}s")
            continue
        sample = ""
        content_type = response.headers.get("content-type", "") or response.headers.get("Content-Type", "")
        if "html" in content_type or "text" in content_type or response.content[:1] in {b"<", b"T"}:
            sample = response.text
        if looks_like_cloudflare(response.status_code, sample, response.headers):
            last_error = FetchError(blocked_message(url), code="blocked", status_code=502)
            if attempt >= 1:
                raise last_error
            _countdown(3, "AO3 showed a browser check, retrying in {}s")
            continue
        if _is_rate_limited(response.status_code, sample):
            wait = _retry_wait(response, attempt)
            last_error = FetchError(
                f"AO3 is rate-limiting, retrying in {wait}s",
                code="rate_limited",
                status_code=429,
            )
            if attempt >= attempts - 1:
                raise FetchError(rate_limited_message(url), code="rate_limited", status_code=429)
            _countdown(wait, "AO3 is rate-limiting, retrying in {}s")
            continue
        if response.status_code == 403:
            raise FetchError(blocked_message(url), code="blocked", status_code=502)
        if login_required(response.url, sample):
            if not logged_in and load_ao3_login():
                ao3_login()
                logged_in = True
                continue
            raise FetchError(login_required_message(), code="login_required", status_code=401)
        return response
    if isinstance(last_error, FetchError):
        raise last_error
    raise FetchError(f"Could not reach {site_name(url)}: {last_error}", code="network", status_code=502)


def fetch_story(url: str) -> FetchedStory:
    url = canonical_ao3_url(normalize_url(url))
    set_fetch_progress("Fetching the link…")
    try:
        return _fetch_story_with_retries(url)
    finally:
        set_fetch_progress("")


def _fetch_story_with_retries(url: str) -> FetchedStory:
    last_rate_limit: FetchError | None = None
    for attempt, delay in enumerate((0, 4, 12, 24)):
        if delay:
            _countdown(delay, "AO3 is rate-limiting, retrying in {}s")
        try:
            if ao3_series_id(url):
                return _fetch_ao3_series(url)
            if ao3_collection_name(url):
                return _fetch_ao3_collection(url)
            return _fetch_story_once(url)
        except FetchError as exc:
            if exc.code == "rate_limited" or "429" in exc.message:
                last_rate_limit = exc if exc.code == "rate_limited" else FetchError(
                    rate_limited_message(url), code="rate_limited", status_code=429
                )
                if attempt < 3:
                    continue
                raise last_rate_limit from exc
            raise
    raise last_rate_limit or FetchError(rate_limited_message(url), code="rate_limited", status_code=429)


def _fetch_story_once(url: str) -> FetchedStory:
    errors: list[str] = []
    work_id = ao3_work_id(url)
    if work_id:
        # One full-work page is enough, and it keeps AO3 request spacing under our control.
        for fallback in (_fetch_ao3_html, _fetch_ao3_epub):
            try:
                story = fallback(url, work_id)
                if story.chapters:
                    return story
                errors.append(f"{fallback.__name__} returned no chapter text.")
            except FetchError as exc:
                if exc.code in {"rate_limited", "login_required", "blocked"}:
                    raise
                errors.append(exc.message)
            except Exception as exc:
                errors.append(str(exc))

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
        if "429" in lowered or "too many requests" in lowered or "retry later" in lowered:
            raise FetchError(rate_limited_message(url), code="rate_limited", status_code=429) from exc
        if "registered users" in lowered or "log in" in lowered:
            raise FetchError(login_required_message(), code="login_required", status_code=401) from exc
        if "cloudflare" in lowered or "captcha" in lowered or ("403" in lowered and "429" not in lowered):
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


def parse_ao3_listing(page_html: str) -> dict[str, Any]:
    """Read a series or collection page: title, creator, ordered work ids, next page."""
    soup = BeautifulSoup(page_html, "lxml")
    heading = soup.select_one("div.series h2.heading, div.collection h2.heading, h2.heading")
    title = heading.get_text(" ", strip=True) if heading else "Untitled"
    authors = [a.get_text(" ", strip=True) for a in soup.select("dl.series a[rel='author'], a[rel='author']")]
    author = ", ".join(dict.fromkeys(authors)) or "Unknown"
    works: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in soup.select("li.work, li.blurb"):
        anchor = item.select_one("h4.heading a[href*='/works/']")
        if anchor is None:
            continue
        href = anchor.get("href") or ""
        match = re.search(r"/works/(\d+)", href)
        if not match or match.group(1) in seen:
            continue
        seen.add(match.group(1))
        works.append({"id": match.group(1), "title": clean_whitespace(anchor.get_text(" ", strip=True))})
    if not works:
        for anchor in soup.select("a[href*='/works/']"):
            href = anchor.get("href") or ""
            match = re.search(r"/works/(\d+)$", href.split("?")[0])
            if not match or match.group(1) in seen:
                continue
            label = clean_whitespace(anchor.get_text(" ", strip=True))
            if not label or label.lower() in {"works", "entire work"}:
                continue
            seen.add(match.group(1))
            works.append({"id": match.group(1), "title": label})
    next_link = soup.select_one("ol.pagination li.next a, a[rel='next']")
    next_href = next_link.get("href") if next_link else None
    return {"title": title, "author": author, "works": works, "next": next_href}


def _listing_pages(start_url: str, limit: int | None = None) -> tuple[str, str, list[dict[str, str]], bool]:
    url = start_url
    title = "Untitled"
    author = "Unknown"
    works: list[dict[str, str]] = []
    seen: set[str] = set()
    truncated = False
    for _page in range(30):
        response = _http_get(url)
        if response.status_code == 404:
            raise FetchError("AO3 could not find that series or collection.", code="not_found", status_code=404)
        if response.status_code >= 400:
            raise FetchError(f"AO3 returned HTTP {response.status_code}.", code="http_error")
        listing = parse_ao3_listing(response.text)
        if listing["title"] and listing["title"] != "Untitled":
            title = listing["title"]
        if listing["author"] and listing["author"] != "Unknown":
            author = listing["author"]
        for work in listing["works"]:
            if work["id"] in seen:
                continue
            seen.add(work["id"])
            works.append(work)
            if limit is not None and len(works) >= limit:
                more_on_page = listing["works"][-1]["id"] != work["id"]
                return title, author, works, bool(listing["next"]) or more_on_page
        next_href = listing["next"]
        if not next_href:
            break
        if next_href.startswith("/"):
            next_href = "https://archiveofourown.org" + next_href
        url = next_href
        time.sleep(1.5)
    else:
        truncated = True
    return title, author, works, truncated


def _combine_works(url: str, title: str, author: str, works: list[dict[str, str]], kind: str, truncated: bool) -> FetchedStory:
    if not works:
        raise FetchError(f"That AO3 {kind} does not list any works.", code="empty", status_code=404)
    chapters: list[FetchedChapter] = []
    failures: list[str] = []
    for index, work in enumerate(works):
        set_fetch_progress(f"Fetching work {index + 1} of {len(works)}: {work['title'] or work['id']}")
        work_url = f"https://archiveofourown.org/works/{work['id']}"
        try:
            story = _fetch_story_once(work_url)
        except FetchError as exc:
            if exc.code == "rate_limited":
                raise
            failures.append(f"{work['title'] or work['id']}: {exc.message}")
            continue
        work_title = story.title or work["title"] or f"Work {index + 1}"
        for chapter in story.chapters:
            label = chapter.title
            if len(story.chapters) == 1 and label.lower() in {work_title.lower(), "chapter 1"}:
                label = work_title
            else:
                label = f"{work_title} — {label}"
            chapters.append(
                FetchedChapter(index=len(chapters), title=label, paragraphs=chapter.paragraphs)
            )
    if not chapters:
        detail = " ".join(failures) or "No chapter text was found."
        raise FetchError(f"Could not read the works in that {kind}. {detail}", code="extract_failed")
    count = len(works)
    noun = "work" if count == 1 else "works"
    summary = f"{count} {noun}"
    if truncated:
        summary += f". Only the first {count} works were added"
    if failures:
        summary += ". Skipped: " + "; ".join(failures[:4])
    return FetchedStory(
        url=url,
        title=clean_whitespace(title),
        author=clean_whitespace(author),
        source="archiveofourown.org",
        summary=summary,
        chapters=chapters,
    )


def _fetch_ao3_series(url: str) -> FetchedStory:
    series_id = ao3_series_id(url)
    page = f"https://archiveofourown.org/series/{series_id}?view_adult=true"
    title, author, works, truncated = _listing_pages(page)
    return _combine_works(url, title, author, works, "series", truncated)


def _fetch_ao3_collection(url: str) -> FetchedStory:
    name = ao3_collection_name(url)
    page = f"https://archiveofourown.org/collections/{name}/works?view_adult=true"
    # Collections can be very large. Keep one library entry, and say when the list was cut.
    title, author, works, truncated = _listing_pages(page, limit=25)
    if title == "Untitled":
        title = name or "Collection"
    return _combine_works(url, title, author, works, "collection", truncated)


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
