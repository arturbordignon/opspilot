# Andon, the OpsPilot design system

Toyota's *jidoka*, "automation with a human touch", is the idea behind OpsPilot: machines run
the line, and when anything is abnormal they stop and light the **andon** board so a person
steps in. Andon is that idea made visual. Agents run the line; the moment a decision needs a
person, that station's lamp turns amber.

Live reference: `/styleguide` on a running server. Source:
[`src/opspilot/web/css/tokens.css`](../src/opspilot/web/css/tokens.css).

![Andon style guide](img/styleguide.png)

## Principles

1. **The lamp is the atom.** Every state is a small lit square: green running, amber needs a
   person, red stopped, blue a person acting, dark idle. Nothing else uses those colours.
2. **The board is hardware.** The rail and the andon board are graphite in both themes; the
   work around them (forms, tables, cards) changes with the light.
3. **Width does the work.** One variable family. Condensed and heavy for signage and counters,
   normal width for everything you read.
4. **Movement means change.** A token moves because its message moved; a lamp swings when a cord
   is pulled. Motion is off until the first layout settles and under `prefers-reduced-motion`.
5. **Numbers live in sentences**, except on counters: the board's report and each view's lead
   are sentences with bold figures; the board's own counters are the one place a number stands
   alone, as it does on a real andon.
6. **Untrusted text stays text.** Anything from an outside sender is inserted as text.

## Tokens

Two layers. Components only ever use layer 2, so the night shift comes free.

**Layer 1, primitives**: `--graphite-950…200`, `--concrete-0…300`, `--lamp-green-*`,
`--lamp-amber-*`, `--lamp-red-*`, `--signal-blue-*`.

**Layer 2, roles**:

| Role | Day shift | Night shift | Used for |
|---|---|---|---|
| `--bg`, `--surface`, `--surface-raised`, `--surface-sunken` | concrete and white | graphite | page, panels, wells |
| `--text`, `--text-muted`, `--text-subtle` | graphite | concrete | body, secondary, meta |
| `--rail-*`, `--board-*` | graphite | deeper graphite | the rail and the andon board, always dark |
| `--lamp-run`, `--lamp-wait`, `--lamp-stop`, `--lamp-off` | green, safety amber, red, dark | same | state, and only state |
| `--accent` (signal blue) | `#2257d6` | pale blue | a person acting: primary buttons, links, selection |
| `--success`, `--warning`, `--danger` (+ `-soft`, `-text`) | lamp colours with readable text tints | brighter tints | callouts, badges |
| `--level-shadow`, `--level-assisted`, `--level-autonomous` | grey, green, blue | same | the autonomy dial's thumb |

**Type**: Archivo (variable, width 62 to 125, weight 400 to 900). Signage and counters at width
62 to 72% and weight 800; text at 100%. JetBrains Mono only for literal JSON or code. Scale:
12, 13, 15 (body), 17, 21, 26, 34, and 60 for station counters. Tabular figures everywhere.

**Space**: a 4px grid, `--space-1` (4) to `--space-12` (48).

**Radius**: boxy, like plant signage: 4 controls, 6 tiles and cards, 8 panels, 10 the board.

**Motion**: one exponential ease-out; 120 ms hover, 220 ms state, 380 ms layout, 760 ms a token
crossing the line. The lamps blink in two steps, like real ones.

## The board

The Floor's first viewport is an andon board: five stations (Inbox, Router, Support, Payables,
Sales), each with a lamp strip, a station name in signage, condensed counters (needs you,
closed, trust), the autonomy dial, and wells where message tokens sit. A station's lamp is
amber while any of its decisions wait for a person, red on a tripped circuit breaker or a
failed run, green while the autopilot runs it, dark when idle. When a lamp turns amber it swings
once (the cord is pulled) and the decision appears in the cord queue below the board, under an
amber bar naming the station.

## Components

All in [`components.css`](../src/opspilot/web/css/components.css), with JS builders in
[`components/ui.js`](../src/opspilot/web/js/components/ui.js).

| Component | Notes |
|---|---|
| Lamp | `.lamp[data-state=run\|wait\|stop\|act]`; `.is-live` blinks |
| Button | `--primary` (signal blue) for the one action that moves work forward; `--secondary`, `--quiet`, `--danger` (neutral until hover) |
| Field | label, control, hint; `.is-changed` marks an unsaved edit in amber |
| Segmented control | the autonomy dial; `.segmented--board` for use on the board |
| Switch | missions on schedule, lessons on or off; lit green when on |
| Badge | a labelled lamp |
| Counter | condensed figure with a signage label; `.is-wait` turns it amber |
| Counter strip | a graphite production counter (Value) |
| Meter | trust score with threshold marks at 80, 90 and 95 |
| Callout, diff, key-value list, table, timeline | table heads rule off with a 2px line; timeline steps are lamps |
| Drawer | focused tasks: edit before approving, reject with a reason, add a client |
| Monogram | client plate in the client's brand colour |
| Toast | graphite, with a green lamp |

## Rules the system refuses

No coloured side bars on cards or list items (lamps carry state), no gradient text, no glass, no
zero-offset glows (the lamp strips' light falls downward, with an offset), no emoji for icons,
no all-caps outside signage.
