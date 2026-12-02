"""The device's behaviour, independent of Tk and hardware so it can be tested.

Flow (either order works):
  tap unknown sticker -> scan barcode   => item checked in
  scan barcode        -> tap sticker    => item checked in
  tap known sticker                     => item checked out (with Undo)
  tap unknown sticker -> No barcode     => pick a recent homemade name, scan
                                           its dish card, or "Something new"
"""
import time
from dataclasses import dataclass, field

from freezetag_pi.api import ApiError

PROMPT_TIMEOUT = 30   # seconds to wait for the second half of a check-in
MESSAGE_TIME = 4      # seconds a result stays on screen
UNDO_TIME = 8         # seconds the Undo button is offered after a check-out


@dataclass
class View:
    title: str
    subtitle: str = ""
    kind: str = "idle"          # idle | prompt | ok | removed | error
    buttons: list = field(default_factory=list)  # names: no_barcode, cancel, undo, new
    choices: list = field(default_factory=list)  # (product_id, name) quick picks


IDLE_VIEW = View("Tap a sticker", "or scan a barcode to add something")


class Controller:
    def __init__(self, api, clock=time.monotonic):
        self.api = api
        self.clock = clock
        self._reset()

    # --- state ---------------------------------------------------------------

    def _reset(self):
        self.pending_tag = None
        self.pending_barcode = None
        self.undo_item_id = None
        self.deadline = None
        self.view = IDLE_VIEW

    def _show(self, view, seconds):
        self.view = view
        self.deadline = self.clock() + seconds

    # --- events --------------------------------------------------------------

    def tick(self):
        """Call periodically; expires prompts and messages."""
        if self.deadline is not None and self.clock() >= self.deadline:
            self._reset()
        return self.view

    def on_tag(self, tag):
        if self.pending_barcode:
            barcode = self.pending_barcode
            self._reset()
            return self._check_in(tag, barcode=barcode)
        if self.pending_tag == tag:
            return self.view  # same sticker again while waiting; ignore
        self._reset()
        try:
            result = self.api.tap(tag)
        except ApiError as e:
            return self._error(e)
        if result["action"] == "removed":
            item = result["item"]
            self._show(View(f"Took out: {item['product']['name']}",
                            "Tap Undo if that was a mistake", "removed", ["undo"]), UNDO_TIME)
            self.undo_item_id = item["id"]
        else:
            self.pending_tag = tag
            self._show(View("New sticker", "Scan the barcode or dish card now", "prompt",
                            ["no_barcode", "cancel"]), PROMPT_TIMEOUT)
        return self.view

    def on_barcode(self, barcode):
        if self.pending_tag:
            tag = self.pending_tag
            self._reset()
            return self._check_in(tag, barcode=barcode)
        self._reset()
        self.pending_barcode = barcode
        self._show(View("Got the barcode", "Now tap the sticker", "prompt", ["cancel"]),
                   PROMPT_TIMEOUT)
        return self.view

    def on_button(self, name):
        if name == "cancel":
            self._reset()
        elif name == "no_barcode" and self.pending_tag:
            return self._offer_quick_picks()
        elif name == "new" and self.pending_tag:
            tag = self.pending_tag
            self._reset()
            return self._check_in(tag)
        elif name.startswith("pick:") and self.pending_tag:
            tag = self.pending_tag
            self._reset()
            return self._check_in(tag, product_id=int(name[5:]))
        elif name == "undo" and self.undo_item_id:
            item_id = self.undo_item_id
            self._reset()
            try:
                item = self.api.restore(item_id)
            except ApiError as e:
                return self._error(e)
            self._show(View(f"Put back: {item['product']['name']}", "", "ok"), MESSAGE_TIME)
        return self.view

    # --- helpers -------------------------------------------------------------

    def _offer_quick_picks(self):
        """After No barcode: one-tap buttons for recent homemade names. The
        sticker stays pending, so scanning a dish card here works too."""
        try:
            picks = self.api.quick_picks()
        except ApiError:
            picks = []  # don't block check-in on this; fall back to naming later
        if not picks:
            tag = self.pending_tag
            self._reset()
            return self._check_in(tag)
        self._show(View("What is it?", "Tap a name, or scan its dish card", "prompt",
                        ["new", "cancel"], [(p["id"], p["name"]) for p in picks]),
                   PROMPT_TIMEOUT)
        return self.view

    def _check_in(self, tag, barcode=None, product_id=None):
        try:
            result = self.api.check_in(tag, barcode=barcode, product_id=product_id)
        except ApiError as e:
            return self._error(e)
        name = result["item"]["product"]["name"]
        needs_name = name == "Unlabeled item" or name.startswith("Unknown item")
        sub = "Name it later in the app" if needs_name else ""
        self._show(View(f"Added: {name}", sub, "ok"), MESSAGE_TIME)
        return self.view

    def _error(self, e):
        self._show(View("Something went wrong", str(e), "error"), MESSAGE_TIME + 2)
        return self.view


class TagDebouncer:
    """The reader sees a sticker many times a second while it's held there.
    Report it once, and again only after it's been away for `gap` seconds."""

    def __init__(self, gap=1.5, clock=time.monotonic):
        self.gap = gap
        self.clock = clock
        self.last_tag = None
        self.last_seen = None

    def seen(self, tag):
        now = self.clock()
        fresh = tag != self.last_tag or self.last_seen is None or now - self.last_seen > self.gap
        self.last_tag, self.last_seen = tag, now
        return fresh
