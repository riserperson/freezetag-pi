"""Run with:  python -m freezetag_pi

Settings come from the environment. run.sh loads them from
~/.config/freezetag.env, so the API key never lives in the code:
  FREEZETAG_URL         server address (default https://freezetag.richardiserman.com)
  FREEZETAG_API_KEY     same value as FREEZETAG_API_KEY on the server (required)
  FREEZETAG_FULLSCREEN  1 on the Pi's screen (default 0)
  FREEZETAG_READER      pn532 (default) or none, to test with keyboard only
"""
import logging
import os
import queue

from freezetag_pi.api import Api
from freezetag_pi.controller import Controller
from freezetag_pi.ui import App

DEFAULT_URL = "https://freezetag.richardiserman.com"


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    url = os.environ.get("FREEZETAG_URL") or DEFAULT_URL
    key = os.environ.get("FREEZETAG_API_KEY")
    if not key:
        logging.warning("FREEZETAG_API_KEY is not set; the server will refuse every call")
    api = Api(url, key)
    logging.info("Using server %s", api.base)
    tags = queue.Queue()

    if os.environ.get("FREEZETAG_READER", "pn532") == "pn532":
        from freezetag_pi.reader import PN532Reader
        PN532Reader(tags).start()
    else:
        logging.info("No RFID reader; type t:<hex> and Enter to fake a tap")

    App(Controller(api), tags, fullscreen=os.environ.get("FREEZETAG_FULLSCREEN") == "1").run()


if __name__ == "__main__":
    main()
