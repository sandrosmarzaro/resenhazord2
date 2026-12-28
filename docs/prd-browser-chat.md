# PRD — Chat in the Browser

**Status:** Accepted · **Date:** 2026-12-26 · **Owner:** Sandro

A chat on the home page where a visitor runs some of the bot's commands, before inviting it to a
group. It extends the panel in [prd-web-api.md](./prd-web-api.md). Decision of record:
[ADR 0020](./adr/0020-public-chat-in-the-browser.md).

## 1. Problem

- **Nobody can try the bot.** The home asks for an invite to a group before showing anything.
- **The prompt sells it badly.** It plays once, and its examples are a die roll and the short
  names `,stic` and `,dl`, which mean nothing to a newcomer.
- **We don't know when or where the bot is used.** Usage is counted by group and by day, with
  no hour and no country.

## 2. Goals

1. A visitor runs a command on the home in one click, with no login.
2. Abuse can't slow the bot down in the groups or cost money.
3. The prompt shows what the bot does, in a loop, with pictures.
4. The owner sees which commands are used, at what time, from which country and on which
   platform.
5. The owner sees which visitors abuse the chat.

## 3. Non-goals

- **Adult commands** in the chat, the prompt or the public ranking. Group admins still turn
  them on and off in the panel.
- **Talking to the AI agent.** It costs tokens, and anyone could spend them.
- **Stickers, downloads, audio and video.** They are the heavy commands.
- **Storing the conversation.** It lives in the tab and goes away with it.
- **Blocking an address from the panel.** The limits come first, and Cloudflare can block one.

## 4. Domain language

- **Visitor** — someone using the chat, known only by the network address.
- **Showcase** — the prompt window that plays examples in a loop.
- **Moment** — an hour in which a command ran, with its platform, country and timezone.
- **Visit record** — one command asked in the chat, with the visitor's address.

## 5. The home

- **Balloon chat** on the right, 24 px from the top. It comes after the invites on a phone.
- **The group panel moves into the Resenhazord window**, under the three invites: its icon,
  one line of text, "Entrar no painel" and "Ver os comandos". Its own window goes away.
- **Showcase**: fifteen commands, one after the other. `,figurinha` turns a photo into a
  sticker, `,baixar` plays a video and `,placar` shows a match. The turns scroll up and start
  over. It stops while the pointer is over it, and stands still for whoever asks for reduced
  motion.
- **The pictures are pixel art drawn for the site**, in the style of its icons, and not
  photos passed through a filter. They are drawn as vectors in the page, so there is no
  video file.

## 6. The chat

It greets the visitor and offers some commands as buttons. A visitor can also type.

These run: `,menu`, `,d20`, `,animal`, `,puppy`, `,cerveja`, `,moeda`, `,placar`, `,tabela`,
`,horóscopo`, `,fato`, `,pokémon`, `,carta`, `,carro`, `,bandeira`, `,lua`, `,bíblia`, `,bicho`,
`,filme`, `,anime` and `,comida`.

| The visitor sends | The chat answers |
|---|---|
| a command of the list | its reply, as text or image |
| another command of the bot | "Esse só funciona no grupo", with the three invites |
| an adult command | the same as a command that doesn't exist |
| anything else | how to write a command, with the buttons |
| a command turned off | the reason the owner gave |
| too many commands | when to come back, with the invites |

`,menu` lists only what runs there.

## 7. Limits

- Turnstile runs before the first command, and the check holds for one hour.
- A visitor runs 10 commands in 10 minutes and 100 in a day.
- The whole site runs 2,000 commands in a day, 2 at the same time, 15 seconds each.
- "Ligar e desligar" gets a switch for the chat. A command turned off there is off in the
  chat too.

## 8. Usage

Every platform records moments: command, hour, country, timezone, runs and failures. They are
kept forever and name nobody.

| Platform | Country | Timezone |
|---|---|---|
| Site | from Cloudflare | from the browser |
| WhatsApp | from the sender's number, or the group owner's when it is hidden | from the same number |
| Discord, Telegram | unknown | unknown |

Visit records exist only for the site: address, command, moment and outcome. They are dropped
after 90 days, and only the owner sees them.

The administration screen **Uso** had the list below until 2026-12-28, when it moved to the
[access dashboard](observability-dashboards.md#the-access-dashboard) in Grafana:

- a heat map of hour by command, always in Brasília time, with filters for platform, country
  and period;
- the visitors with the most commands and refusals, for the owner only.

The history by hour starts when this is released.

## 9. Delivery

Three pull requests, all in v2.35.0:

1. The home: showcase and the group panel inside the main window.
2. The chat: route, limits, Turnstile and switch.
3. Usage: moments on every platform, visit records and the screen.

## 10. Done when

- A visitor runs `,d20` on the home, on a computer and on a phone.
- `,figurinha` answers with the invites, and an adult command gives nothing away.
- The 11th command in 10 minutes is refused, and the groups don't notice a flood.
- Turning the chat off closes it without a deploy.
- A command sent on WhatsApp from Argentina shows up under Argentina, at the hour of Brasília.
- A visit record is gone after 90 days.
