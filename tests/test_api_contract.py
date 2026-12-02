"""Run the device's real Api client and Controller against the real
freezetag-flask server, over HTTP, to catch drift between the two repos.

Skipped unless a freezetag-flask checkout is found (next to this repo, or at
FREEZETAG_FLASK_DIR) and its requirements are installed.
"""
import os
import sys
import threading
from pathlib import Path

import pytest

from freezetag_pi.api import Api, ApiError
from freezetag_pi.controller import Controller

FLASK_DIR = Path(os.environ.get(
    "FREEZETAG_FLASK_DIR", Path(__file__).resolve().parents[2] / "freezetag-flask"))
KEY = "test-key"


@pytest.fixture(scope="module")
def server_url(tmp_path_factory):
    if not (FLASK_DIR / "app" / "api.py").exists():
        pytest.skip(f"no freezetag-flask checkout at {FLASK_DIR}")
    sys.path.insert(0, str(FLASK_DIR))
    try:
        pytest.importorskip("flask_sqlalchemy")
        from werkzeug.serving import make_server
        from app import create_app, db
        from config import Config
    finally:
        sys.path.remove(str(FLASK_DIR))

    class TestConfig(Config):
        SQLALCHEMY_DATABASE_URI = "sqlite:///" + str(tmp_path_factory.mktemp("db") / "t.db")
        API_KEY = KEY
        BARCODE_LOOKUP = False

    flask_app = create_app(TestConfig)
    with flask_app.app_context():
        db.create_all()
    server = make_server("127.0.0.1", 0, flask_app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def test_full_flow_against_server(server_url):
    c = Controller(Api(server_url, KEY))

    # Tap a new sticker, then scan a barcode: checked in.
    assert c.on_tag("04A1B2C3").kind == "prompt"
    v = c.on_barcode("0123456789012")
    assert v.kind == "ok" and v.title == "Added: Unknown item (0123456789012)"
    assert v.subtitle == "Name it later in the app"

    # Tap it again: checked out, then Undo puts it back.
    v = c.on_tag("04A1B2C3")
    assert v.kind == "removed" and v.title == "Took out: Unknown item (0123456789012)"
    assert c.on_button("undo").title == "Put back: Unknown item (0123456789012)"

    # A leftover with no barcode.
    c.on_tag("04FFFFFF")
    assert c.on_button("no_barcode").title == "Added: Unlabeled item"

    # Scanning first onto a sticker that's already in use: the server's 409 shows.
    c.on_barcode("0123456789012")
    v = c.on_tag("04A1B2C3")
    assert v.kind == "error" and "409" in v.subtitle


def test_wrong_key_is_explained(server_url):
    with pytest.raises(ApiError, match="refused the API key"):
        Api(server_url, "wrong").tap("04A1B2C3")
    with pytest.raises(ApiError, match="refused the API key"):
        Api(server_url, None).tap("04A1B2C3")


def test_quick_picks_against_server(server_url):
    import requests
    requests.post(server_url + "/api/items", json={"tag": "0B0B0B01", "name": "Beef stew"},
                  headers={"X-API-Key": KEY}, timeout=5).raise_for_status()
    c = Controller(Api(server_url, KEY))
    c.on_tag("0B0B0B02")
    v = c.on_button("no_barcode")
    assert v.title == "What is it?" and "Beef stew" in [name for _, name in v.choices]
    pick = next(pid for pid, name in v.choices if name == "Beef stew")
    assert c.on_button(f"pick:{pick}").title == "Added: Beef stew"
