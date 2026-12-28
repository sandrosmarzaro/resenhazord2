# Design system: Resenhazord 98

The site looks like a Windows desktop from the late nineties: gray windows on a black
desktop, with the pink of the mascot in the title bars. Every screen is built from the
pieces below. A new screen reuses them before it adds one.

## Ideas

- **Each screen is the program that did that job.** Settings are a control panel with tabs and
  check boxes. Failures are a list with a toolbar. A thing to say is a message box.
- **Depth comes from bevels.** What can be pressed is raised, and what holds content is sunken.
  There are no rounded corners, blurs or soft shadows.
- **Pink means active.** The front window, the chosen item and the one main action are
  pink. Green belongs to the terminal and to the lamp of a platform that is up.
- **Links to other sites open a new tab.** The bot's own pages stay in the same one.
- **Things move in steps.** Windows open in five jumps, meters fill in blocks and commands type
  themselves. Nothing moves for who asked the system for less motion.

## Tokens

They are in `web/src/styles/base.css`.

| Token | Use |
|---|---|
| `--desk`, `--dot` | the black desktop and its dots |
| `--face`, `--paper` | windows and controls, and the white sheets inside them |
| `--pink`, `--pink-dark`, `--pink-light` | title bars, selection, the main button |
| `--phosphor` | the terminal's text |
| `--raised`, `--sunken`, `--etched` | the three bevels |
| `--label` | the pixel font, for titles, buttons and names |
| `--text` | Verdana, for anything longer than a line |

White text goes on `--pink-dark`, and black text on `--pink-light`. Neither reads well on the
plain `--pink`.

## Components

They are in `web/src/ui/`.

| Component | Use |
|---|---|
| `Window` | everything with a title bar. The title is the page's heading. With `desktop` it can be dragged, raised and closed |
| `Marked` | a chat message's `*bold*`, `_italic_` and `~strike~`, never as HTML |
| `Combobox` | a text box that suggests, driven by the keyboard or the mouse. What is not on the list still counts |
| `Player` | plays an audio of the chat: one button, a bar and the time. Starting one pauses the others |
| `LanguagePicker` | the blue square by the clock that switches between Portuguese and English |
| `HeatMap` | in `web/src/`: commands by the hour of the day, in one pink from light to dark |
| `Message` | one thing to say, with an icon: login, errors. The title bar has the icon of the program that says it, never the same one |
| `Dialog` | the box with an OK that stops everything to say what went wrong |
| `Tabs` | views of the same thing |
| `GroupBox` | a frame with a name around related things |
| `Taskbar` | the way around the site, on every page. The administration appears in it only to who is there, and is always in the start menu |
| `Icon` | the pixel icons, drawn in `icons.ts` as text, 16 by 16. Two items side by side never share one |
| `Pixels` | a drawing made of text, for an icon or a picture. The cow of the showcase is in `art.ts`, with the others |

`Page` (`web/src/Page.tsx`) is a panel screen: a window with the list of sections beside its
content. A new section is a line in its table.

The command pages (`/commands`) are documents: a window with `.document` and a white sheet to
read, `.document-body`. The list comes from the bot with `uv run task web:commands`, and the text
of each one is in `web/src/commands/guides.ts`. A command with no text there fails a test.

The classes that need no component: `button`, `.primary` for the one main action of a screen,
`.quiet` for one that looks like a link, `.toolbar`, `.checks`, `.rows`, `.cards`, `.lamp`,
`.meter` and `.terminal`.

## Limits

- The policy in `web/public/_headers` allows only files from the site itself, so fonts come from
  npm packages. The exceptions are Turnstile, and the `data:` images the chat receives.
- Below 1360 px the windows of the home stack. Below 760 px the sections go above the content.
- With a finger, the title bar and its buttons grow.

## Languages

The public pages and the group's panel are in Portuguese and in English. The administration is only
in Portuguese, and so is the bot.

- The address says the language: `/commands/placar` and `/en/commands/score`. `/login` and
  `/panel` have one address, because the bot sends the same link to everyone, and follow the last
  choice.
- A component keeps its texts beside it, in a `texts` object with `pt` and `en`, and reads them
  with `useLanguage`. TypeScript refuses a text that exists in only one of them.
- A command is shown in English by one of its aliases, set with `called` in
  `web/src/commands/guides.en.ts`. A test checks that the bot answers to it.
- In the panel, `useCommandWords` gives a command's name and what it does. One without a page keeps the
  bot's own description, marked as Portuguese.
- Nobody is redirected. Who arrives with the browser in the other language gets an offer once.
