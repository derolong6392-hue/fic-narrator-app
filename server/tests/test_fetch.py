from ficnarrator.fetch import (
    FetchError,
    _is_rate_limited,
    ao3_collection_name,
    ao3_series_id,
    ao3_work_id,
    blocked_message,
    canonical_ao3_url,
    login_required,
    looks_like_cloudflare,
    normalize_url,
    parse_ao3_html,
    parse_ao3_listing,
    story_from_text,
    story_from_upload,
)


AO3_PAGE = """
<html><body>
  <h2 class="title heading">A Small Lantern</h2>
  <h3 class="byline heading"><a rel="author" href="/users/willow/pseuds/willow">willow</a></h3>
  <div class="summary module">
    <h3 class="heading">Summary:</h3>
    <blockquote class="userstuff"><p>A quiet evening.</p></blockquote>
  </div>
  <div id="chapters">
    <div class="chapter">
      <h3 class="title">Chapter 1: The Path</h3>
      <div class="userstuff"><p>The path was wet with rain.</p><p>She kept walking.</p></div>
    </div>
    <div class="chapter">
      <h3 class="title">Chapter 2: Home</h3>
      <div class="userstuff"><p>Home was a yellow window.</p></div>
    </div>
  </div>
  <div id="footer">kudos comments</div>
</body></html>
"""


def test_normalize_url_adds_https():
    assert normalize_url("archiveofourown.org/works/123").startswith("https://")


def test_normalize_url_rejects_empty():
    try:
        normalize_url("  ")
        assert False, "expected FetchError"
    except FetchError as exc:
        assert exc.code == "invalid_url"


def test_ao3_work_id():
    assert ao3_work_id("https://archiveofourown.org/works/13167675/chapters/1") == "13167675"
    assert ao3_work_id("https://www.fanfiction.net/s/1/1") is None


def test_ao3_series_and_chapter_links():
    assert ao3_series_id("https://archiveofourown.org/series/4031788") == "4031788"
    assert canonical_ao3_url("https://archiveofourown.org/works/13167675/chapters/99") == (
        "https://archiveofourown.org/works/13167675"
    )
    assert ao3_collection_name("https://archiveofourown.org/collections/yuletide/works") == "yuletide"


def test_parse_ao3_series_listing_keeps_work_order():
    page = """
    <html><body>
      <div class="series home">
        <h2 class="heading">These Little Moments</h2>
        <dl class="series meta"><dd><a rel="author" href="/users/lark">Lark_1987</a></dd></dl>
      </div>
      <ul>
        <li class="work blurb group">
          <h4 class="heading"><a href="/works/111">The Sweetest Sound</a></h4>
        </li>
        <li class="work blurb group">
          <h4 class="heading"><a href="/works/222">Little Signs</a></h4>
        </li>
      </ul>
    </body></html>
    """
    listing = parse_ao3_listing(page)
    assert listing["title"] == "These Little Moments"
    assert [work["id"] for work in listing["works"]] == ["111", "222"]
    assert listing["works"][0]["title"] == "The Sweetest Sound"


def test_cloudflare_detection():
    assert looks_like_cloudflare(403, "Just a moment... cf-browser-verification", {"server": "cloudflare"})
    assert not looks_like_cloudflare(
        429,
        "The bot servers are currently overloaded, please try again later. You are seeing this page because our systems think you may be a robot.",
        {"server": "cloudflare"},
    )
    assert not looks_like_cloudflare(200, "<html>A normal story page</html>", {})
    assert not looks_like_cloudflare(429, "Retry later", {"server": "cloudflare", "cf-ray": "abc"})
    assert looks_like_cloudflare(403, "Just a moment... cf-browser-verification", {"server": "cloudflare"})


def test_plain_ao3_429_is_rate_limiting_not_cloudflare():
    overloaded = (
        "The bot servers are currently overloaded, please try again later. "
        "You are seeing this page because our systems think you may be a robot."
    )
    assert _is_rate_limited(429, overloaded)
    assert not looks_like_cloudflare(429, overloaded, {"server": "cloudflare", "cf-ray": "abc"})
    assert login_required(
        "https://archiveofourown.org/works/1",
        "Sorry, this work is only available to registered users of the Archive.",
    )
    assert login_required("https://archiveofourown.org/users/login", "<html></html>")


def test_fanfiction_net_block_message_names_the_site():
    message = blocked_message("https://www.fanfiction.net/s/123/1")
    assert "fanfiction.net" in message
    assert "Cloudflare" in message
    assert "Paste" in message


def test_blocked_sites_tell_the_user_to_paste_or_import():
    for url in (
        "https://www.fictionpress.com/s/1/1",
        "https://www.royalroad.com/fiction/1",
        "https://forums.spacebattles.com/threads/example.1/",
    ):
        message = blocked_message(url)
        assert "403" in message
        assert "import" in message.lower()


def test_pasted_text_becomes_a_chapter():
    story = story_from_text(
        "Zoo Night",
        "Maybe the nose only glows when the reindeer is awake, Mrs Hudson said.\n\nHow do you wake a reindeer?",
    )
    assert story.title == "Zoo Night"
    assert story.source == "pasted text"
    assert len(story.chapters) == 1
    assert "reindeer" in story.chapters[0].body


def test_imported_html_keeps_paragraphs():
    html = b"<html><body><h1>Saved Chapter</h1><p>The first line of the saved fic.</p><p>The second line follows it.</p></body></html>"
    story = story_from_upload("saved-chapter.html", html)
    assert story.source == "imported file"
    assert any(paragraph.startswith("The first line") for paragraph in story.chapters[0].paragraphs)
    assert any(paragraph.startswith("The second line") for paragraph in story.chapters[0].paragraphs)


def test_parse_ao3_html_extracts_chapters_without_chrome():
    story = parse_ao3_html("https://archiveofourown.org/works/1", AO3_PAGE)
    assert story.title == "A Small Lantern"
    assert story.author == "willow"
    assert len(story.chapters) == 2
    assert story.chapters[0].title == "The Path"
    assert story.chapters[0].paragraphs[0] == "The path was wet with rain."
    assert "kudos" not in story.chapters[0].body
