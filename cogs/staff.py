"""Staff system: promote/demote, LOA requests, staff board, staff list."""
import datetime as dt

import discord
from discord import app_commands
from discord.ext import commands, tasks

import config
import db
import utils

NAMES = {k: n for k, n, _ in config.STAFF_LADDER}


def _target_rank(member):
    """Staff rank from roles only (ignores admin/owner shortcuts)."""
    best = -1
    for i, key in enumerate(config.STAFF_KEYS):
        r = utils.role(member.guild, key)
        if r and r in member.roles:
            best = i
    return best


class LoaView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def _decide(self, inter: discord.Interaction, approve: bool):
        if not utils.has_rank(inter.user, "assistant_manager"):
            return await inter.response.send_message("Only Assistant Manager+ can decide LOAs.",
                                                     ephemeral=True)
        e = inter.message.embeds[0]
        loa_id = int(e.footer.text.split("#")[-1]) if e.footer and "#" in e.footer.text else None
        status = "approved" if approve else "denied"
        if loa_id:
            db.run("UPDATE loa SET status=? WHERE id=?", (status, loa_id))
            row = db.one("SELECT user FROM loa WHERE id=?", (loa_id,))
            if row:
                m = inter.guild.get_member(row["user"])
                if m:
                    try:
                        await m.send(f"🏖️ Your LOA in **{inter.guild.name}** was **{status}**.")
                    except discord.HTTPException:
                        pass
        e.color = config.COLOR_GOOD if approve else config.COLOR_BAD
        e.add_field(name="Decision", value=f"{'✅ Approved' if approve else '❌ Denied'} by {inter.user.mention}",
                    inline=False)
        await inter.response.edit_message(embed=e, view=None)
        await utils.staff_log(inter.guild, inter.user, f"LOA {status}")

    @discord.ui.button(label="Approve", emoji="✅", style=discord.ButtonStyle.success, custom_id="storm:loa:yes")
    async def yes(self, inter, _):
        await self._decide(inter, True)

    @discord.ui.button(label="Deny", emoji="❌", style=discord.ButtonStyle.danger, custom_id="storm:loa:no")
    async def no(self, inter, _):
        await self._decide(inter, False)


class Staff(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        bot.add_view(LoaView())
        self.weekly_board.start()

    def cog_unload(self):
        self.weekly_board.cancel()

    async def post_panels(self, guild):
        ch = utils.channel(guild, "punish_guide")
        if ch:
            await ch.send(embed=utils.embed(None, config.PUNISH_GUIDE))
            return ["punish guide"]
        return []

    async def _set_rank(self, member: discord.Member, new_index: int, reason: str):
        """new_index -1 = remove from staff."""
        roles = [utils.role(member.guild, k) for k in config.STAFF_KEYS]
        remove = [r for r in roles if r and r in member.roles]
        if remove:
            await member.remove_roles(*remove, reason=reason)
        if new_index >= 0:
            r = roles[new_index]
            if not r:
                raise RuntimeError("Staff role missing — run /setup.")
            await member.add_roles(r, reason=reason)

    # ---------------------------------------------------------- promote / demote
    @app_commands.command(name="promote", description="Move a member up the staff ladder")
    @utils.need("promote")
    async def promote(self, inter: discord.Interaction, member: discord.Member, reason: str):
        cur = _target_rank(member)
        new = cur + 1
        if new >= len(config.STAFF_KEYS):
            return await inter.response.send_message("They're already at the top.", ephemeral=True)
        if new >= utils.staff_rank(inter.user):
            return await inter.response.send_message("You can only promote people to below your own rank.",
                                                     ephemeral=True)
        await self._set_rank(member, new, f"Promoted by {inter.user}")
        old_name = NAMES[config.STAFF_KEYS[cur]] if cur >= 0 else "Member"
        new_name = NAMES[config.STAFF_KEYS[new]]
        e = utils.embed("🎉 Staff promotion",
                        f"{member.mention} was promoted **{old_name} → {new_name}**!\n**Reason:** {reason}",
                        config.COLOR_GOOD)
        e.set_thumbnail(url=member.display_avatar.url)
        await utils.log(inter.guild, "staff_promotions", e)
        await utils.log(inter.guild, "rank_logs", utils.embed(
            "🔑 Rank change", f"{member.mention}: {old_name} → {new_name} (by {inter.user.mention})"))
        await utils.staff_log(inter.guild, inter.user, f"Promote to {new_name}", member, reason)
        await inter.response.send_message(f"✅ {member.mention} is now **{new_name}**.", ephemeral=True)

    @app_commands.command(name="demote", description="Move a staff member down (or off) the ladder")
    @app_commands.describe(remove_all="True = remove from staff completely")
    @utils.need("promote")
    async def demote(self, inter: discord.Interaction, member: discord.Member, reason: str,
                     remove_all: bool = False):
        cur = _target_rank(member)
        if cur < 0:
            return await inter.response.send_message("They aren't staff.", ephemeral=True)
        if cur >= utils.staff_rank(inter.user):
            return await inter.response.send_message("You can't demote someone at or above your rank.",
                                                     ephemeral=True)
        new = -1 if remove_all else cur - 1
        await self._set_rank(member, new, f"Demoted by {inter.user}")
        old_name = NAMES[config.STAFF_KEYS[cur]]
        new_name = NAMES[config.STAFF_KEYS[new]] if new >= 0 else "Member (removed from staff)"
        await utils.log(inter.guild, "staff_demotions", utils.embed(
            "🔻 Staff demotion", f"{member.mention}: **{old_name} → {new_name}**\n**Reason:** {reason}",
            config.COLOR_BAD))
        await utils.log(inter.guild, "rank_logs", utils.embed(
            "🔑 Rank change", f"{member.mention}: {old_name} → {new_name} (by {inter.user.mention})"))
        await utils.staff_log(inter.guild, inter.user, f"Demote to {new_name}", member, reason)
        await inter.response.send_message(f"✅ {member.mention} is now **{new_name}**.", ephemeral=True)

    # ---------------------------------------------------------- LOA
    @app_commands.command(name="loa", description="Request a leave of absence (staff)")
    @app_commands.describe(days="How many days you'll be away")
    async def loa(self, inter: discord.Interaction, days: app_commands.Range[int, 1, 60], reason: str):
        if not utils.is_staff(inter.user):
            return await inter.response.send_message("Only staff can request LOA.", ephemeral=True)
        until = db.now() + days * 86400
        cur = db.run("INSERT INTO loa (guild, user, reason, until_ts, status) VALUES (?,?,?,?,?)",
                     (inter.guild.id, inter.user.id, reason, until, "pending"))
        ch = utils.channel(inter.guild, "loa")
        if not ch:
            return await inter.response.send_message("LOA channel missing — ask an owner to run /setup.",
                                                     ephemeral=True)
        e = utils.embed("🏖️ LOA request", color=config.COLOR_WARN)
        e.add_field(name="Staff", value=inter.user.mention)
        e.add_field(name="Back", value=f"<t:{until}:D> (<t:{until}:R>)")
        e.add_field(name="Reason", value=reason, inline=False)
        e.set_footer(text=f"Storm LOA #{cur.lastrowid}")
        await ch.send(embed=e, view=LoaView())
        await inter.response.send_message("✅ LOA request sent. A manager will review it.", ephemeral=True)

    # ---------------------------------------------------------- board + list
    def _board(self, guild: discord.Guild) -> discord.Embed:
        week_ago = db.now() - 7 * 86400
        rows = db.all_("SELECT staff, COUNT(*) c FROM staff_actions WHERE guild=? AND ts>=? "
                       "GROUP BY staff ORDER BY c DESC", (guild.id, week_ago))
        counts = {r["staff"]: r["c"] for r in rows}
        on_loa = {r["user"] for r in db.all_(
            "SELECT user FROM loa WHERE guild=? AND status='approved' AND until_ts>?", (guild.id, db.now()))}
        lines = []
        for m in guild.members:
            rank = _target_rank(m)
            if rank < 0:
                continue
            tag = " 🏖️ LOA" if m.id in on_loa else ""
            low = " ⚠️" if counts.get(m.id, 0) == 0 and not tag else ""
            lines.append((rank, counts.get(m.id, 0),
                          f"**{NAMES[config.STAFF_KEYS[rank]]}** {m.mention} — {counts.get(m.id, 0)} actions{tag}{low}"))
        lines.sort(key=lambda x: (-x[0], -x[1]))
        desc = "\n".join(line for *_, line in lines) or "No staff yet."
        return utils.embed("📋 Staff board — last 7 days", desc[:4000] +
                           "\n\n⚠️ = no actions this week")

    @app_commands.command(name="staffboard", description="Staff activity for the last 7 days")
    @utils.need("tickets")
    async def staffboard(self, inter: discord.Interaction):
        await inter.response.send_message(embed=self._board(inter.guild), ephemeral=True)

    @app_commands.command(name="stafflist", description="See the whole staff team")
    async def stafflist(self, inter: discord.Interaction):
        e = utils.embed("🛡️ Staff team")
        for key, name, _ in reversed(config.STAFF_LADDER):
            r = utils.role(inter.guild, key)
            if r and r.members:
                e.add_field(name=f"{name} — {len(r.members)}",
                            value=" ".join(m.mention for m in r.members)[:1000], inline=False)
        await inter.response.send_message(embed=e, ephemeral=True)

    @tasks.loop(time=dt.time(hour=15, minute=0))  # 10am Toronto (winter)
    async def weekly_board(self):
        if dt.datetime.utcnow().weekday() != 0:  # Mondays only
            return
        for guild in self.bot.guilds:
            ch = utils.channel(guild, "staff_board")
            if ch:
                await ch.send(embed=self._board(guild))

    @weekly_board.before_loop
    async def _wait(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(Staff(bot))
