# Glaze, the OpsPilot design system

Cobalt glaze on porcelain, taken from the ceramics the demo client sells, and a night glaze for
the dark. Live reference: open `/styleguide` on a running server. Source:
[`src/opspilot/web/css/tokens.css`](../src/opspilot/web/css/tokens.css).

![Glaze style guide](img/styleguide.png)

## Principles

1. **Movement means change.** Nothing animates for decoration. A message moves across the floor
   because its state changed; a dial slides because autonomy changed. Motion is off until the
   first layout settles and off entirely under `prefers-reduced-motion`.
2. **Numbers live in sentences.** A view opens with a sentence whose numbers are bold ("4
   decisions are waiting for you"), not a row of big-number cards.
3. **Status has one colour each.** Cobalt is the system acting, ochre is waiting on a person,
   celadon is done or protected, oxblood is wrong.
4. **Autonomy is visible.** Shadow, assisted and autonomous each tint their lane, so the floor
   shows how much freedom every team has before you read a word.
5. **Untrusted text stays text.** Anything from an outside sender is inserted as text, never as
   markup.

## Tokens

Two layers. Components only ever use layer 2, so both themes come for free.

**Layer 1, primitives**: `--cobalt-50…900`, `--ink-300…700`, `--porcelain-0…300`,
`--celadon-*`, `--ochre-*`, `--oxblood-*`, `--night-600…950`.

**Layer 2, roles**:

| Role | Light | Night | Used for |
|---|---|---|---|
| `--bg`, `--surface`, `--surface-raised`, `--surface-sunken` | porcelain | night glaze | page, panels, sidebars, wells |
| `--text`, `--text-muted`, `--text-subtle` | ink | pale cobalt | body, secondary, meta |
| `--accent`, `--accent-hover`, `--accent-soft` | cobalt 700 / 500 / 100 | pale cobalt | actions, selection, the system acting |
| `--success`, `--warning`, `--danger` (+ `-soft`, `-text`) | celadon, ochre, oxblood | brighter tints | status |
| `--level-shadow`, `--level-assisted`, `--level-autonomous` | grey, celadon, cobalt washes | darker washes | lane tint per autonomy level |

**Type**: Familjen Grotesk for everything, JetBrains Mono only for literal JSON or code.
Scale 1.2 from 15px: `--text-xs 12`, `sm 13`, `md 15`, `lg 17`, `xl 20`, `2xl 24`, `3xl 29`,
`4xl 35`. Tabular figures wherever numbers line up.

**Space**: a 4px grid, `--space-1` (4) to `--space-12` (48).

**Radius** grows with what it rounds: `--radius-sm 8` controls, `md 12` items, `lg 16` panels,
`xl 22` the floor.

**Motion**: `--duration-quick 120` (hover), `state 240` (a control changes), `layout 400`
(something moves place), `travel 800` (a message crosses the floor); one easing curve,
`--ease-standard`.

## Components

All in [`components.css`](../src/opspilot/web/css/components.css), with JS builders in
[`components/ui.js`](../src/opspilot/web/js/components/ui.js).

| Component | Notes |
|---|---|
| Button | `--primary` for the one action that moves work forward, `--secondary`, `--quiet`, `--danger` (neutral until hover, so rejecting isn't shouted), `--sm` |
| Field | label, control, hint; `.is-changed` marks an unsaved edit in ochre |
| Segmented control | the autonomy dial; the thumb takes the level's colour |
| Switch | missions on schedule, lessons on or off |
| Badge | status with a dot; `is-live` pulses for running work |
| Meter | trust score with threshold marks at 80, 90 and 95 |
| Callout | recommendations, simulation results, breaker trips |
| Key-value list | approval arguments, outcomes |
| Diff | policy changes, before struck through, after in celadon |
| Table | numeric columns right-aligned, optional footer totals |
| Timeline | run traces; the dot's style says what kind of step it was |
| Drawer | focused tasks: edit before approving, reject with a reason, add a client |
| Monogram | client avatar in the client's own brand colour |
| Chip | a message on the floor; ochre when it waits on a person |
| Toast, empty state | one sentence each, saying what happened or what to do |

## Copy rules

Sentence case everywhere. Buttons say exactly what happens ("Approve and run", "Edit, then
approve", "Test on the last 30 days"). Errors say what went wrong and what to do; they don't
apologise. Empty states invite the next action.
