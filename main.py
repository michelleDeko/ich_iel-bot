import aiohttp
import fluxer
import requests
import json
import asyncio
import base64
from dotenv import load_dotenv
import sqlite3
import os
import re
import logging
import random
from urllib.parse import quote, urlsplit
import yt_player

# this is a bot which posts the latest image post from ich_iel
# the code probably sucks, but it works, so I don't care

load_dotenv()
prefix = os.getenv("COMMAND_PREFIX", "/")
api_url = os.getenv("FLUXER_API_URL")
bot = fluxer.Bot(command_prefix=prefix, api_url=api_url, intents=fluxer.Intents.GUILD_MESSAGES | fluxer.Intents.GUILDS | fluxer.Intents.MESSAGE_CONTENT | fluxer.Intents.GUILD_VOICE_STATES)
yt_player.setup(bot)

task = None

log_level = os.getenv("LOG_LEVEL", "INFO").upper()
log_formatter = logging.Formatter(
    fmt="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

file_handler = logging.FileHandler("data/bot.log", encoding="utf-8")
file_handler.setFormatter(log_formatter)

console_handler = logging.StreamHandler()
console_handler.setFormatter(log_formatter)

logging.basicConfig(
    level=getattr(logging, log_level, logging.INFO),
    handlers=[file_handler, console_handler],
)

@bot.event
async def on_ready():
    global task
    logging.info(f"Logged in as {bot.user}")
    if task is None or task.done():
        task = asyncio.create_task(post_reddit_periodically())

async def post_reddit_periodically():
    interval = int(os.getenv("INTERVAL", 3600))
    while True:
        feed_available = await post_reddit()
        await asyncio.sleep(interval if feed_available else min(interval, 300))

async def get_latest_post(subreddit):
    base_url = (os.getenv("RRED_BASE_URL") or "http://127.0.0.1:18765").rstrip("/")
    url = f"{base_url}/api/r/{quote(subreddit, safe='+')}/hot.json"
    params = {"limit": os.getenv("POST_LIMIT", "20"), "media": "links"}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90)) as session:
            async with session.get(url, params=params) as response:
                response.raise_for_status()
                feed = await response.json()
        items = feed["items"]
        if not isinstance(items, list):
            raise ValueError("expected a list of feed items")
    except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError) as error:
        logging.error("Failed to read rred feed for r/%s: %s", subreddit, error)
        return None

    if feed.get("stale"):
        logging.warning("rred is serving cached posts after a failed refresh for r/%s", subreddit)

    posts = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = item.get("title")
        if not isinstance(title, str) or not title:
            continue
        image_urls = [item.get("url")]
        media_items = item.get("media")
        if isinstance(media_items, list):
            image_urls.extend(
                media.get("original_url")
                for media in media_items
                if isinstance(media, dict) and media.get("kind") == "image"
            )
        for image_url in image_urls:
            if not isinstance(image_url, str) or not image_url:
                continue
            try:
                image = urlsplit(image_url)
            except ValueError:
                continue
            if image.scheme not in ("http", "https") or not image.netloc:
                continue
            image_id = re.search(r"/([^/]+)\.(?:jpe?g|png|gif)$", image.path, re.IGNORECASE)
            if image_id:
                posts.append((title, image_url, image_id.group(1)))
                break

    return posts

async def init_db():
    try:
        con = sqlite3.connect('data/ich_iel-bot.db')
        cur = con.cursor()
        cur.execute("CREATE TABLE IF NOT EXISTS channels (guild_id INTEGER PRIMARY KEY, channel_id INTEGER)")
        cur.execute("CREATE TABLE IF NOT EXISTS posted (guild_id INTEGER, post_id VARCHAR(255), PRIMARY KEY (guild_id, post_id))")
        con.commit()
        logging.info("Database initialized successfully")
    except sqlite3.Error as e:
        logging.error(f"Database initialization error: {e}")

@bot.command()
async def setChannel(message):
    args = message.content.split()
    if len(args) == 2:
        try:
            channel_id = int(args[1])
            channel = await bot.fetch_channel(channel_id)
            guild_id = getattr(channel, "guild_id", None) or getattr(channel, "guild", {}).get("id", None)
            author_id = message.author.id
            guild = await bot.fetch_guild(guild_id)
            member = await guild.fetch_member(author_id)
            if not member.user.id == guild.owner_id:
                await message.channel.send(f"You need to be administrator to use this command.")
                return
            logging.info(f"Setting channel to {channel_id} for guild {guild_id}")
            try:
                con = sqlite3.connect('data/ich_iel-bot.db')
                cur = con.cursor()
                cur.execute("INSERT OR REPLACE INTO channels (guild_id, channel_id) VALUES (?, ?)", (guild_id, channel_id))
                con.commit()
                await message.channel.send(f"Channel set to {channel_id}")
            except sqlite3.Error as e:
                logging.error(f"Database error: {e}")
                await message.channel.send(f"Database error: {e}")
        except ValueError:
            await message.channel.send("Invalid channel ID")
    else:
        await message.channel.send("Channel not found or invalid command format. Use: /setChannel <channel_id>")

@bot.command()
async def version(message):
    await message.channel.send("Version 1.1.0 is running\nSource code: https://github.com/michelleDeko/ich_iel-bot")

# the cat bot died, so i wanted to add this command to this bot
@bot.command()
async def cat(message):
    response = requests.get("https://api.thecatapi.com/v1/images/search")
    if response.status_code == 200:
        data = response.json()
        if data and isinstance(data, list) and "url" in data[0]:
            await message.channel.send(data[0]["url"])
        else:
            await message.channel.send("Could not fetch cat image")
    else:
        await message.channel.send("Failed to fetch cat image")

# i thought dogs and foxes would be nice to have too
@bot.command()
async def dog(message):
    response = requests.get("https://dog.ceo/api/breeds/image/random")
    if response.status_code == 200:
        data = response.json()
        if data and isinstance(data, dict) and "message" in data:
            await message.channel.send(data["message"])
        else:
            await message.channel.send("Could not fetch dog image")
    else:
        await message.channel.send("Failed to fetch dog image")

@bot.command()
@bot.command("fops")
async def fox(message):
    response = requests.get("https://randomfox.ca/floof/")
    if response.status_code == 200:
        data = response.json()
        if data and isinstance(data, dict) and "image" in data:
            await message.channel.send(data["image"])
        else:
            await message.channel.send("Could not fetch fox image")
    else:
        await message.channel.send("Failed to fetch fox image")

# time for racoons
@bot.command()
@bot.command("raccoon")
@bot.command("coon")
async def racoon(message):
    urls = random.choice([
        "https://api.mapach.es/v1/meme",
        "https://api.mapach.es/v1/coon"
    ])
    async with aiohttp.ClientSession() as session:
        async with session.get(urls) as response:
            image_bytes = await response.read()
    if response.status != 200:
        await message.channel.send("Failed to fetch racoon image")
        return
    await message.channel.send(file=fluxer.File(image_bytes, filename="racoon.jpg"))

# i just watched beastars and i realised that this bot needs a bnuy command
# maybe I will switch the API later since this one seems to only have gifs
@bot.command()
@bot.command("bnuuy")
@bot.command("bunny")
async def bnuy(message):
    urls = random.choice([
        "https://api.bunnies.io/v2/loop/random/?media=gif,png",
        "https://bnuy-api.scrunkly.cat/random"
    ])
    async with aiohttp.ClientSession() as session:
        async with session.get(urls) as response:
            if response.status != 200:
                await message.channel.send("Failed to fetch image of a bunny")
                return
            data = await response.json()

        image_url = (
            data.get("media", {}).get("gif")
            or data.get("media", {}).get("png")
            or data.get("url")
        )
        if not image_url:
            await message.channel.send("Failed to fetch image of a bunny")
            return
        
        async with session.get(image_url) as image_response:
            if image_response.status != 200:
                await message.channel.send("Failed to fetch image of a bunny")
                return
            image_bytes = await image_response.read()
            content_type = image_response.headers.get("Content-Type", "").split(";")[0]
            file_ext = content_type.split("/")[-1] if content_type.startswith("image/") else "jpg"
        await message.channel.send(file=fluxer.File(image_bytes, filename=f"bnuy.{file_ext}"))

@bot.command()
@bot.command("capy")
async def capybara(message):
    async with aiohttp.ClientSession() as session:
        async with session.get("https://api.capy.lol/v1/capybara?json=true") as response:
            if response.status != 200:
                await message.channel.send("Failed to fetch image of a bunny")
                return
            data = await response.json()

        image_url = (
            data.get("data", {}).get("url")
        )
        if not image_url:
            await message.channel.send("Failed to fetch image of a capybara")
            return
        
        async with session.get(image_url) as image_response:
            if image_response.status != 200:
                await message.channel.send("Failed to fetch image of a capybara")
                return
            image_bytes = await image_response.read()
            content_type = image_response.headers.get("Content-Type", "").split(";")[0]
            file_ext = content_type.split("/")[-1] if content_type.startswith("image/") else "jpeg"
        await message.channel.send(file=fluxer.File(image_bytes, filename=f"capybara.{file_ext}"))

async def post_reddit():
    subreddit = os.getenv("SUBREDDIT", "ich_iel")
    posts = await get_latest_post(subreddit)
    if posts is None:
        return False
    if not posts:
        logging.info("No image posts found.")
        return True
    try:
        con = sqlite3.connect('data/ich_iel-bot.db')
        cur = con.cursor()
        cur.execute("SELECT guild_id, channel_id FROM channels")
        rows = cur.fetchall()
        if not rows:
            logging.info("No channels set")
            return True
        for guild_id, channel_id in rows:
            logging.info(f"Processing guild {guild_id}")
            for title, image_url, post_id in posts:
                is_posted = cur.execute("SELECT post_id FROM posted WHERE guild_id = ? AND post_id = ?", (guild_id, post_id)).fetchone()
                if is_posted:
                    logging.debug(f"Post {post_id} already posted in guild {guild_id}, skipping.")
                    continue
                try:
                    channel = await bot.fetch_channel(int(channel_id))
                    if channel:
                        if await check_guild(guild_id):
                            async with aiohttp.ClientSession() as session:
                                async with session.get(image_url) as response:
                                    if response.status != 200:
                                        logging.error(f"Failed to fetch image from {image_url}: {response.status}")
                                        continue
                                    image_bytes = await response.read()
                                    content_type = response.headers.get("Content-Type", "").split(";")[0]
                                    file_ext = content_type.split("/")[-1] if content_type.startswith("image/") else "jpg"
                                    await channel.send(
                                        content=f"{title}\nOriginal post: <{image_url}>",
                                        file=fluxer.File(image_bytes, filename=f"{post_id}.{file_ext}")
                                    )
                            cur.execute("INSERT OR REPLACE INTO posted (guild_id, post_id) VALUES (?, ?)", (guild_id, post_id))
                            con.commit()
                            logging.info(f"Posted to channel {channel_id} in guild {guild_id}")
                            break
                        else:
                            logging.warning(f"Bot is not in guild {guild_id}, removing guild from database")
                            cur.execute("DELETE FROM channels WHERE guild_id = ?", (guild_id,))
                            cur.execute("DELETE FROM posted WHERE guild_id = ?", (guild_id,))
                            con.commit()
                            break
                    else:
                        logging.warning(f"Channel {channel_id} not found for guild {guild_id}")
                except Exception as e:
                    logging.error(f"Error sending to channel {channel_id}: {e}")
            logging.debug("All posts processed.")
    except sqlite3.Error as e:
        logging.error(f"Database error: {e}")
    return True

@bot.event
async def on_message(message):
    cat_keywords = ["cat", "katze", "meow", "miau"]
    if any(word in message.content.lower() for word in cat_keywords):
        # I need more cat emotes
        cat_reactions = ["<:flowercat:1494345195448304817>", "😾", "<:blehcat:1494355924738195854>", "<:honestreactioncat:1494356157782122892>"]
        reaction = random.choice(cat_reactions)
        await message.add_reaction(reaction)

async def check_guild(guild_id):
    try:
        guild = await bot.fetch_guild(guild_id)
        logging.info(f"Bot is still in guild: {guild.name}")
        return True
    except fluxer.NotFound:
        logging.warning(f"Bot is not in guild {guild_id}")
        return False
    except fluxer.Forbidden:
        logging.warning(f"Bot doesn't have access to guild {guild_id}")
        return False

if __name__ == "__main__":
    logging.info("Starting bot...")
    asyncio.run(init_db())
    TOKEN = os.getenv("FLUXER_TOKEN")
    if not TOKEN:
        logging.error("Error: FLUXER_TOKEN not found in environment variables")
    else:
        bot.run(TOKEN)