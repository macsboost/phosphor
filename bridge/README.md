# Phosphor ESP32 bridge 1.2.0

The ESP32 serves the Phosphor controller and drives the VFD on UART1. Use a browser to edit a [power-up playlist](../README.md#play-automatically-on-power-up) or take live control. After saving, the ESP32 loops the show from flash and fetches weather and headlines over Wi-Fi. Ordinary animation continues offline.

## Upgrading a saved show

**Flashing erases the show, Wi-Fi settings and pairing token.** If you have a show on bridge 1.1.0, take these steps first.

1. Open the current device controller, enter its token and select **Load settings**. Keep that tab open for reference. Record your display profile, pin, playlist, messages and feed coordinates. Save any other files you need from the board separately.
2. Install the new image and repeat USB setup. Use **Open controller** to open the updated editor in a new tab with the new token. Verify the page says **Phosphor 3.2**. Reload if an older copy appears.
3. The same browser at the same IP may restore many preferences. If the IP has changed, copy your choices from the original tab. Check the coordinates even if other controls look right. Browser location fields reset on reload.
4. Check **Weather** and **News** as desired in **Playlist & display**, enable **Live feeds**, and choose your Wi-Fi status options. Click **Save to ESP32** in the new tab so the board receives live ticker instructions. The original 3.1 editor generates recorded tickers.

## Installation

1. Pick a supported board with at least 4 MiB of standard SPI flash. The images use the [generic ESP32-C3](https://micropython.org/download/ESP32_GENERIC_C3/) runtime for revision 0.3 or newer or the [generic ESP32-S3](https://micropython.org/download/ESP32_GENERIC_S3/) runtime. They use no external PSRAM. Check the module markings and avoid octal flash, secure-boot or flash-encrypted boards for these images.
2. Use a USB data cable and open [the installer](https://macsboost.github.io/phosphor/install.html) in desktop Chrome or Edge. [Keep a copy of your settings](#upgrading-a-saved-show) before flashing. Close other serial programs. If the bootloader cannot connect, hold BOOT, tap RESET or EN, then release BOOT and retry the installer.
3. After flashing, restart the board and reconnect in the USB setup step. Native USB can reappear under a different port name. Choose a secured 2.4 GHz Wi-Fi network, enter its credentials and select the TX pin. Leave the board powered while it joins. The address comes from DHCP and may change after a reboot. A DHCP reservation can keep it stable.
4. Open the returned address in a browser on the same trusted network. Use the pairing token from USB setup and select the matching profile, layout, baud and serial framing. The server accepts a single controller at a time. Start with a short text message. A successful ACK confirms UART transmission only.
5. Select **Save to ESP32** to enable automatic playback. Once saved, the board needs power and its display connection to play. Reconnect over USB to find its IP, rotate the pairing token by resetting configuration, or change networks. Reflash to update the embedded copy of Phosphor.

The controller uses plain HTTP and the [VFD/IP v1](../PROTOCOL.md) endpoint uses plain WebSocket. The token and display data can be observed on the network. Use an isolated, trusted LAN and never expose ports 80 or 81 to the internet. Outbound HTTPS feed requests need no port forwarding. Browser features that require HTTPS, such as microphone or Web Serial access, may be unavailable from the board's HTTP page. Network credentials and the token are stored in unencrypted flash. Treat the board and both setup interfaces as trusted.

## Playback and recovery

The first successful save enables power-up playback. The player streams one record at a time. It renders the two clocks and enabled live tickers locally. IEE animates clock digits directly. The **Custom characters** option enables pixel animation, animated clocks and smooth tickers on supported Epson, Matrix Orbital and Noritake profiles. It defaults to on. IEE always uses custom characters. Generic ANSI and text mode scroll by character and show clocks as plain digits. See [display capabilities](../README.md#custom-characters).

Time sync uses the browser timestamp on authenticated login and periodically polls Cloudflare NTP while online. Daytime brightness applies until the time is known. The board stores the UTC offset at save time. Save again when the offset changes, such as after a daylight saving change.

The filesystem is 2 MiB on both images. The controller reports space after reserving the active show, system files and 16 spare flash blocks. A canceled or interrupted upload leaves the old show available. At boot the player discards unfinished uploads, checks the saved CRC and reinitializes the display. Use **Storage** to check for a playback error. If a show is damaged, save again or clear it. **Go live** pauses standalone playback and the show restarts when the live connection ends. A lost connection may take up to the session timeout to detect.

## Wi-Fi status and the BOOT button

Open **Display & connection → Standalone playback** on the device controller. Under **Wi-Fi status**, choose either or both options, then click **Save to ESP32**.

| Option | Default | Behavior |
| --- | --- | --- |
| At power-up | Off | Shows network status before the first scene on each boot. |
| Short BOOT press | On | Tap and release BOOT while the board is running. The firmware accepts a press lasting 50–1,000 ms. |

Use **Show Wi-Fi** to try the display with a saved show or during live control. A two-row VFD cycles through the connection state and SSID, signal bars with RSSI in dBm and the 2.4 GHz channel, then the board's LAN IP address. Long network names scroll. One-row displays show the fields in sequence. Four-row displays show them together. If Wi-Fi is down, look for a connection or setup message. An address assigned late can stay visible a little longer. The sequence takes about eight seconds, then standalone playback restarts the interrupted scene.

The button input is active low on [ESP32-C3 GPIO9](https://docs.espressif.com/projects/esptool/en/latest/esp32c3/advanced-topics/boot-mode-selection.html) and [ESP32-S3 GPIO0](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/boot-mode-selection.html). Check your board's BOOT or FLASH button wiring. Holding this button during reset can start the serial bootloader. For status, press it only after startup. The screen can reveal the network name and local address to people nearby. It never shows the password or pairing token.

## Feed diagnostics

Click **Storage** on the ESP32 controller to check what the board is doing. **Refresh both** on the browser page refreshes the browser's own preview. The ESP32 uses the last saved source, coordinates and units. Its refresh schedule runs while the browser is closed.

| Outbound connection | Purpose |
| --- | --- |
| UDP 53 to the DHCP-provided DNS server | Resolve the selected feed hosts. |
| UDP 123 to Cloudflare NTP | Get a valid clock after power loss for certificate validation and local time. Authenticated controller login can also set the clock. |
| HTTPS 443 to `api.open-meteo.com` | Every 10 minutes, fetch current conditions, high, low, wind, humidity and precipitation probability when available. Coordinates are rounded to two decimals. Units are °F with mph or °C with km/h. |
| HTTPS 443 to `feeds.bbci.co.uk` or `hn.algolia.com` | Every 5 minutes, fetch up to 12 BBC RSS titles from the chosen section or Hacker News front-page titles. The board reads BBC directly. Browser preview uses RSS2JSON for BBC. |

The board checks the server certificate and hostname against a small set of trusted roots. There is no plain HTTP fallback for feeds. A provider certificate change may require a firmware update.

| Feed status | What to check |
| --- | --- |
| Off | Select the scene, enable **Live feeds**, and save. |
| Waiting / Updating | A request is queued or in progress. The next item uses the latest available data. |
| Live | The most recent fetch succeeded. The ticker finishes the current item before changing text. |
| No Wi-Fi | Check the SSID and local IP with the BOOT button. Verify Wi-Fi settings over USB. |
| Waiting for clock | Allow NTP or reconnect with a valid device token to set the time. |
| Check location / Check source | Correct the forecast coordinates or choose a listed source, then save again. |
| Cached / Retrying | Check DNS, internet access, HTTPS and provider availability. Failed requests retry after one minute while connected. |

The ticker labels old data **CACHE**. The cache lives in RAM, expires 30 minutes after a successful fetch and clears on reboot. If no usable item remains, the ticker shows the feed state. The board does not write each update to flash.

## Connect the display

Verify the exact module's supply, connector, wiring and electrical standard before making connections with power off. Power the VFD from its rated supply. Do not power it from a GPIO.

| Display input | Connection |
| --- | --- |
| 3.3 V compatible non-inverted serial logic | Connect ESP TX to display RX and connect the signal grounds. |
| Logic requiring 5 V | Use a suitable non-inverting logic-level translator between TX and RX. |
| RS-232 | Use a 3.3 V supply-compatible RS-232 transceiver, such as a [MAX3232](https://www.ti.com/product/MAX3232). Connect ESP TX to T1IN and T1OUT to display RX. Connect the appropriate signal grounds. Do not wire an RS-232 line directly to an ESP pin. |

The bridge only drives TX. There is no hardware handshaking, network readback or automatic discovery of the display type. Leave RX unwired. UART1 reserves GPIO5 as its RX input when TX is GPIO4, or GPIO4 when another TX pin is selected. The default TX pin is GPIO4. Choose only pins available on your particular board. Check the [Espressif C3 pinout](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32c3/esp32-c3-devkitm-1/user_guide.html) or [S3 pinout](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide.html).

| Chip | Allowed TX GPIOs |
| --- | --- |
| ESP32-C3 | 0, 1, 3, 4, 5, 6, 7, 10 |
| ESP32-S3 | 1–18, 21, 38–42, 47 |

## USB setup protocol

The 115200 baud, 8N1 UART0 console and native USB console share a single stream. Use one at a time. The C3 supports USB Serial/JTAG and the S3 uses native USB CDC. A board with a USB-UART converter may expose only UART0. Status replies, including the secret pairing token, are mirrored to the available consoles. Keep UART0 disconnected from the VFD.

Send one line of UTF-8 JSON followed by LF. Ignore boot logs while the board starts. These requests use example values.

```json
{"cmd":"status"}
{"cmd":"setup","ssid":"example-2GHz","password":"replace-me","tx":4}
```

SSID length is 1–32 UTF-8 bytes. Passphrases are 8–63 UTF-8 bytes. An accepted setup starts Wi-Fi association and returns an empty IP. Poll status every two seconds for the assigned IPv4 address. Disconnect the network controller before changing the Wi-Fi settings. An example status follows.

```json
{"bridge":"Phosphor","v":1,"chip":"ESP32-C3","tx":4,"ssid":"example-2GHz","token":"<32 lowercase hex characters>","ip":"192.168.1.42"}
```

An error has an `error` field. Sending `{"cmd":"reset"}` removes the saved show and stored bridge settings, returns `{"ok":true}` and reboots. The firmware generates a fresh token on the next startup. This configuration reset cannot guarantee secure flash erasure.

## Rebuild and test

Use Python 3.10+ with an isolated environment. From the repository root, run the following.

```sh
python -m venv .bridge-env
. .bridge-env/bin/activate
python -m pip install -r bridge/requirements.txt
python -m unittest discover -s bridge
node render.test.cjs
node glyphs.test.cjs
python bridge/build.py
```

The build downloads pinned MicroPython v1.26.1 binaries over HTTPS, checks each SHA-256 digest, validates both chip headers and compiles the bridge to portable MicroPython bytecode. It compresses the current Phosphor.html after enabling its embedded mode and packages selected Mozilla trust roots from [certifi](CERTIFI-LICENSE.txt). The script fixes a 2 MiB LittleFS partition at offset 0x200000 so larger boards use the same disk geometry. It remounts and compares the embedded files after writing each image. The source runtime and its [license notices](MICROPYTHON-LICENSE.txt) come from [MicroPython v1.26.1](https://github.com/micropython/micropython/tree/v1.26.1).

The default output is `firmware/esp32c3.bin`, `firmware/esp32s3.bin` and `firmware/SHA256SUMS`. Each 4 MiB merged image contains a bootloader at zero, partition table at 0x8000, application at 0x10000 and the web app filesystem. Flash the matching complete image at offset zero. The build never writes to a physical device.

The tests cover boot, checksum validation, canceled transfers, live handoff, clock frames, custom glyphs, ticker rendering, feed parsing, cache expiry and button timing. Loopback TCP connections with a simulated UART check pairing, origin restrictions, single-client ownership, masking, length limits, heartbeat, configuration validation and delayed acknowledgement until TX drains. This release has been tested in software only. Verify power-up, Wi-Fi, USB, BOOT, pin voltage levels and display behavior on your hardware.
