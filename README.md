# Discord Bot — Alter System (DID / plural)

A bot inspired by PluralKit, built entirely on slash commands (`/`) and Discord
forms (modals) for adding and editing alters. A context menu on people's
profiles shows who is currently fronting.

> The bot's interface (command options, forms, replies) is in French.

## Installation

```bash
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Configuration

1. Create an application at https://discord.com/developers/applications
2. In the **Bot** tab, enable **MESSAGE CONTENT INTENT** (needed to proxy messages)
3. Invite the bot with the `bot` **and** `applications.commands` scopes, and at least these permissions:
   - Manage Webhooks
   - Manage Messages
   - Send Messages / Attach Files
   - Use Application Commands
4. Copy `.env.example` to `.env` and fill it in:

```bash
copy .env.example .env    # Windows
cp .env.example .env      # macOS / Linux
```

```env
DISCORD_TOKEN=your_token_here
# Optional: a server ID to sync commands instantly while testing
# (without it, global sync can take up to an hour)
GUILD_ID=123456789012345678
```

The bot loads the `.env` file automatically (through `python-dotenv`). It must
**never** be shared or committed (it is already in `.gitignore`).

5. Start the bot:

```bash
python bot.py
```

The SQLite database (`alters.db`) is created automatically on first launch.

## Slash commands

| Command | Description |
|---|---|
| `/alter add` | Opens a **form** (name, avatar, description, colour) to create an alter |
| `/alter edit nom:<...>` | Opens a **pre-filled form** to edit an existing alter |
| `/alter delete nom:<...>` | Deletes an alter |
| `/alter list [public]` | Lists your alters (private by default, `public:True` to show it in the channel) |
| `/alter info nom:<...> [public]` | Shows an alter's details |
| `/switch nom:<...>` | Puts this alter in front (or `out` to clear the front) |
| `/front` | Shows who is currently fronting, for yourself |

`nom` means "name". The `nom` options **autocomplete** with your own alters.

## "Front actuel" context menu

Right-click (or long-press on mobile) a person's **profile or message**, then
**Apps**, then **Front actuel** ("current front").

This shows who is currently fronting for that person, without typing a
command. By default the reply is **private** (only the person checking can see
it), so this information isn't exposed publicly in the channel. If you would
rather everyone could see it, remove `ephemeral=True` in `front_context_menu`
(a function in `bot.py`).

## How proxying works

While an alter is in front (`/switch nom`):
- every message you send in a text channel is deleted;
- it is reposted through a webhook, with the alter's name and avatar;
- attachments are kept.

The front is **per user**, not per channel: it applies on every server the bot
is on, until `/switch out`.

## Privacy notes

All data (alters, avatars, descriptions, current front) is stored locally in
`alters.db`, on the machine hosting the bot. Nothing is sent anywhere else.
The management commands (`add`, `edit`, `delete`) and the context menu reply
privately by default. If several people use the bot, make sure access to the
`alters.db` file is secured.

## License

This project is released under the MIT license. See the [LICENSE](LICENSE) file.
