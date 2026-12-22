# SiteConcierge

An AI assistant for your personal site that quotes its source before it answers.

[Live demo](https://chat.fingerlab.dev)

<img src="docs/screenshot.png" alt="The chat widget answering a question, with a link to the source article" width="380">

You put markdown files about yourself into `data/`. Visitors ask questions, and the
bot answers in English, Ukrainian or Russian. Before each answer the model has to
copy supporting quotes from your files, and the code checks that those quotes exist.

It runs on the free Gemini tier and uses about 100 MB of memory.

## What it does

- Remembers the conversation, so "and mobile?" works as a follow-up.
- Links each answer to the page it came from and suggests what to ask next.
- Says so when your files do not have the answer, and points visitors to your Telegram.
- Sends you conversations, statistics and unanswered questions through your own
  Telegram bot (optional). You can also pause the chat from there.
- Limits questions per visitor and per day, so nobody can drain your quota.

## Quick start

You need Python 3.12 or newer and a free [Gemini API key](https://aistudio.google.com/apikey).

```bash
git clone https://github.com/AzazaTrololo/SiteConcierge.git
cd SiteConcierge
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env             # Windows cmd: copy .env.example .env
```

Put your key into `.env` as `GEMINI_API_KEY=...`, then start the app:

```bash
uvicorn ragbot.app:create_default_app --factory --app-dir src --env-file .env
```

Open http://127.0.0.1:8000. Run the tests with `pytest`; they need no key.

With Docker instead of Python:

```bash
docker build -t siteconcierge .
docker run --env-file .env -p 7860:7860 siteconcierge     # http://127.0.0.1:7860
```

## Make it yours

The repository ships with the author's own data as an example. Replace it:

| File | What to change |
|---|---|
| `data/about.md`, `data/articles/*.md` | Everything the bot may say about you |
| `src/ragbot/site.py` | Your Telegram, who you are, links to your pages |
| `src/ragbot/topics.py` | The question buttons. Each one must be answerable from `data/` |
| `src/ragbot/messages.py` | Greeting and other fixed replies |
| `static/index.html` | Texts and colours of the widget (`TEXT` and `:root`) |
| `eval/dialogues.yaml` | Test conversations about your facts |

Some unit tests mention the example topics, so adjust them after changing `topics.py`.

Embed the chat in any page (add `?theme=light` or `?theme=dark` to match it):

```html
<iframe src="https://chat.example.com" width="400" height="600" style="border:none"></iframe>
```

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `GEMINI_API_KEY` | required | Gemini key |
| `DAILY_LLM_LIMIT` | 300 | Questions per day that may reach the model |
| `PER_MINUTE_LIMIT`, `PER_DAY_PER_IP_LIMIT` | 10, 100 | Limits for one visitor |
| `ALLOWED_ORIGIN` | `http://localhost:8000` | Only matters if another site calls `/chat` from its own JavaScript |
| `TELEGRAM_BOT_TOKEN` | off | Turns on recording and the Telegram admin |
| `TELEGRAM_ADMIN_USERNAME` | – | Your username; required with the token |
| `ADMIN_TIMEZONE` | `Europe/Kyiv` | Time zone in transcripts and statistics |
| `CHAT_DB` | `chats.db` | SQLite file with conversations |

### Telegram admin

1. Create a bot with [@BotFather](https://t.me/BotFather) and put the token and your
   username into the settings. Restart the app.
2. Send `/start` to your bot. It remembers your numeric id and ignores everyone else.

A conversation arrives as a .txt file when the visitor closes the page or is silent for
15 minutes. The menu is in Russian. Conversations are stored for 90 days without IP
addresses, and the widget tells visitors that you can read them. Without a token nothing
is stored.

## Deploy to a server

`deploy/` has everything for a small Linux server with systemd and nginx.

1. Create the user and the settings file:
   ```bash
   sudo apt install python3-venv nginx certbot python3-certbot-nginx
   sudo useradd --system --shell /usr/sbin/nologin ragbot
   sudo install -d -m 750 -g ragbot /etc/ragbot
   sudo install -m 640 -g ragbot deploy/env.example /etc/ragbot/env   # then fill it in
   ```
2. Copy `deploy/ragbot.service` to `/etc/systemd/system/`, then run
   `sudo systemctl daemon-reload && sudo systemctl enable ragbot`.
3. Point a DNS record at the server and get a certificate:
   `sudo certbot certonly --nginx -d chat.example.com`.
4. Put your host name into `deploy/nginx/ragbot.conf`, copy it to
   `/etc/nginx/sites-enabled/`, then run `sudo nginx -t && sudo systemctl reload nginx`.
5. From your own computer, on a clean working tree:
   `DEPLOY_HOST=my-server ./scripts/deploy.sh`.

The script builds the new version next to the running one, switches to it, and switches
back if the health check fails. Use it for every later update too.

## How an answer is made

```
question → limits → injection filter → greeting? → cached button? → model → checks → answer
                                                                      ↑         │
                                                                      └─ retry ─┘
```

| Decision | Why |
|---|---|
| The whole knowledge base goes into the prompt; vector search (Chroma) starts above 100,000 characters | The first version always used search. With three short articles it missed relevant text and refused too often |
| Quotes come first, and code compares them with the files | A prompt alone did not stop inventions: a prototype said the author lives in Kyiv, which is written nowhere |
| Code picks the reply language | Left to itself, the model drifted into English |
| A second model takes over on errors | Free limits are counted per model, and the first one does return "overloaded" in practice |
| Question buttons come from a fixed list | Buttons invented by the model may lead to questions it cannot answer |
| Answers to buttons are cached | The most common questions cost nothing |
| Daily and per-visitor limits | The endpoint is public, and the key is yours |
| The Telegram bot polls for updates | No extra public address to protect |
| No framework or build step in the widget | One HTML file that loads nothing from other sites |

Main files in `src/ragbot/`: `app.py` (HTTP), `pipeline.py` (the steps above),
`generation.py` (prompt and Gemini), `knowledge.py` (quote check), `guard.py` (limits),
`chatlog.py` (SQLite), `admin.py` (Telegram).

## Tests

- `pytest` runs the unit tests without a network.
- `python eval/run_eval.py` holds real conversations with Gemini: follow-ups, clients,
  facts that do not exist, attacks. Export the variables from `.env` first. It takes
  about two minutes on the free tier.

## Known limits and what to improve

- **The check proves that a quote exists, not that the answer follows from it.** A second
  model call that compares the two would catch more, at the price of speed and quota.
- **The free tier allows about 15 answers a minute per model.** Busy sites need a paid key.
  Also read Google's terms on how it uses data from free keys.
- **Limits and the cache live in memory.** They reset on restart and work with one process
  only. Redis or SQLite would fix that.
- **The injection filter is a list of patterns.** It stops the obvious attempts. The rest
  depends on the prompt and on the bot having no secrets to give away.
- **Only three languages**, and the language check only tells Latin from Cyrillic.
- **The answer appears all at once.** It is checked before it is shown, so it cannot be
  streamed as is.
- **The owner's settings are spread over several files.** One config file would be easier.
- **The admin menu exists only in Russian.**

## License

The code is under the [MIT License](LICENSE). The texts in `data/` are the author's
example content; please replace them with your own.
