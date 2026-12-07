"""Chat XP, level-ups and level roles."""
import random

import discord
from discord import app_commands
from discord.ext import commands

import config
import db
import utils


class Levels(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        if msg.author.bot or not msg.guild:
            return
        counting = utils.channel(msg.guild, "counting")
        if counting and msg.channel.id == counting.id:
            return  # no XP for counting
        g, u = msg.guild.id, msg.author.id
        row = db.one("SELECT * FROM levels WHERE guild=? AND user=?", (g, u))
        if row and db.now() - row["last"] < config.XP_COOLDOWN:
            return
        xp = (row["xp"] if row else 0) + random.randint(*config.XP_PER_MESSAGE)
        level = row["level"] if row else 0
        leveled = False
        while xp >= config.xp_to_next(level):
            xp -= config.xp_to_next(level)
            level += 1
            leveled = True
        db.run("INSERT INTO levels (guild, user, xp, level, last) VALUES (?,?,?,?,?) "
               "ON CONFLICT(guild, user) DO UPDATE SET xp=excluded.xp, level=excluded.level, last=excluded.last",
               (g, u, xp, level, db.now()))
        if leveled:
            await self._level_up(msg.author, level)

    async def _level_up(self, member: discord.Member, level: int):
        reward = None
        for need, key, name, _ in sorted(config.LEVEL_ROLES):
            r = utils.role(member.guild, key)
            if r and level >= need and r not in member.roles:
                try:
                    await member.add_roles(r, reason=f"Reached level {level}")
                    reward = r
                except discord.HTTPException:
                    pass
        ch = utils.channel(member.guild, "level_ups")
        if ch:
            text = f"🎉 {member.mention} reached **level {level}**!"
            if reward:
                text += f" Unlocked **{reward.name}** 🔓"
            await ch.send(text)

    @app_commands.command(name="rank", description="See your level and XP")
    async def rank(self, inter: discord.Interaction, member: discord.Member | None = None):
        member = member or inter.user
        row = db.one("SELECT * FROM levels WHERE guild=? AND user=?", (inter.guild.id, member.id))
        xp, level = (row["xp"], row["level"]) if row else (0, 0)
        need = config.xp_to_next(level)
        place = db.one("SELECT COUNT(*) c FROM levels WHERE guild=? AND (level>? OR (level=? AND xp>?))",
                       (inter.guild.id, level, level, xp))["c"] + 1
        filled = int(12 * xp / need)
        bar = "🟪" * filled + "⬛" * (12 - filled)
        e = utils.embed(f"⚡ {member.display_name}",
                        f"**Level {level}** • #{place} in the server\n{bar}\n{xp} / {need} XP")
        e.set_thumbnail(url=member.display_avatar.url)
        await inter.response.send_message(embed=e)

    @app_commands.command(name="levels", description="Top chatters by level")
    async def levels(self, inter: discord.Interaction):
        rows = db.all_("SELECT user, level, xp FROM levels WHERE guild=? ORDER BY level DESC, xp DESC LIMIT 10",
                       (inter.guild.id,))
        medals = ["🥇", "🥈", "🥉"] + ["🔹"] * 7
        lines = [f"{medals[i]} <@{r['user']}> — level {r['level']}" for i, r in enumerate(rows)]
        await inter.response.send_message(embed=utils.embed("🎉 Level leaderboard",
                                                            "\n".join(lines) or "Nobody yet — start chatting!"))


async def setup(bot):
    await bot.add_cog(Levels(bot))
