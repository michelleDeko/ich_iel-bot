# ich_iel-Bot

A bot for Fluxer which posts an image from `r/ich_iel` every hour using [rred](https://github.com/rredtech/rred).

## Docker Compose

```sh
git clone https://git.scrunkly.cat/Michelle/ich_iel-Bot.git
cd ich_iel-Bot
cp .env.example .env
```

Set `FLUXER_TOKEN` in `.env`, then start the bot and rred.

```sh
docker compose up -d --build
```

rred reads Reddit in a browser and uses its named volume to cache posts. The bot reads from `http://rred:18765` over the Compose network. No Reddit API key is required. To share the cache with a second bot service in the same project, give it `RRED_BASE_URL=http://rred:18765`. A bot started separately can set `RRED_BASE_URL` to an rred address it can reach.

If Reddit blocks a fetch, check `docker compose logs rred` for the upstream error. The bot retries a failed feed read within five minutes.

The bundled configuration uses the published `linux/amd64` rred image. For `arm64`, build the rred image with `BROWSER=chromium` and use the resulting image tag for the `rred` service in `compose.yml`. [rred Docker documentation](https://github.com/rredtech/rred#docker)

## Run the bot without Docker

Start rred separately and set `RRED_BASE_URL` in `.env` if it is listening somewhere other than `http://127.0.0.1:18765`.

```sh
mkdir -p data
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python main.py
```
