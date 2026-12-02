import pytest

from freezetag_pi.api import ApiError
from freezetag_pi.controller import IDLE_VIEW, PROMPT_TIMEOUT, Controller, TagDebouncer
from freezetag_pi.reader import uid_to_hex


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class FakeApi:
    """Mimics the server: tags in the freezer are tracked in a dict."""

    def __init__(self):
        self.active = {}
        self.removed = {}
        self.next_id = 1
        self.fail = False
        self.picks = []          # [(product_id, name)] the server would offer
        self.picks_fail = False

    def _item(self, name):
        item = {"id": self.next_id, "product": {"name": name}}
        self.next_id += 1
        return item

    def tap(self, tag):
        if self.fail:
            raise ApiError("Can't reach the server.")
        if tag in self.active:
            item = self.active.pop(tag)
            self.removed[item["id"]] = (tag, item)
            return {"action": "removed", "item": item}
        return {"action": "unknown_tag", "tag": tag}

    def check_in(self, tag, barcode=None, product_id=None):
        if tag in self.active:
            raise ApiError("Tag is already on an item in the freezer. (409)")
        if product_id is not None:
            name = dict(self.picks)[product_id]
        else:
            name = {"111": "Frozen Peas", "FT000007": "Beef stew"}.get(
                barcode, f"Unknown item ({barcode})" if barcode else "Unlabeled item")
        item = self._item(name)
        self.active[tag] = item
        return {"item": item, "product_created": True}

    def quick_picks(self):
        if self.picks_fail:
            raise ApiError("Can't reach the server.")
        return [{"id": i, "name": n} for i, n in self.picks]

    def restore(self, item_id):
        tag, item = self.removed.pop(item_id)
        self.active[tag] = item
        return item


@pytest.fixture
def env():
    clock, api = Clock(), FakeApi()
    return Controller(api, clock), api, clock


def test_tap_then_scan_checks_in(env):
    c, api, _ = env
    v = c.on_tag("AA")
    assert v.kind == "prompt" and "no_barcode" in v.buttons
    v = c.on_barcode("111")
    assert v.title == "Added: Frozen Peas" and v.kind == "ok"
    assert "AA" in api.active


def test_scan_then_tap_checks_in(env):
    c, api, _ = env
    assert c.on_barcode("111").subtitle == "Now tap the sticker"
    assert c.on_tag("AA").title == "Added: Frozen Peas"


def test_tap_known_tag_checks_out_and_undo(env):
    c, api, _ = env
    c.on_tag("AA"); c.on_barcode("111")
    v = c.on_tag("AA")
    assert v.kind == "removed" and v.buttons == ["undo"]
    assert "AA" not in api.active
    v = c.on_button("undo")
    assert v.title == "Put back: Frozen Peas"
    assert "AA" in api.active


def test_no_barcode_button(env):
    c, _, _ = env
    c.on_tag("AA")
    v = c.on_button("no_barcode")
    assert v.title == "Added: Unlabeled item"
    assert v.subtitle == "Name it later in the app"


def test_prompt_times_out(env):
    c, _, clock = env
    c.on_tag("AA")
    clock.t += PROMPT_TIMEOUT + 1
    assert c.tick() == IDLE_VIEW
    # Barcode after timeout starts a new barcode-first flow instead.
    assert c.on_barcode("111").subtitle == "Now tap the sticker"


def test_cancel(env):
    c, api, _ = env
    c.on_tag("AA")
    assert c.on_button("cancel") == IDLE_VIEW
    c.on_barcode("111")
    assert c.pending_tag is None and not api.active


def test_same_tag_while_waiting_is_ignored(env):
    c, _, _ = env
    v1 = c.on_tag("AA")
    assert c.on_tag("AA") is v1
    # A different tag replaces the pending one.
    c.on_tag("BB")
    assert c.pending_tag == "BB"


def test_barcode_first_onto_tag_in_use_shows_error(env):
    c, _, _ = env
    c.on_tag("AA"); c.on_barcode("111")
    c.on_barcode("111")
    v = c.on_tag("AA")
    assert v.kind == "error" and "409" in v.subtitle


def test_server_unreachable(env):
    c, api, _ = env
    api.fail = True
    v = c.on_tag("AA")
    assert v.kind == "error" and "reach" in v.subtitle


def test_debouncer():
    clock = Clock()
    d = TagDebouncer(gap=1.5, clock=clock)
    assert d.seen("AA") is True
    for _ in range(10):           # held on the reader
        clock.t += 0.3
        assert d.seen("AA") is False
    clock.t += 2                  # taken away and tapped again
    assert d.seen("AA") is True
    assert d.seen("BB") is True


def test_uid_to_hex_is_zero_padded():
    # The old code produced "0x40xa" for [0x04, 0x0a], which is ambiguous.
    assert uid_to_hex(bytearray([0x04, 0x0A, 0xFF])) == "040AFF"


def test_no_barcode_offers_quick_picks(env):
    c, api, _ = env
    api.picks = [(7, "Beef stew"), (9, "Chili")]
    c.on_tag("AA")
    v = c.on_button("no_barcode")
    assert v.title == "What is it?" and v.choices == [(7, "Beef stew"), (9, "Chili")]
    assert v.buttons == ["new", "cancel"] and not api.active
    v = c.on_button("pick:9")
    assert v.title == "Added: Chili" and v.subtitle == ""
    assert api.active["AA"]["product"]["name"] == "Chili"


def test_something_new_names_it_later(env):
    c, api, _ = env
    api.picks = [(7, "Beef stew")]
    c.on_tag("AA"); c.on_button("no_barcode")
    v = c.on_button("new")
    assert v.title == "Added: Unlabeled item" and v.subtitle == "Name it later in the app"


def test_dish_card_scanned_on_pick_screen(env):
    c, api, _ = env
    api.picks = [(9, "Chili")]
    c.on_tag("AA"); c.on_button("no_barcode")
    assert c.on_barcode("FT000007").title == "Added: Beef stew"


def test_quick_picks_unavailable_falls_back(env):
    c, api, _ = env
    api.picks_fail = True
    c.on_tag("AA")
    assert c.on_button("no_barcode").title == "Added: Unlabeled item"


def test_pick_screen_times_out_and_cancels(env):
    c, api, clock = env
    api.picks = [(7, "Beef stew")]
    c.on_tag("AA"); c.on_button("no_barcode")
    clock.t += PROMPT_TIMEOUT + 1
    assert c.tick() == IDLE_VIEW
    assert c.on_button("pick:7") == IDLE_VIEW and not api.active
