"""PN532 over SPI, polled in a background thread. Tags go onto a queue."""
import logging
import threading
import time

from freezetag_pi.controller import TagDebouncer

log = logging.getLogger(__name__)


def uid_to_hex(uid):
    return bytes(uid).hex().upper()


class PN532Reader:
    def __init__(self, out_queue, cs_pin="D5"):
        import board
        import busio
        from adafruit_pn532.spi import PN532_SPI
        from digitalio import DigitalInOut

        spi = busio.SPI(board.SCK, board.MOSI, board.MISO)
        self.pn532 = PN532_SPI(spi, DigitalInOut(getattr(board, cs_pin)), debug=False)
        _, ver, rev, _ = self.pn532.firmware_version
        log.info("PN532 firmware %s.%s", ver, rev)
        self.pn532.SAM_configuration()
        self.queue = out_queue
        self.debouncer = TagDebouncer()

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            try:
                uid = self.pn532.read_passive_target(timeout=0.3)
            except Exception:  # SPI glitches shouldn't kill the thread
                log.exception("PN532 read failed")
                time.sleep(1)
                continue
            if uid is not None:
                tag = uid_to_hex(uid)
                if self.debouncer.seen(tag):
                    self.queue.put(tag)
