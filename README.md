# FreezeTag: the freezer device

A Raspberry Pi by the freezer with a PN532 NFC reader and a USB barcode scanner.
Every package gets an RFID sticker when it comes into the house.

| You do | The screen says |
|---|---|
| Tap a new sticker, then scan the barcode | **Added: Frozen Peas** |
| (or scan the barcode first, then tap the sticker) | |
| Tap a new sticker, then press **No barcode** (homemade food) | Buttons with your recent homemade names. Tap one: **Added: Beef stew** |
| …or scan the dish's printed card (from the server's **Dish cards** page) | **Added: Beef stew** |
| …or press **Something new** | **Added: Unlabeled item**. Name it later in the app |
| Tap a sticker that's already in the freezer | **Took out: Frozen Peas**, with an **Undo** button for 8 seconds |

Prompts time out after 30 seconds. The server is
[freezetag-server](https://github.com/riserperson/freezetag-server), at
https://freezetag.richardiserman.com. The device calls `POST /api/taps`, `POST /api/items`,
`POST /api/items/<id>/restore` and `GET /api/quick-picks`, each with
the header `X-API-Key: <FREEZETAG_API_KEY>`. The key lives only in
`~/.config/freezetag.env` on the Pi, never in this repo.

## Hardware

- Raspberry Pi 3 (B or B+) with Raspberry Pi OS, Lite or desktop (tested on Lite, Debian 13)
- 5" 800×480 HDMI touchscreen (the app is laid out for 800×480)
- Adafruit PN532 breakout wired for **SPI**
- USB barcode scanner in keyboard mode (most are, out of the box: it types the digits and presses Enter)
- NFC stickers: NTAG213/215 work well with the PN532. Stickers on foil or metal
  packaging read poorly; use "on-metal" tags there, or stick them on a label.

### Wiring the PN532 (SPI)

Set the board's mode switches to SPI. On both the Adafruit and the common red
"V3" boards that's **switch 1 OFF, switch 2 ON**, but check the silkscreen on yours.

| PN532 | Pi pin | Pi GPIO |
|---|---|---|
| VCC | 1 | 3.3V |
| GND | 6 | GND |
| SCK | 23 | GPIO11 (SCLK) |
| MISO | 21 | GPIO9 (MISO) |
| MOSI | 19 | GPIO10 (MOSI) |
| SS / NSS / SSEL | 29 | GPIO5 |

## Install on the Pi

```bash
sudo raspi-config nonint do_spi 0      # enable SPI
sudo raspi-config nonint do_blanking 1 # keep the screen on, then reboot
sudo apt install -y python3-venv python3-tk git
git clone https://github.com/riserperson/freezetag-pi.git ~/freezetag
cd ~/freezetag
python3 -m venv --system-site-packages venv   # system site packages so Tk is found
venv/bin/pip install -r requirements-pi.txt
mkdir -p ~/.config && cp deploy/freezetag.env.example ~/.config/freezetag.env
chmod 600 ~/.config/freezetag.env      # then paste in the API key
./run.sh                               # needs a display; Esc quits
```

### Start it at boot

**Raspberry Pi OS Lite** (no desktop, boots to a text login). Install just
enough X to show one window, log in automatically, and start the app:

```bash
sudo apt install -y --no-install-recommends xserver-xorg xinit x11-xserver-utils fonts-dejavu-core
sudo raspi-config nonint do_boot_behaviour B2     # console autologin
cp deploy/xinitrc ~/.xinitrc
[ -f ~/.bash_profile ] || echo '[ -f ~/.profile ] && . ~/.profile' > ~/.bash_profile
tail -n 4 deploy/bash_profile.snippet >> ~/.bash_profile
sudo reboot
```

The app restarts itself if it crashes. Esc quits to the text console; run
`startx` to bring it back. SSH logins are unaffected.

**Raspberry Pi OS with desktop:** use the autostart file instead (fix the path
in it if your user isn't `pi`), and turn on desktop autologin:

```bash
mkdir -p ~/.config/autostart
sed "s|/home/pi|$HOME|" deploy/freezetag.desktop > ~/.config/autostart/freezetag.desktop
sudo raspi-config nonint do_boot_behaviour B4
```

## Updating

One command, over SSH or on the Pi. It pulls the latest `main`, reinstalls
packages if the requirements changed, and restarts the app:

```bash
freezetag-update
```

Set it up once with:

```bash
sudo ln -sf ~/freezetag/deploy/update.sh /usr/local/bin/freezetag-update
```

## Testing without the hardware

```bash
FREEZETAG_READER=none FREEZETAG_URL=http://localhost:5000 FREEZETAG_API_KEY=... python -m freezetag_pi
```

Type `t:04A1B2C3` and press Enter to fake a tap. Type digits and press Enter to fake a barcode scan.

Unit tests (no Tk or hardware needed):

```bash
pip install requests pytest && python -m pytest
```

`tests/test_api_contract.py` also runs the real client against the real server
when a checkout of freezetag-flask is next to this one (or at
`FREEZETAG_FLASK_DIR`) and its requirements are installed. Otherwise it's skipped.
