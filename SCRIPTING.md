# Drawing animations in Phosphor 4

Open **Animation packs → Create**. Start with **Example**, change the name and slider label, and select **Preview**. Use **Install** to add the animation to your library. **Download** saves a portable `.vfdpack` you can give to someone else. The editor and renderer work offline.

## Pulse Train

Try this loop with the slider label **Wave height**.

```text
repeat 8 as i {
  let x = wrap(t * 27.5 + 32 - i * 1.7, 110) - 5
  let y = 6.5 + height * sin(x * 0.16 - t * pi / 2)
  disk(x, y, 2.1 - i * 0.2)
}
```

Eight shrinking disks travel across the glass. In eight seconds each moves 220 dots, exactly two trips around a 110-dot path. The sine wave completes two cycles in the same interval. The last frame flows into the first. At height zero the train travels in a straight line.

## A clockwork sweep

Use **Arm length** as the slider label. This example combines character labels with a rotating pointer. Try reversing the sign of `angle` to change direction.

```text
text(1, 0, "SCAN")
text(15, 1, "AUTO")
let angle = t * tau / 4
let r = 1 + k
disk(49, 7, 1.1)
line(49, 7, 49 + r * cos(angle), 7 + r * sin(angle))
```

## Coordinates and time

The editor prepares a fresh 100 × 14 dot image and a 20 × 2 character layer for each frame. The top left corner is `(0, 0)`. X increases to the right and Y increases downward. Anything outside the screen is clipped. Keep text and shapes in separate cells. A lit pixel in a cell selects a custom pattern for that whole cell.

| Input | Meaning |
| --- | --- |
| `t` or `time` | Elapsed seconds in the loop. The editor creates eight seconds at 16 frames per second. |
| `k` or `height` | Scene slider value. The editor uses integers 0 through 5. Changing the label doesn't change these names. |
| `pi`, `tau` | Half a turn and a full turn in radians. |

## Drawing commands

| Command | Result |
| --- | --- |
| `pixel(x, y)` | One dot. |
| `line(x, y, x2, y2)` | Line including both ends. |
| `rect(x, y, width, height)` | Filled rectangle starting at the upper left. |
| `disk(x, y, radius)` | Filled circle. Fractional centers and radii are supported. |
| `text(column, row, "HELLO")` | Up to 20 printable ASCII characters in double quotes. Use columns 0–19 and rows 0–1. |

Add a final numeric argument of `0` to any shape command to erase dots. For example, draw a disk and then use `disk(49, 7, 2, 0)` to cut out its center. The default is `1` for lit dots. Positions and sizes round to the nearest dot except for disks.

## Expressions and repetition

- Use `let` to name a number once. A variable declared inside braces is local to that block. Names are case sensitive.
- Use `repeat 4 as i { ... }` to draw four times with `i` taking the values 0, 1, 2 and 3. The count must be an integer literal from 1 through 128. Up to three loops may nest.
- Use `+`, `-`, `*`, `/`, `%` and parentheses. Multiplication, division and remainder take precedence over addition and subtraction. `wrap(x, n)` gives a positive wrap for negative positions when `n` is positive.
- Use `sin(x)`, `cos(x)`, `abs(x)`, `sqrt(x)`, `round(x)`, `floor(x)`, `ceil(x)`, `min(a, b)`, `max(a, b)` or `clamp(value, low, high)`.
- Start a comment with `#` or `//`. Text literals have no escapes or embedded double quotes.

## Keep the display smooth

The IEE display has ten custom patterns. Phosphor keeps one available during updates. Limit every frame to nine distinct nonblank 5 × 7 tiles. Multiple identical tiles share one slot. Use the built-in font for labels and align repeated shapes with the 5-dot column spacing. Check every slider setting, since a wider sweep can cross more cell boundaries.

The interpreter checks syntax, loop cost and numeric ranges before a scene can play. Scripts have a limit of 8,192 characters, 2,048 tokens, 256 drawing calls per frame and separate limits on arithmetic and shape area. Coordinates must stay within ±512. If you reach a work limit, shorten the loops or draw fewer large shapes. The language exposes only numeric functions and drawing commands. It cannot issue serial commands, download files or access the browser page.
