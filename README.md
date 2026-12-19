# Phosphor 1.3

Single-file Web Serial controller for a 20 × 2 IEE VFD. Open the downloaded Phosphor.html in desktop Chrome or Edge. No package installation or build step is needed.

## Connect

Use the same profile that worked in 1.2. For a new display, confirm IEE native mode, European font, 19200 baud and 8N1. Select Dot test and check the diagonal before trying animation. Keep the page visible and close other applications using the COM port. The browser asks you to choose the port. There is no serial readback.

The [stable-1.2 branch](https://github.com/macsboost/phosphor/tree/stable-1.2) preserves the hardware-tested release. The 1.3 scenes and brightness commands have been tested in software only.

## Controls

- **Clock** shows local 24-hour time and seconds. Minute changes roll in from the rightmost digit.
- **Spectrum** pairs ten frequency bands with falling peak markers. Click Microphone or Share audio and include a tab or system audio track. The browser may ask to share video as well. Phosphor uses only the audio track for analysis and never uploads it. Stop audio ends capture. The original Equalizer remains a synthetic animation.
- **Aquarium** uses two animated fish and two bubble streams.
- **Aircraft** starts with a labeled demo. Enter coordinates or use location, then click Start live. Requests go to [ADSB.lol](https://api.adsb.lol/docs) with the coordinates rounded to two decimals and the radius in nautical miles. The feed refreshes every 30 seconds and cycles through aircraft every six seconds. Distance is approximate. Coverage, browser cross-origin support and service availability vary. Stop feed returns to demo. For entertainment only.
- **Playlist** rotates the selected scenes at the chosen interval. Dot test stops rotation. Pause freezes animation while audio capture, flight refresh and scheduled brightness remain active.
- **Playlist & display** controls brightness and optional night hours in local time. Equal start and end times disable the night interval. Preferences are stored locally when supported. Audio, location, feed and serial access require explicit action each session.

## Design and tests

The 100 × 14 framebuffer uses ten custom patterns shared across forty cells. The 1.2 allocator releases visible cells before reprogramming their slots. Transfers are limited by the 1,920 bytes per second wire rate. Physical character gaps remain.

See the [IEE Century manual](https://www.vfdworld.com/techdocs/IEE_03602-122_2x20_VFD.pdf) sections 4.3, 4.5 and 4.6. Brightness uses 19h 30h FFh followed by 00h through 07h, sent only on change or resync.

Run `node test.cjs` from the repository root with Node.js 22 or later. The tests simulate both glyph mappings, serial updates, all minute transitions and selected controls. Real hardware, browser permissions and network availability require separate checks.
