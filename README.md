# Phosphor 4.0

[Open the controller](https://macsboost.github.io/phosphor/) · [Upgrade an ESP32](bridge/README.md#upgrading-a-saved-show) · [Fresh install](https://macsboost.github.io/phosphor/install.html) · [VFD/IP v1 specification](PROTOCOL.md)

Phosphor turns a serial VFD into an animation and text display. Use desktop Chrome or Edge for a direct USB serial connection or for installing the ESP32 bridge. The controller starts in preview with no hardware writes. No software installation is needed on the PC.

## Phosphor 4.0

[Download the offline kit](https://macsboost.github.io/phosphor/Phosphor-4-Offline.zip) · [Animation catalog](https://macsboost.github.io/phosphor/packs/catalog.json) · [Write a drawing script](SCRIPTING.md) · [Pack format](PACKS.md)

Choose **Play Packs** to see a 56-second reel on a fresh setup. **Packs → Installed** has Play and Download buttons for each scene. The seven files ship inside both the online and offline controller. Each has a dedicated slider plus playback speed, duration and a brightness cap. Existing 3.5 scene IDs and saved selections are preserved.

| Download | Motion | Slider |
| --- | --- | --- |
| [Breakbeat](https://macsboost.github.io/phosphor/packs/breakbeat.vfdpack) | Stick dancer with a headspin and one-arm freeze | Kick width |
| [Midnight Run](https://macsboost.github.io/phosphor/packs/midnight-run.vfdpack) | Ninja, somersault and throwing star | Scarf length |
| [Street Duel](https://macsboost.github.io/phosphor/packs/street-duel.vfdpack) | Two fighters with guards, a counter and health meters | Impact |
| [Fan Wall](https://macsboost.github.io/phosphor/packs/fan-wall.vfdpack) | Five synchronized cooling fans | Blade count |
| [Cross Breeze](https://macsboost.github.io/phosphor/packs/cross-breeze.vfdpack) | Oscillating desk fan with moving air ribbons | Airflow |
| [Seek & Spin](https://macsboost.github.io/phosphor/packs/seek-spin.vfdpack) | Hard drive spindle, actuator and readout | Seek range |
| [Inline Four](https://macsboost.github.io/phosphor/packs/inline-four.vfdpack) | Four linked pistons with a 1–3–4–2 firing order | Crank throw |

### Using Studio

- Search all scenes by name or category. Use the star to mark a favorite. **Time & brightness** expands additional settings for the current scene.
- Select **Add to playlist** beside the preview. Under **Playlist**, use the arrows to change order, **Choose scenes** to edit the full selection and **Play playlist** to start. Playing a group replaces the selection.
- **Packs → GitHub** accepts a GitHub Pages or raw.githubusercontent.com catalog or pack URL. Check for new packs on demand. **Import pack** accepts one or more local files. The previous version of a replacement is available with **Undo**. The catalog supplies file checksums. Only use sources you trust.
- **Packs → Create** opens a drawing editor. Try the included Pulse Train example. Preview validates every frame and the custom glyph budget. Install makes a scene available here and Download exports a shareable file. See the [script guide](SCRIPTING.md).
- **Export show** saves the queue, display profile, scene settings, messages, feed locations and exact selected packs to a portable .vfdshow. **Import show** restores them. Treat exported shows as private if they include personal messages or coordinates. They omit the Wi-Fi password and pairing token.

### Offline and ESP32 use

Choose **Offline → Save offline HTML** or extract the [portable ZIP](https://macsboost.github.io/phosphor/Phosphor-4-Offline.zip). Open Phosphor.html in a current desktop Chrome or Edge browser. No local server or earlier online visit is required. The ZIP includes the individual pack files, optional shortcuts and a loopback server for a stable address. See [START-HERE](portable/START-HERE.txt). The hosted controller also caches its entry pages in supported browsers. Use a downloaded copy for reliable offline use. Live feeds, firmware downloads and online catalogs require internet access.

Keep the tab open for direct serial control. For independent playback use **bridge 1.4.0**. On an existing 1.3.x board, use **Wi-Fi firmware update** from the board's own controller. Select **Load settings** before changing an existing show. Add packs and choose **Save to ESP32**. The controller renders the show locally, then the board plays the saved frames on boot. Import a portable show on the device page to transfer additional pack sources from another browser. Keep the file for future edits.

## Connect directly

1. Open **Display & connection**, or click the display badge above the preview. Choose the display family, physical layout, speed and framing. Settings must match the module's jumpers, switches or existing configuration. Phosphor changes the sender's UART settings. It does not reprogram the panel or identify it automatically.
2. For IEE, keep **IEE 036X2 · native**, choose the matching suffix, and use the European font. The default is 19,200 baud and 8N1. Start at 10 fps with **Originals → Dot test**. Check for a diagonal in each cell before using animation. For other panels, choose **Text board** and enter one line per physical row. Input beyond the selected layout is clipped. Reversed row order swaps the rows without changing character direction.
3. Choose **USB / Serial → Connect** and select the VFD's serial port. Disconnect before changing output settings. **Resync** sends a fresh frame. Close other serial apps and keep the controller tab visible. There is no display readback or hardware flow control.

| Driver | Supported layouts | Serial settings |
| --- | --- | --- |
| [IEE 036X2](https://www.vfdworld.com/techdocs/IEE_03602-122_2x20_VFD.pdf), glyph maps A and B | 20×2 | 1,200 / 9,600 / 19,200, 8N1 |
| [Epson DM-D110 and DM-D210](https://files.support.epson.com/pdf/pos/bulk/dm-d110_d210_trg_en_revd.pdf), standalone [ESC/POS customer display](https://download4.epson.biz/sec_pubs/pos/reference_en/escpos_dm/commands.html) | 20×2 | 2,400 to 115,200, 8N1 or 8E1 |
| [Matrix Orbital VK162-12, VK202-25 and VK204-25](https://www.matrixorbital.ca/manuals/vk-series) | 16×2 / 20×2 / 20×4 | 9,600 to 115,200, 8N1 |
| [Noritake CU40026-TW200A](https://highnessmicro.com/datasheets/CU40026-TW200A.pdf), Quick Write | 40×2 | 1,200 to 19,200, 8E1 or 8N1 |
| [Generic ANSI / VT](https://invisible-island.net/xterm/ctlseqs/ctlseqs.html), requires CUP positioning and DEC wrap and cursor controls | 16×1 / 16×2 / 20×1 / 20×2 / 20×4 / 24×2 / 40×2 / 40×4 | 1,200 to 115,200, 8N1 |

The selectors offer discrete rates for each driver. Verify your hardware revision, electrical interface and command set before connecting. The generic ANSI option requires a compatible terminal emulator in the module. Epson setups requiring active DTR/DSR handshaking may need a different adapter or host.

### Custom characters

Phosphor combines built-in lettering with programmable 5×7 dot patterns for animation and one-pixel scrolling. **Custom characters** is on by default for Epson, Matrix Orbital and Noritake. Turn it off under **Display & connection** if your panel revision needs text mode. IEE always uses its native driver. Generic ANSI always uses text.

| Display | Slots Phosphor uses | How it draws |
| --- | ---: | --- |
| [IEE 036X2](https://www.vfdworld.com/techdocs/IEE_03602-122_2x20_VFD.pdf) | 10 | Native glyph mapping A or B, depending on suffix |
| [Epson DM-D110 / DM-D210](https://download4.epson.biz/sec_pubs/pos/reference_en/escpos_dm/esc_ampersand.html) | 30 | Uses codes 97–126 for patterns, keeping uppercase letters and numbers available |
| [Matrix Orbital VK series](https://www.matrixorbital.ca/manuals/vk-series/vk162-12-manual?download=166:manual-for-pcb-revision-3-0) | 8 | Writes volatile patterns in slots 0–7 |
| [Noritake CU40026-TW200A](https://highnessmicro.com/datasheets/CU40026-TW200A.pdf) | 16 | Uses user-defined characters at codes 0xB0–0xBF |
| Generic ANSI / VT | 0 | Scrolls by character and approximates graphics with text |

Multiple cells can share a pattern. During animation the new drivers keep one slot free to prepare changes before reusing a visible code. Dense scenes may lose detail. **Text board** uses the built-in font across the entire physical layout, including lowercase letters on Epson. Only IEE supports Phosphor's hardware brightness and cursor settings. Actual speed depends on baud, framing, layout and how much of each frame changes.

## Connect over IP

1. With display power off, check the [wiring guide](bridge/README.md). The default UART1 TX pin is GPIO4. **For RS-232, use a 3.3 V compatible [MAX3232](https://www.ti.com/product/MAX3232) transmitter** between ESP TX and VFD RX. Connect the signal grounds and use the VFD's rated power supply. Never apply RS-232 or 5 V directly to ESP GPIO.
2. For a new C3 (revision 0.3+) or S3 board with at least 4 MiB of standard SPI flash, use [Fresh install](https://macsboost.github.io/phosphor/install.html) over USB. Choose **Configure Wi-Fi** to set the 2.4 GHz network and TX pin. **Fresh install erases settings and the saved show.** For a board already running Phosphor, follow the [upgrade steps](#update-an-existing-esp32).
3. Click **Open controller** after pairing. Alternatively choose **ESP32 / Wi-Fi** on the main site, enter the private IPv4 address and use the USB setup token on the device page. This second route passes display settings to the ESP page. Check **Also transfer playlist** to bring the browser’s current show with you. Use **Go live** for interactive control, or save the playlist as described below. The board's local HTTP page may lack microphone, location and browser audio capture permissions.
4. Use only on a trusted, isolated LAN. HTTP and WebSocket traffic, including the pairing token, are unencrypted. Keep the device off the public internet. Only one controller can send at once. USB setup can recover the IP or reset the pairing token.

For custom clients see the [VFD/IP v1 protocol](PROTOCOL.md) and [Python sender](examples/send.py). The bridge acknowledges transmission of each binary packet after the UART drains. It cannot detect whether the panel rendered it. The [firmware build instructions](bridge/README.md#rebuild-and-test) cover both bundled images and the embedded controller.

## Update an existing ESP32

| Installed bridge | How to keep your settings and playlist |
| --- | --- |
| 1.0.0, 1.1.0 or 1.2.0 | Connect over USB once and open [Keep settings](https://macsboost.github.io/phosphor/install.html?upgrade). Choose **Check ESP32**, **Save recovery file**, then **Install upgrade**. Keep the private `.pbu` file and leave the board connected through verification. |
| 1.3.0 or newer | On the ESP32’s own controller, open **Display & connection → Wi-Fi firmware update**. Select **Check for updates**, then **Install** with the offered version number. Wait for the board to reboot and the browser to verify the new version. Click **Reload controller**. |

The Wi-Fi updater downloads the Phosphor application and controller directly from GitHub Pages. The board needs internet access, stable power and a trusted private LAN. Both upgrade paths preserve the network settings, TX pin, token and saved show. Existing playlists keep their original selections. Use **Load settings** before adding the new animations, then **Save to ESP32**. See the [bridge guide](bridge/README.md#upgrading-a-saved-show) for space limits and recovery.

## Play automatically on power-up

1. Use **bridge 1.4.0** or newer for all features in this release. Finish USB setup for a new board or [upgrade an existing one](#update-an-existing-esp32).
2. On the ESP32’s controller page, open **Display & connection** and verify the display model, IEE suffix if applicable, baud, framing and row order. Check the scenes you want in **Playlist & display**.
3. For live tickers, select **Weather** or **News** in the playlist and enable **Live feeds** in **Weather, news & scrolling**. Enter the forecast coordinates, city label and units. Choose a news source. The board only fetches selected feeds.
4. Under **Standalone playback**, set the Wi-Fi status options and click **Save to ESP32**. Wait for confirmation, then close the browser. The show starts immediately and restarts at power-up. Ordinary scenes play even if Wi-Fi is down.
5. To edit later, use **Load settings**. Changes take effect on the board when you save again. **Go live** takes temporary control. Disconnect to restart the saved show. **Storage** checks space and feed status. **Clear saved show** disables automatic playback and preserves pairing.

The browser prepares timed animation frames. The ESP32 reads them from flash and renders clocks and live tickers as the show plays. The saved configuration includes scene settings, both MACSBOOST messages and feed locations. The playlist excludes audio recordings, the pairing token and the Wi-Fi password.

| Scene or setting | What runs on the ESP32 |
| --- | --- |
| Animation, marquee and transitions | The saved sequence repeats. Tickers finish their current item. The browser lowers the frame limit if needed to fit. |
| Clocks and IEE night mode | The board uses its own clock and the UTC offset at save time. It syncs via NTP or an authenticated controller session. After power loss, clocks show a sync notice until time is available. Save again after a daylight saving change. |
| Weather and news | The ESP32 fetches forecasts every 10 minutes and headlines every 5 minutes over Wi-Fi. It finishes a scrolling item before switching. |
| Audio and aircraft scenes | Demo data. Use browser playback for live inputs. |
| Text board and Dot test | Manual tools outside the playlist. |

During an upload the previous file stays in flash until the new one passes length, record and checksum checks. If space is tight, shorten the show or reduce the frame limit. Clear the old show first only if you are willing to lose that copy. The [bridge guide](bridge/README.md) covers hardware and recovery.

### Wi-Fi status on the VFD

**At power-up** is off by default. Enable it to see connection progress before the first scene. **Short BOOT press** is on by default. Tap and release BOOT while the board is running to see the network name, connection state, signal strength in dBm, channel and local IP address when available. Playback restarts the current scene after about eight seconds. Save changes with **Save to ESP32**. With a saved show or live control active, **Show Wi-Fi** displays the same information on demand.

Holding BOOT during reset can put the board into programming mode. For pin assignments, timing and troubleshooting, see [Wi-Fi status and the BOOT button](bridge/README.md#wi-fi-status-and-the-boot-button).

### Live feeds without a browser

The ESP32 needs internet access and an accurate clock for HTTPS. After a power loss, it gets the time from NTP or an authenticated browser connection. The weather comes from [Open-Meteo](https://open-meteo.com/) in °F and mph or °C and km/h, using coordinates rounded to two decimals. The city name is just a display label. For news, the ESP32 reads BBC RSS directly or gets the Hacker News front page from [Algolia](https://hn.algolia.com/).

If an update fails, **CACHE** marks the last good data. The board retries after a minute when connected. Its in-memory cache expires after 30 minutes and clears on power loss. With no usable data the ticker shows its status. Unchecking **Live feeds** and saving stops the requests. Uncheck **Weather** and **News** too if you want to skip those slots entirely. See [feed diagnostics](bridge/README.md#feed-diagnostics) for network requirements and recovery.

## Playing Phosphor 3.5

Use the online version or open a local copy of Phosphor.html. The preview starts immediately with Vector Cube. Chrome or Edge is needed for Web Serial. Click **Play this group** on Premiere to see all 21 featured scenes. The arrows step through the current group. **Originals** contains Flip Clock and all eleven earlier scenes and tools, including Dot test. The browser preview is drawn from the same cell assignments as the serial stream.

There are 72 selectable modes. The playlist can include 70 scenes, including eight interludes. Text board and Dot test stay manual. Some scenes appear in more than one group.

| Collection | Scenes |
| --- | --- |
| Premiere | Warp Drive, Vector Cube, Double Helix, Night Drive, PHOS, Turbo, Orbit, Liquid, Invasion, Afterburner, Nuclear Orbit, Depth Bounce, Dolphin, Shark, Goldfish, Cruiser, Cybertruck, Race Car, Horse, Dancing Baby, Cursor Eyes |
| Motors | Cruiser, Cybertruck, Race Car |
| Eyes | Cursor Eyes, Googly Eyes, Night Watch, Eye Wall |
| Additional 3D scenes | Hyperspace, Torus, Terrain, MACSBOOST, Sound City, Wormhole, Chessboard |
| MACSBOOST | MACSBOOST, Barrel Roll, Domino, Swing Doors, Ripple, Vortex |
| Additional characters | Shades, Robot, Reef, Rocket, Skull, Visitor, Dino, Pulse, Saucer, Cat, Horse, Dancing Baby |
| Additional effects | Plasma, Digital Rain, Radar, Scatter, Scope |
| Interludes | Jet Banner, Heat Theft, Clockwork, Lunch Break, Bass Ball, Storm Front, Burnout, World Report |

### New in 3.5

All nine scenes use the full two-row canvas on a 20 × 2 display. Each has its own speed, brightness cap, playlist time and motion control.

#### Motors and Characters

Choose **Motors** for a mountain drive in **Cruiser**, a starry night with **Cybertruck**, or a fast pass in **Race Car**. Adjust **Road depth** to change the length of the pass and the motion of the scenery. Under **Characters**, try **Horse** with its adjustable galloping stride and **Dancing Baby** with eight counts of steps, points, waves and kicks.

![Simulated 20 × 2 output for Cruiser, Cybertruck, Race Car, Horse and Dancing Baby, from top to bottom](Phosphor-motion.gif)

#### Eyes

Select **Eyes → Cursor Eyes**. Move the mouse inside the page, or drag a finger across the preview. The center of the display is straight ahead. Adjust **Sensitivity** to change how far the pupils move. A mouse holds the gaze until it leaves the page. Lifting a finger holds it for three seconds. Choosing this scene directly turns off playlist rotation so you can keep using it.

To control a physical VFD, use **Connect** over Web Serial or **Go live** on the ESP32 controller. Only the resulting display commands travel to the device. When there is no pointer, the eyes track a moving target automatically. The same motion plays in a saved ESP32 show with the browser closed.

**Googly Eyes** rolls the pupils in opposite directions. **Night Watch** scans with catlike slit pupils. **Eye Wall** passes a wink along five eyes.

![Simulated 20 × 2 output for Cursor Eyes, Googly Eyes, Night Watch and Eye Wall, from top to bottom](Phosphor-eyes.gif)

For standalone playback, [update the ESP32](#update-an-existing-esp32) to bridge 1.3.2. Choose **Load settings** to keep your current selections, add the scenes under **Playlist & display**, then select **Save to ESP32**.

### Scenes added in 3.4

**Shark** cruises past with a tall dorsal fin and a sweeping tail, then turns toward the viewer and snaps its jaws. **Goldfish** darts forward, coasts and releases bubbles while its split tail fans out. Each scene takes 12 seconds for a full lap at normal speed.

![Shark above Goldfish on two simulated IEE 20 × 2 displays](Phosphor-fish.gif)

Choose **Premiere**, **3D** or **Characters**. Each fish has its own **Swim depth**, speed, brightness cap and playlist time. At zero depth the fish holds its size on the return pass. Increase depth to make it swim farther into the background.

For standalone playback, [update the ESP32](#update-an-existing-esp32) to bridge 1.3.1. Use **Load settings** before editing an existing show. Select **Shark** and **Goldfish** under **Playlist & display**, then **Save to ESP32**.

### Scenes added in 3.3

Find all three new scenes in **Premiere** and **3D**. Each has its own speed, brightness cap, playlist time and depth slider.

- **Nuclear Orbit** sends three electrons around a radiation symbol. Raise **Orbit depth** to bring their paths closer to the viewer as they cross in front.
- **Depth Bounce** follows a spinning ball as it bounces across a court. **Court depth** controls how much the ball and its shadow shrink on the way to the far wall.
- **Dolphin** follows a swimming dolphin as it beats its tail and banks to turn. **Swim depth** changes how far it appears to recede on the return pass.

![IEE 20 × 2 simulation of Nuclear Orbit, Depth Bounce and Dolphin, from top to bottom](Phosphor-scenes.gif)

The preview uses the glyphs selected by the IEE renderer, sampled at 20 fps. Actual playback speed depends on the display and baud rate.

### Animation controls

**Scene controls** appear below the preview. Changes are saved for each scene in this browser. Speed scales movement while playlist time sets the real seconds per scene. Move playlist time fully left to follow the global setting. Brightness cap can lower the global or nighttime level. Reset scene restores just the current scene. Dot test has no motion controls. Clock speed adjusts digit roll, and Spectrum speed affects its demo input. Automatic interludes follow their animation speed and finish before switching.

**MACSBOOST** groups the original flip with five new versions. Choose Play this group to loop them. Enter up to 20 printable ASCII characters each in **Line 1** and **Line 2**. The original MACSBOOST effect starts at the upper left, turns edge-on at the center, lands at the lower right and retraces the same path. At normal speed the round trip takes 6.4 seconds including a pause at each end. Select **Transition → Vertical flip** on the original effect to fold the centered first message down into the second and back. Cascade limits the moving letters to six at a time so the others can use built-in lettering. Disable Cascade for a simultaneous whole-line flip. Dense text can lose detail in simultaneous mode. The other five effects center both messages. Leave Line 2 empty for single-message playback. **Apply to all** copies both lines to all six MACSBOOST animations once, including an empty Line 2. You can then edit any one independently. The button preserves scene sliders and leaves Scatter and the marquee alone. Mixed case, numbers, punctuation and internal spaces are supported. The preview updates while you type. Press Enter or leave the field to resume playlist changes. Clear Line 1 to restore MACSBOOST without changing the sliders. Text is saved per scene in this browser. Letter placement, rotation centers and flip timing adapt to the length. Longer signs use smaller groups of turning letters in Barrel Roll, Domino and Ripple. Vortex spirals inward for wide text. Scatter under Effects also has its own text. Perspective adjusts depth independently for each version. The new flips use built-in lettering when facing forward to leave slots free for moving letters.

**PHOS** follows the pointer within the page, tracks a ball, watches a snippet of the marquee and falls asleep after 45 seconds without page input. Move or click to wake him. He responds to active audio and available weather or feed errors. This is a local animation with scripted behavior. Select PHOS manually with Playlist off to see the entire routine.

**Audio** uses the Spectrum audio controls. Open Spectrum • audio input and choose a microphone or shared sound. After starting capture, return to your preferred scene. Turbo, Afterburner, Robot, PHOS, Sound City, Bass Ball and Scope use live sound when available. A demo drives effects without an input.

**Playback** saves group selections in this browser. Play this group replaces the saved queue. All scenes excludes Dot test and Text board. Animated transitions add short sequences before the clock, news, weather, spectrum and marquee. Disable transitions to use direct cuts. The interludes can also be selected independently. News and weather animations use available data and fall back to marquee text or generic labels while data is unavailable.

**IEE rendering** uses perspective projection, face culling for the cube, a depth buffer for the torus, spherical mapping with stylized coastlines, particle motion, sprite mirroring and repeated masks. The preview has 100 × 14 addressable dots across two rows with physical gaps. The animation pack starts with eight custom slots, or nine for scenes 58–71, shares repeated patterns, and allocates detail where it reduces dot error most. Dense images are simplified. If a slot conflict would require temporarily blanking a cell, the renderer retries the frame at lower detail before sending bytes. Actual refresh rate depends on the scene and serial bandwidth. The controller has no frame synchronization or serial readback.

The [stable-1.2 branch](https://github.com/macsboost/phosphor/tree/stable-1.2) preserves the hardware-tested release. The new drivers and bridge have been tested in software only. Physical boards and panel variants need on-device verification.

## IEE tickers

Weather and News are included in Playlist. Select a scene to play it immediately. Marquee, Weather and News move from the far right to the far left across all 100 dots of the bottom row. The top row shows the source and temperature, item count or time. Each step shifts by one dot. The layout checks all five alignments of each word and tries combinations of standard and narrow letters. At most nine cells need programmable glyphs at once, leaving one spare slot. More cells can carry exact matches from the built-in character set. Long tokens can split with a hyphen. The 20 cells cannot all display independent moving glyphs simultaneously. The glass has fixed gaps between character cells. Set the crawl to 8–20 pixels per second and leave the frame limit at 30 or higher. When bandwidth is tight, the crawl slows instead of jumping columns.

Weather and News finish the item in progress before rotating. Marquee resumes on the next visit. During browser playback, choose **Weather, news & scrolling** for settings. Live feeds start automatically when shown and can be disabled. **Refresh both** fetches immediately in that browser. The [standalone ESP32 player](#live-feeds-without-a-browser) has its own refresh schedule.

- Weather uses [Open-Meteo](https://open-meteo.com/) with a 10-minute refresh while active. The browser defaults to Rock Hill, South Carolina. Coordinates reset after page reload. **Load settings** restores the values saved on the ESP32. **Use my location** requires permission. Only coordinates rounded to two decimals go to Open-Meteo.
- News checks every five minutes while active. Choose BBC US & Canada, World, Technology or Science via [RSS2JSON](https://rss2json.com/), or Hacker News via [Algolia](https://hn.algolia.com/). Headlines are limited to 220 characters each. Provider caching can affect freshness.
- On failure, the display marks previously fetched items CACHE and retries after one minute while active. Cached items expire after 30 minutes.

## Controls

- **Flip Clock** shows local hours, minutes and seconds with six large digits. Each changing digit folds down across the row gap. Cascade starts with the seconds and flips one changed digit at a time. Turn it off for simultaneous flips. Flip speed changes the animation length, and even a midnight rollover finishes within 900 ms.
- **Clock** shows local 24-hour time and seconds. Minute changes roll in from the rightmost digit.
- **Spectrum** uses 20 logarithmic bands from 45 Hz to 16 kHz, one per character column. Peak indicators default to on and the setting is saved locally. Each peak holds for 220 ms and then drops one internal level every 90 ms. Markers snap to the available rows and appear when separated from the bar. With peaks enabled the bars use stepped heights to leave room for the markers. Disable peaks for all 14 pixel heights. Click Microphone or Share audio and include a tab or system audio track. The browser may ask to share video as well. Phosphor uses only the audio track for analysis and never uploads it. Stop audio ends capture. The original Equalizer remains a synthetic animation.
- **Aquarium** uses two animated fish and two bubble streams.
- **Aircraft** starts with a labeled demo. Enter coordinates or use location, then click Start live. Requests go to [ADSB.lol](https://api.adsb.lol/docs) with the coordinates rounded to two decimals and the radius in nautical miles. The feed refreshes every 30 seconds and cycles through aircraft every six seconds. Distance is approximate. Coverage, browser cross-origin support and service availability vary. Stop feed returns to demo. For entertainment only.
- **Playlist** rotates the selected scenes at the chosen interval. Dot test and Text board stop rotation. Pause freezes animation while audio capture, flight refresh and scheduled brightness remain active.
- **Playlist & display** controls brightness and optional night hours in local time. Equal start and end times disable the night interval. Preferences are stored locally when supported. Audio, location, feed and serial access require explicit action each session.

## Font matching

The ticker uses the ASCII dot shapes and the two single-column vertical strokes from figure 3–4 of the [IEE Century specifications](https://www.vfdworld.com/techdocs/IEE_03602-122_2x20_VFD.pdf#page=13). Each byte records one column with bit zero at the top. A built-in code replaces a custom pattern only when all 35 dots match. The same chart drives the browser preview. Other animation scenes retain their original encoding. A display with different ROM glyphs can show differences during a substitution.

The built-in count under the display shows how many moving cells currently use nonblank ROM patterns. Zero is normal between matches. Extra word spacing is sometimes necessary because a pattern that fits a ROM glyph at one alignment can require a custom slot one step later.

## Design and tests

The IEE 100 × 14 framebuffer uses ten custom patterns shared across forty cells. The 1.2 allocator releases visible cells before reprogramming their slots. Transfers are limited by the selected wire rate (1,920 bytes per second at 19,200 baud and 8N1). Physical character gaps remain.

See the [IEE Century manual](https://www.vfdworld.com/techdocs/IEE_03602-122_2x20_VFD.pdf) sections 4.3, 4.5 and 4.6. Brightness uses 19h 30h FFh followed by 00h through 07h, sent only on change or resync.

Run the controller and USB upgrade tests with Node.js 22.18 or later. For the bridge and example tests, use an isolated Python 3.11+ environment.

```sh
node tools/bake-motion.cjs --check
node tools/script.test.cjs
node packs.test.cjs
python portable/test_offline.py
node test.cjs
node profiles.test.cjs
node glyphs.test.cjs
node output.test.cjs
node render.test.cjs
node scenes.test.cjs
node cursor.test.cjs
node migrate.test.mjs
python -m pip install -r bridge/requirements.txt
python -m unittest discover -s bridge
python -m pip install websockets==16.0
python -m unittest discover -s examples
```

Tests cover the seven downloadable packs, script limits, portable kit, display drivers, clock transitions, ticker rendering, feed parsing and refresh, simulated button presses, USB migration and loopback communication with a simulated UART. See [bridge tests](bridge/README.md#rebuild-and-test) for firmware packages and [migration tests](upgrade/README.md#test-the-checked-in-helper) for saved shows. Physical USB programming, Wi-Fi updates and VFD behavior still need hardware verification.
