from pathlib import Path

from ficnarrator.updates import clear_update_result, read_update_result, write_update_log


def test_update_result_round_trip(tmp_path: Path):
    result = tmp_path / "update-result.json"
    result.write_text('{"ok": false, "message": "The installer exited with code 1.", "url": "https://example.test/setup.exe"}', encoding="utf-8")
    payload = read_update_result(tmp_path)
    assert payload is not None
    assert payload["ok"] is False
    assert "code 1" in payload["message"]
    clear_update_result(tmp_path)
    assert read_update_result(tmp_path) is None


def test_update_log_appends(tmp_path: Path):
    write_update_log(tmp_path, "Download verified.")
    write_update_log(tmp_path, "Starting updater")
    text = (tmp_path / "update.log").read_text(encoding="utf-8")
    assert "Download verified." in text
    assert "Starting updater" in text
