"""Storm — the Zone Wars HQ bot. Start file for bot-hosting.net."""
import os
import logging

import discord
from discord import app_commands
from discord.ext import commands


# ---- read .env (TOKEN=..., GUILD_ID=..., OWNER_IDS=...) without extra packages
def load_env():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()

import utils  # noqa: E402  (needs env loaded first for OWNER_IDS)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("storm")

TOKEN = os.getenv("TOKEN")
GUILD_ID = os.getenv("GUILD_ID")

COGS = [
    "cogs.setup", "cogs.verify", "cogs.roles", "cogs.moderation", "cogs.staff",
    "cogs.tickets", "cogs.levels", "cogs.counting", "cogs.voice", "cogs.fortnite",
    "cogs.growth",
]


class Storm(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        intents.voice_states = True
        super().__init__(command_prefix="!", intents=intents, help_command=None)

    async def setup_hook(self):
        for c in COGS:
            await self.load_extension(c)
            log.info("Loaded %s", c)
        if GUILD_ID and GUILD_ID.isdigit():
            g = discord.Object(id=int(GUILD_ID))
            self.tree.copy_global_to(guild=g)
            synced = await self.tree.sync(guild=g)
            log.info("Synced %d commands to your server (instant)", len(synced))
        else:
            synced = await self.tree.sync()
            log.info("Synced %d global commands (can take up to 1 hour)", len(synced))

    async def on_ready(self):
        log.info("Storm is online as %s", self.user)
        await self.change_presence(activity=discord.Game(name="Fortnite | /help"))


bot = Storm()


@bot.tree.error
async def on_app_error(inter: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.CheckFailure):
        msg = str(error) or "You can't use this command."
    elif isinstance(error, app_commands.CommandOnCooldown):
        msg = f"Slow down! Try again in {error.retry_after:.0f}s."
    else:
        log.exception("Command error", exc_info=error)
        msg = "Something went wrong. Staff can check the console."
    try:
        if inter.response.is_done():
            await inter.followup.send(f"❌ {msg}", ephemeral=True)
        else:
            await inter.response.send_message(f"❌ {msg}", ephemeral=True)
    except discord.HTTPException:
        pass


@bot.tree.command(name="help", description="See what Storm can do")
async def help_cmd(inter: discord.Interaction):
    e = utils.embed("⚡ Storm commands")
    e.add_field(name="🎮 Teammates", value="`/lfg` `/leaderboard` `/points` `/vouch` `/rank`", inline=False)
    e.add_field(name="🔊 Your VC", value="`/vc lock` `/vc unlock` `/vc rename` `/vc limit` `/vc kick`", inline=False)
    e.add_field(name="🛡️ Staff", value="`/warn` `/warnings` `/timeout` `/kick` `/ban` `/purge`\n"
                "`/promote` `/demote` `/loa` `/staffboard` `/scrim` `/tournament` `/partner`", inline=False)
    e.add_field(name="⚙️ Owner", value="`/setup` `/panels` `/itemshop`", inline=False)
    await inter.response.send_message(embed=e, ephemeral=True)


if __name__ == "__main__":
    if not TOKEN:
        raise SystemExit("No TOKEN found. Put TOKEN=your_bot_token in the .env file.")
    bot.run(TOKEN, log_handler=None)
