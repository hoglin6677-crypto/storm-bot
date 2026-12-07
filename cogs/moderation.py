"""Moderation commands and auto-mod."""
import re
import time
from collections import defaultdict, deque
from datetime import timedelta

import discord
from discord import app_commands
from discord.ext import commands

import config
import db
import utils

INVITE_RE = re.compile(r"(discord\.gg|discord(app)?\.com/invite)/[A-Za-z0-9-]+", re.I)

DURATIONS = {
    "60 seconds": 60, "5 minutes": 300, "10 minutes": 600, "1 hour": 3600,
    "6 hours": 21600, "1 day": 86400, "1 week": 604800,
}


async def _dm(user, text):
    try:
        await user.send(text)
    except discord.HTTPException:
        pass


def _can_act(inter: discord.Interaction, target: discord.Member) -> str | None:
    if target.id == inter.user.id:
        return "You can't do that to yourself."
    if target.bot:
        return "You can't do that to a bot."
    if utils.staff_rank(target) >= utils.staff_rank(inter.user):
        return "That person is the same staff rank as you or higher."
    return None


class Moderation(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.recent = defaultdict(lambda: deque(maxlen=config.SPAM_MESSAGES))

    async def _mod_log(self, guild, action, mod, target, reason, color=config.COLOR_WARN):
        e = utils.embed(f"🔒 {action}", color=color)
        e.add_field(name="Member", value=f"{target.mention} (`{target.id}`)")
        e.add_field(name="By", value=mod.mention)
        e.add_field(name="Reason", value=reason or "No reason", inline=False)
        await utils.log(guild, "mod_updates", e)
        await utils.staff_log(guild, mod, action, target, reason)

    # ---------------------------------------------------------- warns
    @app_commands.command(name="warn", description="Warn a member")
    @utils.need("warn")
    async def warn(self, inter: discord.Interaction, member: discord.Member, reason: str):
        if (err := _can_act(inter, member)):
            return await inter.response.send_message(f"❌ {err}", ephemeral=True)
        db.run("INSERT INTO warns (guild, user, mod, reason, ts) VALUES (?,?,?,?,?)",
               (inter.guild.id, member.id, inter.user.id, reason, db.now()))
        count = db.one("SELECT COUNT(*) c FROM warns WHERE guild=? AND user=?",
                       (inter.guild.id, member.id))["c"]
        await _dm(member, f"⚠️ You were warned in **{inter.guild.name}**: {reason} (warn #{count})")
        extra = ""
        if count == 3:
            await member.timeout(timedelta(days=1), reason="3 warnings")
            extra = "\n⏱️ Auto: 3 warns → 1 day timeout."
        elif count >= 5:
            await member.kick(reason="5 warnings")
            extra = "\n👢 Auto: 5 warns → kicked."
        await inter.response.send_message(f"⚠️ Warned {member.mention} (warn #{count}).{extra}")
        await self._mod_log(inter.guild, "Warn", inter.user, member, reason)

    @app_commands.command(name="warnings", description="See a member's warnings")
    @utils.need("warn")
    async def warnings(self, inter: discord.Interaction, member: discord.Member):
        rows = db.all_("SELECT * FROM warns WHERE guild=? AND user=? ORDER BY ts DESC LIMIT 15",
                       (inter.guild.id, member.id))
        if not rows:
            return await inter.response.send_message(f"{member.mention} has no warnings. ✨", ephemeral=True)
        lines = [f"`#{r['id']}` <t:{r['ts']}:d> by <@{r['mod']}> — {r['reason']}" for r in rows]
        await inter.response.send_message(embed=utils.embed(f"Warnings for {member}", "\n".join(lines)),
                                          ephemeral=True)

    @app_commands.command(name="delwarn", description="Delete a warning by its number")
    @utils.need("kick")
    async def delwarn(self, inter: discord.Interaction, warn_id: int):
        cur = db.run("DELETE FROM warns WHERE guild=? AND id=?", (inter.guild.id, warn_id))
        msg = "🗑️ Warning deleted." if cur.rowcount else "No warning with that number."
        await inter.response.send_message(msg, ephemeral=True)
        if cur.rowcount:
            await utils.staff_log(inter.guild, inter.user, f"Deleted warn #{warn_id}")

    # ---------------------------------------------------------- timeout
    @app_commands.command(name="timeout", description="Timeout (mute) a member")
    @app_commands.choices(length=[app_commands.Choice(name=k, value=v) for k, v in DURATIONS.items()])
    @utils.need("timeout")
    async def timeout(self, inter: discord.Interaction, member: discord.Member,
                      length: app_commands.Choice[int], reason: str):
        if (err := _can_act(inter, member)):
            return await inter.response.send_message(f"❌ {err}", ephemeral=True)
        await member.timeout(timedelta(seconds=length.value), reason=reason)
        await _dm(member, f"⏱️ You were timed out in **{inter.guild.name}** for {length.name}: {reason}")
        await inter.response.send_message(f"⏱️ Timed out {member.mention} for **{length.name}**.")
        await self._mod_log(inter.guild, f"Timeout ({length.name})", inter.user, member, reason)

    @app_commands.command(name="untimeout", description="Remove a timeout")
    @utils.need("timeout")
    async def untimeout(self, inter: discord.Interaction, member: discord.Member):
        await member.timeout(None)
        await inter.response.send_message(f"✅ Removed timeout from {member.mention}.")
        await self._mod_log(inter.guild, "Untimeout", inter.user, member, None, config.COLOR_GOOD)

    # ---------------------------------------------------------- kick / ban
    @app_commands.command(name="kick", description="Kick a member")
    @utils.need("kick")
    async def kick(self, inter: discord.Interaction, member: discord.Member, reason: str):
        if (err := _can_act(inter, member)):
            return await inter.response.send_message(f"❌ {err}", ephemeral=True)
        await _dm(member, f"👢 You were kicked from **{inter.guild.name}**: {reason}")
        await member.kick(reason=reason)
        await inter.response.send_message(f"👢 Kicked **{member}**.")
        await self._mod_log(inter.guild, "Kick", inter.user, member, reason, config.COLOR_BAD)

    @app_commands.command(name="ban", description="Ban a member")
    @app_commands.describe(delete_days="Delete their messages from the last 0-7 days")
    @utils.need("ban")
    async def ban(self, inter: discord.Interaction, member: discord.Member, reason: str,
                  delete_days: app_commands.Range[int, 0, 7] = 0):
        if (err := _can_act(inter, member)):
            return await inter.response.send_message(f"❌ {err}", ephemeral=True)
        await _dm(member, f"🔨 You were banned from **{inter.guild.name}**: {reason}")
        await member.ban(reason=reason, delete_message_seconds=delete_days * 86400)
        await inter.response.send_message(f"🔨 Banned **{member}**.")
        await self._mod_log(inter.guild, "Ban", inter.user, member, reason, config.COLOR_BAD)

    @app_commands.command(name="unban", description="Unban someone by their user ID")
    @utils.need("ban")
    async def unban(self, inter: discord.Interaction, user_id: str, reason: str = "No reason"):
        if not user_id.isdigit():
            return await inter.response.send_message("That isn't a user ID.", ephemeral=True)
        user = discord.Object(id=int(user_id))
        try:
            await inter.guild.unban(user, reason=reason)
        except discord.NotFound:
            return await inter.response.send_message("That user isn't banned.", ephemeral=True)
        await inter.response.send_message(f"✅ Unbanned `{user_id}`.")
        await utils.staff_log(inter.guild, inter.user, "Unban", f"<@{user_id}>", reason)

    # ---------------------------------------------------------- purge
    @app_commands.command(name="purge", description="Delete recent messages")
    @utils.need("purge")
    async def purge(self, inter: discord.Interaction, amount: app_commands.Range[int, 1, 100],
                    member: discord.Member | None = None):
        await inter.response.defer(ephemeral=True)
        check = (lambda m: m.author.id == member.id) if member else (lambda m: True)
        deleted = await inter.channel.purge(limit=amount, check=check)
        await inter.followup.send(f"🧹 Deleted {len(deleted)} messages.", ephemeral=True)
        await utils.staff_log(inter.guild, inter.user, f"Purge {len(deleted)} in #{inter.channel.name}")

    # ---------------------------------------------------------- automod
    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        if msg.author.bot or not msg.guild or not isinstance(msg.author, discord.Member):
            return
        if utils.is_staff(msg.author):
            return
        reason = None
        if config.BLOCK_INVITES and INVITE_RE.search(msg.content):
            promo = utils.channel(msg.guild, "self_promo")
            if not promo or msg.channel.id != promo.id:
                reason = "Invite link outside self-promo"
        if not reason and len(msg.mentions) + len(msg.role_mentions) >= config.MAX_MENTIONS:
            reason = "Mass mentions"
        if not reason:
            q = self.recent[(msg.guild.id, msg.author.id)]
            q.append(time.time())
            if len(q) == config.SPAM_MESSAGES and q[-1] - q[0] <= config.SPAM_SECONDS:
                reason = "Spam"
                q.clear()
        if not reason:
            return
        try:
            await msg.delete()
        except discord.HTTPException:
            pass
        if reason in ("Spam", "Mass mentions"):
            try:
                await msg.author.timeout(timedelta(minutes=10), reason=f"Auto-mod: {reason}")
            except discord.HTTPException:
                pass
        try:
            await msg.channel.send(f"🛑 {msg.author.mention} auto-mod: **{reason}**.", delete_after=6)
        except discord.HTTPException:
            pass
        e = utils.embed("🤖 Auto-mod", f"{msg.author.mention} in {msg.channel.mention}\n**{reason}**",
                        config.COLOR_BAD)
        if msg.content:
            e.add_field(name="Message", value=msg.content[:1000], inline=False)
        await utils.log(msg.guild, "mod_updates", e)


async def setup(bot):
    await bot.add_cog(Moderation(bot))
