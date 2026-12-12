# Tandem, the OpsPilot design system

People and agents working in tandem. OpsPilot's dashboard treats each agent as a teammate:
it has a name, a colour, a face and a one-line status ("Checking order O-1003…", "Waiting for
you on 2 decisions"). Its work reads as a checklist that fills in while it works, written the
way a colleague would report it. Everything that needs a person waits in one column.

The look is calm and grounded rather than futuristic: cool neutrals, hairline borders, one
indigo accent and Inter throughout, in the spirit of tools like Linear.

Live reference: `/styleguide` on a running server. Source:
[`src/opspilot/web/css/tokens.css`](../src/opspilot/web/css/tokens.css).

![Tandem style guide](img/styleguide.png)

## Principles

1. **Agents are teammates.** Each agent has an icon and a colour (`--agent-support`,
   `--agent-invoices`, `--agent-leads`, `--agent-analyst`) that follow it everywhere: its card on
   Home, its cases, its requests, its rows in Runs. A presence dot says what it is doing:
   indigo and pulsing while working, amber when waiting for you, red when stopped, green when ready.
2. **Show the work, in sentences.** The server narrates each trace step
   (`core/narrate.py`): "Found Sofia Ramirez with 1 order", "Refund of $149.00 on O-1003 is
   waiting for you". The raw trace (model calls, tool inputs and outputs, tokens) stays one
   click away in Runs.
3. **One place for decisions.** Amber means a person is needed, and every amber thing is in the
   Needs you column, with the same three verbs: approve, edit, reject (or agree, disagree for
   shadow calls).
4. **Calm by default.** Motion only when something changed: a step arriving in a case, an agent
   starting work, a toast after your action. No glow, gradients or glass. Motion is off until the
   first layout settles and under `prefers-reduced-motion`.
5. **Numbers live in sentences.** The greeting and each view's lead are sentences with bold
   figures; metric strips are the exception, for statements and trust.
6. **Untrusted text stays text.** Anything from an outside sender is inserted as text.

## Tokens

Two layers. Components only ever use layer 2, so dark mode comes free.

**Primitives:** a cool gray ramp (`--gray-0` to `--gray-950`), indigo (`--indigo-50` to
`--indigo-600`), green, amber and red for status, and one colour per agent.

**Roles:**

| Role | Light | Use |
|---|---|---|
| `--bg` | gray-50 | page and sidebar |
| `--surface`, `--surface-raised`, `--surface-sunken` | white, 25, 100 | cards, footers, wells and tracks |
| `--border`, `--border-strong` | 150, 200 | hairlines, inputs |
| `--text`, `--text-muted`, `--text-subtle` | | three levels, all AA on their surfaces |
| `--accent` | indigo-500 | primary actions, links, working state |
| `--success`, `--warning`, `--danger` (+ `-soft`, `-text`) | | done, needs a person, failed |
| `--lamp-run/wait/stop/off` | | presence and status dots |
| `--level-shadow/assisted/autonomous` | gray, indigo, green | autonomy level marks |

Type is Inter (400 to 700) with tabular numbers, on a 12/13/14/16/20/24/30/32 px scale with
slightly tightened tracking on headings. JetBrains Mono appears only where content is code or
JSON. Space is a 4 px scale; radii are 6/8/12/14 px (controls, inputs, cards, drawers).

## Components

| Component | Notes |
|---|---|
| Avatar | agent icon on a tint of its colour, with an optional presence dot; sm, md, lg |
| Member card | agent, live status line, role, three stats, autonomy control and what that level allows |
| Case card | subject, sender, state pill, narrated steps, the agent's summary, link to the trace |
| Step | icon per state: done (check), thought (lines, italic), held (pause, amber), recorded (dashed), error |
| Ask card | who asks, what, why, what will run (folded), approve / edit / reject |
| Composer | folded by default; one menu of example messages |
| Button | primary, secondary, quiet, danger; sm |
| Segmented control | autonomy; the checked level carries its colour as a dot |
| Badge, status pill, callout, meter, table, diff, drawer, toast | as in the style guide |

## Icons

`js/components/icons.js`: one family drawn on a 24 px grid at a 1.75 stroke, for navigation,
step states and the agents. No emoji, no icon font.

## Accessibility

- Text roles meet WCAG AA on their surfaces in both themes; state is never colour alone (each
  step has an icon and a sentence, each status a word).
- Focus rings use `--focus`; the theme also styles selection, scrollbars and the caret.
- Live regions announce new steps and toasts; drawers close on Escape and focus their first field.
- The layout holds from 1440 px to 375 px: the team becomes a swipeable row, the Needs you
  column moves above the work, and no view scrolls sideways.
