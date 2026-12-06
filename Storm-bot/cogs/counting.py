"""Counting game: count up one at a time, no counting twice in a row."""
import discord
from discord.ext import commands

import db
import utils


class Counting(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        if msg.author.bot or not msg.guild:
            return
        ch = utils.channel(msg.guild, "counting")
        if not ch or msg.channel.id != ch.id:
            return
        g = msg.guild.id
        current = int(db.get(g, "count:n", 0))
        last_user = int(db.get(g, "count:last", 0))
        best = int(db.get(g, "count:best", 0))

        text = msg.content.strip().split()[0] if msg.content.strip() else ""
        if not text.isdigit():
            return  # ignore chatting
        n = int(text)

        if msg.author.id == last_user:
            await self._fail(msg, current, best, "you can't count twice in a row")
        elif n != current + 1:
            await self._fail(msg, current, best, f"the next number was **{current + 1}**")
        else:
            db.set_(g, "count:n", n)
            db.set_(g, "count:last", msg.author.id)
            if n > best:
                db.set_(g, "count:best", n)
                await msg.add_reaction("🏆" if n % 100 == 0 else "☑️")
            else:
                await msg.add_reaction("✅")

    async def _fail(self, msg, current, best, why):
        db.set_(msg.guild.id, "count:n", 0)
        db.set_(msg.guild.id, "count:last", 0)
        await msg.add_reaction("❌")
        await msg.channel.send(f"💥 {msg.author.mention} ruined it at **{current}** — {why}! "
                               f"Start again from **1**. (Best: {best})")


async def setup(bot):
    await bot.add_cog(Counting(bot))
