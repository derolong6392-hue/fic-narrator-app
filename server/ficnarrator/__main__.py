from __future__ import annotations

import os
import threading
import time
import webbrowser

import uvicorn

from ficnarrator.app import create_app
from ficnarrator.config import load_settings
from ficnarrator.pairing import print_pairing


def _open_browser(port: int) -> None:
    time.sleep(1.2)
    webbrowser.open(f"http://127.0.0.1:{port}")


def main() -> None:
    settings = load_settings()
    print_pairing(settings)
    print(f"  Desktop window: http://127.0.0.1:{settings.port}")
    print()
    if os.environ.get("FIC_NARRATOR_OPEN_BROWSER", "1") != "0":
        threading.Thread(target=_open_browser, args=(settings.port,), daemon=True).start()
    app = create_app(settings)
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="info")


if __name__ == "__main__":
    main()
