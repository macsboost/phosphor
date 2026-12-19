# Phosphor 1.7

Single-file Web Serial controller for a 20 × 2 IEE VFD. Open the downloaded Phosphor.html in desktop Chrome or Edge. No package installation or build step is needed.

## Connect

Use the same profile that worked in 1.2. For a new display, confirm IEE native mode, European font, 19200 baud and 8N1. Select Dot test and check the diagonal before trying animation. Keep the page visible and close other applications using the COM port. The browser asks you to choose the port. There is no serial readback.

The [stable-1.2 branch](https://github.com/macsboost/phosphor/tree/stable-1.2) preserves the hardware-tested release. The 1.3 scenes and brightness commands have been tested in software only.

## Tickers

Weather and News are included in Playlist. Select a scene to play it immediately. Marquee, Weather and News move from the far right to the far left across all 100 dots of the bottom row. The top row shows the source and temperature, item count or time. Each step shifts by one dot. The layout checks all five alignments of each word and tries combinations of standard and narrow letters. At most nine cells need programmable glyphs at once, leaving one spare slot. More cells can carry exact matches from the built-in character set. Long tokens can split with a hyphen. The 20 cells cannot all display independent moving glyphs simultaneously. The glass has fixed gaps between character cells. Set the crawl to 8–20 pixels per second and leave the frame limit at 30 or higher. When bandwidth is tight, the crawl slows instead of jumping columns.

Weather and News finish the item in progress before rotating. Marquee resumes on the next visit. Choose Weather, news & scrolling for settings. Live feeds start automatically when shown and can be disabled. Refresh both fetches immediately.

- Weather uses [Open-Meteo](https://open-meteo.com/) with a 10-minute refresh while active. The default is Rock Hill, South Carolina. Coordinates control the forecast and reset after reload. Use my location requires permission. Only coordinates rounded to two decimals go to Open-Meteo.
- News checks every five minutes while active. Choose BBC US & Canada, World, Technology or Science via [RSS2JSON](https://rss2json.com/), or Hacker News via [Algolia](https://hn.algolia.com/). Headlines are limited to 220 characters each. Provider caching can affect freshness.
- On failure, the display marks previously fetched items CACHE and retries after one minute while active. Cached items expire after 30 minutes.

## Controls

- **Clock** shows local 24-hour time and seconds. Minute changes roll in from the rightmost digit.
- **Spectrum** uses 20 logarithmic bands from 45 Hz to 16 kHz, one per character column. Peak indicators default to on and the setting is saved locally. Each peak holds for 220 ms and then drops one internal level every 90 ms. Markers snap to the available rows and appear when separated from the bar. With peaks enabled the bars use stepped heights to leave room for the markers. Disable peaks for all 14 pixel heights. Click Microphone or Share audio and include a tab or system audio track. The browser may ask to share video as well. Phosphor uses only the audio track for analysis and never uploads it. Stop audio ends capture. The original Equalizer remains a synthetic animation.
- **Aquarium** uses two animated fish and two bubble streams.
- **Aircraft** starts with a labeled demo. Enter coordinates or use location, then click Start live. Requests go to [ADSB.lol](https://api.adsb.lol/docs) with the coordinates rounded to two decimals and the radius in nautical miles. The feed refreshes every 30 seconds and cycles through aircraft every six seconds. Distance is approximate. Coverage, browser cross-origin support and service availability vary. Stop feed returns to demo. For entertainment only.
- **Playlist** rotates the selected scenes at the chosen interval. Dot test stops rotation. Pause freezes animation while audio capture, flight refresh and scheduled brightness remain active.
- **Playlist & display** controls brightness and optional night hours in local time. Equal start and end times disable the night interval. Preferences are stored locally when supported. Audio, location, feed and serial access require explicit action each session.

## Font matching

The ticker uses the ASCII dot shapes and the two single-column vertical strokes from figure 3–4 of the [IEE Century specifications](https://www.vfdworld.com/techdocs/IEE_03602-122_2x20_VFD.pdf#page=13). Each byte records one column with bit zero at the top. A built-in code replaces a custom pattern only when all 35 dots match. The same chart drives the browser preview. Other animation scenes retain their original encoding. A display with different ROM glyphs can show differences during a substitution.

The built-in count under the display shows how many moving cells currently use nonblank ROM patterns. Zero is normal between matches. Extra word spacing is sometimes necessary because a pattern that fits a ROM glyph at one alignment can require a custom slot one step later.

## Design and tests

The 100 × 14 framebuffer uses ten custom patterns shared across forty cells. The 1.2 allocator releases visible cells before reprogramming their slots. Transfers are limited by the 1,920 bytes per second wire rate. Physical character gaps remain.

See the [IEE Century manual](https://www.vfdworld.com/techdocs/IEE_03602-122_2x20_VFD.pdf) sections 4.3, 4.5 and 4.6. Brightness uses 19h 30h FFh followed by 00h through 07h, sent only on change or resync.

Run `node test.cjs` from the repository root with Node.js 22 or later. The tests simulate both glyph mappings, serial updates, all minute transitions and selected controls. Real hardware, browser permissions and network availability require separate checks.
