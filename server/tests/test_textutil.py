from ficnarrator.textutil import approval_preview_text, chunk_paragraphs, html_to_paragraphs, prepare_tts_text, split_long_paragraph


def test_html_to_paragraphs_strips_ui_and_keeps_prose():
    html = """
    <html><body>
      <nav>Menu</nav>
      <div class="userstuff">
        <p>First paragraph of the story.</p>
        <p>Second paragraph, with <em>emphasis</em>.</p>
      </div>
      <script>alert(1)</script>
    </body></html>
    """
    paragraphs = html_to_paragraphs(html)
    assert paragraphs[0] == "First paragraph of the story."
    assert "Second paragraph" in paragraphs[1]
    assert all("Menu" not in p and "alert" not in p for p in paragraphs)


def test_chunk_paragraphs_tracks_paragraph_span():
    paragraphs = [
        "Short one.",
        "Short two.",
        "A much longer paragraph. " * 40,
    ]
    chunks = chunk_paragraphs(paragraphs, max_chars=120)
    assert chunks
    assert chunks[0].paragraph_start == 0
    assert chunks[-1].paragraph_end == 2
    assert all(chunk.text for chunk in chunks)
    rebuilt = " ".join(chunk.text for chunk in chunks)
    assert "Short one." in rebuilt
    assert "Short two." in rebuilt


def test_split_long_paragraph_respects_sentences():
    text = "One sentence here. Two sentence here. Three sentence here."
    parts = split_long_paragraph(text, max_chars=25)
    assert len(parts) >= 2
    assert all(len(part) <= 40 for part in parts)
    assert parts[0].endswith(".")


def test_split_keeps_quoted_dialogue_together_until_the_limit():
    text = (
        "“Maybe the nose only glows when the reindeer’s awake,” Mrs Hudson said. "
        "“How do you wake a reindeer?” Mrs Turner asked."
    )
    parts = split_long_paragraph(text, max_chars=80)
    assert len(parts) == 2
    assert parts[0].startswith("“Maybe")
    assert "Mrs Hudson said." in parts[0]
    assert parts[1].startswith("“How do you")


def test_long_sentence_splits_on_clauses_before_words():
    text = "They walked to the gate, and the lantern swung once, and the snow kept falling over the quiet yard."
    parts = split_long_paragraph(text, max_chars=48)
    assert len(parts) >= 2
    assert all(len(part) <= 48 for part in parts)
    assert parts[0].endswith(",")


def test_prepare_tts_text_normalizes_quotes_and_dashes():
    text = prepare_tts_text("“Don’t stop,” she said — then waited…")
    assert "“" not in text and "”" not in text
    assert "Do not stop" in text
    assert "—" not in text


def test_approval_preview_uses_the_opening_sentences():
    paragraphs = [
        "The path was wet with rain. She kept walking toward the yellow window.",
        "Later the house was quiet, and the kettle began to sing on the stove. " * 8,
    ]
    preview = approval_preview_text(paragraphs, target_chars=80, max_chars=160)
    assert preview.startswith("The path was wet with rain.")
    assert "Later the house" not in preview or len(preview) <= 160
    noted = approval_preview_text(
        ["Author's Note:\nWritten for a friend.", "The path was wet with rain. She kept walking."],
        target_chars=80,
        max_chars=160,
    )
    assert noted.startswith("The path was wet with rain.")
    assert "Author's Note" not in noted


def test_prepare_tts_text_expands_contractions_and_possessives():
    text = prepare_tts_text("We'll visit the designer's well-made shop. It's ready.")
    assert "We will visit" in text
    assert "designers" in text
    assert "well made" in text
    assert "It is ready" in text
    assert "'" not in text
