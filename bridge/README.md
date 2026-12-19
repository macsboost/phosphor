# Phosphor ESP32 bridge

The bridge runs the Phosphor web app on the ESP32 and transmits display bytes on UART1. It serves its own controller to avoid connecting directly from an HTTPS site to an insecure LAN WebSocket. Bridge 1.1.0 adds [power-up playlists](../README.md#play-automatically-on-power-up). The browser is needed to edit a show or control the VFD live. A saved show loops from flash with no browser or network connection.

## Installation

1. Pick a supported board with at least 4 MiB of standard SPI flash. The images use the [generic ESP32-C3](https://micropython.org/download/ESP32_GENERIC_C3/) runtime for revision 0.3 or newer or the [generic ESP32-S3](https://micropython.org/download/ESP32_GENERIC_S3/) runtime. They use no external PSRAM. Check the module markings and avoid octal flash, secure-boot or flash-encrypted boards for these images.
2. Use a USB data cable and open [the installer](https://macsboost.github.io/phosphor/install.html) in desktop Chrome or Edge. Flashing replaces the existing firmware and settings. Back up anything worth keeping first. Close other serial programs. If the bootloader cannot connect, hold BOOT, tap RESET or EN, then release BOOT and retry the installer.
3. After flashing, restart the board and reconnect in the USB setup step. Native USB can reappear under a different port name. Choose a secured 2.4 GHz Wi-Fi network, enter its credentials and select the TX pin. Leave the board powered while it joins. The address comes from DHCP and may change after a reboot. A DHCP reservation can keep it stable.
4. Open the returned address in a browser on the same trusted network. Use the pairing token from USB setup and select the matching profile, layout, baud and serial framing. The server accepts a single controller at a time. Start with a short text message. A successful ACK confirms UART transmission only.
5. Select **Save to ESP32** to enable automatic playback. Once saved, the board needs power and its display connection to play. Reconnect over USB to find its IP, rotate the pairing token by resetting configuration, or change networks. Reflash to update the embedded copy of Phosphor.

The controller uses plain HTTP and the [VFD/IP v1](../PROTOCOL.md) endpoint uses plain WebSocket. The token and display data can be observed on the network. Use an isolated, trusted LAN and never expose ports 80 or 81 to the internet. Browser features that require HTTPS, such as microphone or Web Serial access, may be unavailable from the board's HTTP page. Network credentials and the token are stored in unencrypted flash. Treat the board and both setup interfaces as trusted.

## Playback and recovery

The first successful save enables power-up playback. The browser encodes frames using the selected driver, then the player streams one record at a time. The two clocks render on the board. Time sync uses a browser timestamp on login and periodically polls Cloudflare NTP over UDP port 123 while online. Daytime brightness applies until the time is known. The board stores the UTC offset at save time. A cold boot can play ordinary scenes offline even if the time is unknown.

The filesystem is 2 MiB on both images. The controller reports space after reserving the active show, system files and 16 spare flash blocks. A canceled or interrupted upload leaves the old show available. At boot the player discards unfinished uploads, checks the saved CRC and reinitializes the display. Use **Storage** to check for a playback error. If a show is damaged, save again or clear it. **Go live** pauses standalone playback and the show restarts when the live connection ends. A lost connection may take up to the session timeout to detect.

A firmware reinstall or USB reset removes the stored show. To keep an editable copy before reinstalling, use **Load settings** and leave that tab open. Once the installer has configured Wi-Fi again, use the new token on the original tab if the board has the same IP and a compatible version. Settings are also stored locally by the editor, but some fields such as coordinates are specific to the current tab.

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
python bridge/build.py
```

The build downloads pinned MicroPython v1.26.1 binaries over HTTPS, checks each SHA-256 digest, validates both chip headers and compiles the bridge to portable MicroPython bytecode. It compresses the current Phosphor.html after enabling its embedded mode. The script fixes a 2 MiB LittleFS partition at offset 0x200000 so larger boards use the same disk geometry. It remounts and compares the embedded files after writing each image. The source runtime and its [license notices](MICROPYTHON-LICENSE.txt) come from [MicroPython v1.26.1](https://github.com/micropython/micropython/tree/v1.26.1).

The default output is `firmware/esp32c3.bin`, `firmware/esp32s3.bin` and `firmware/SHA256SUMS`. Each 4 MiB merged image contains a bootloader at zero, partition table at 0x8000, application at 0x10000 and the web app filesystem. Flash the matching complete image at offset zero. The build never writes to a physical device.

The playlist tests cover boot, checksum validation, canceled transfers, live handoff and clock frames. The local tests use actual loopback TCP connections with a simulated UART. They check pairing, origin restrictions, single-client ownership, masking, length limits, heartbeat, configuration validation and delayed acknowledgement until TX drains. Test boot, Wi-Fi, USB and pin voltage levels on your particular hardware before relying on the bridge.
