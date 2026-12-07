"""Growth: partners, vouches, our-ad, and server insights."""
import datetime as dt
from zoneinfo import ZoneInfo

import discord
from discord import app_commands
from discord.ext import commands, tasks

import config
import db
import utils

TZ = ZoneInfo("America/Toronto")


def today():
    return dt.datetime.now(TZ).strftime("%Y-%m-%d")


def bump(guild_id, col):
    db.run(f"INSERT INTO stats (guild, day, {col}) VALUES (?,?,1) "
           f"ON CONFLICT(guild, day) DO UPDATE SET {col}={col}+1", (guild_id, today()))


class Growth(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.daily_insights.start()

    def cog_unload(self):
        self.daily_insights.cancel()

    async def post_panels(self, guild):
        out = []
        ad = utils.channel(guild, "our_ad")
        if ad:
            text = db.get(guild.id, "our_ad") or (
                f"🪂 **{config.SERVER_NAME}** — the Fortnite squad-up server\n\n"
                "🎮 Find duos, trios & squads in seconds\n⚔️ Scrims with a points leaderboard\n"
                "🏆 Tournament reminders\n🛒 Daily item shop\n🔊 Make your own VC\n\n"
                "Join the drop: (put your invite here with /ourad)")
            await ad.send(text)
            out.append("our-ad")
        return out

    # ---------------------------------------------------------- partners
    @app_commands.command(name="partner", description="Post a partner ad (use inside the partner ticket)")
    @app_commands.describe(members="Their member count", partner_rep="Their rep in our server (gets the Partner role)")
    @utils.need("partner")
    async def partner(self, inter: discord.Interaction, server_name: str, invite: str,
                      members: int, partner_rep: discord.Member):
        tier = next(((m, p) for m, p in config.PARTNER_TIERS if members >= m), None)
        if not tier:
            low = config.PARTNER_TIERS[-1][0]
            return await inter.response.send_message(f"❌ They need at least **{low}** members.", ephemeral=True)
        await inter.response.send_modal(PartnerAdModal(server_name, invite, members, partner_rep, tier[1]))

    @app_commands.command(name="ourad", description="Set the server ad partners should post")
    @utils.need("partner")
    async def ourad(self, inter: discord.Interaction):
        await inter.response.send_modal(OurAdModal())

    # ---------------------------------------------------------- vouches
    @app_commands.command(name="vouch", description="Vouch for a teammate")
    @app_commands.describe(stars="1-5 stars")
    @app_commands.checks.cooldown(1, 300)
    async def vouch(self, inter: discord.Interaction, member: discord.Member,
                    stars: app_commands.Range[int, 1, 5], message: app_commands.Range[str, 5, 300]):
        if member.id == inter.user.id or member.bot:
            return await inter.response.send_message("You can't vouch for that person.", ephemeral=True)
        db.run("INSERT INTO vouches (guild, from_user, to_user, stars, text, ts) VALUES (?,?,?,?,?,?)",
               (inter.guild.id, inter.user.id, member.id, stars, message, db.now()))
        total = db.one("SELECT COUNT(*) c, AVG(stars) a FROM vouches WHERE guild=? AND to_user=?",
                       (inter.guild.id, member.id))
        ch = utils.channel(inter.guild, "vouches")
        e = utils.embed(f"{'⭐' * stars}", f"{inter.user.mention} vouched for {member.mention}\n> {message}")
        e.set_footer(text=f"{member.display_name}: {total['c']} vouches • {total['a']:.1f}★ average")
        if ch:
            await ch.send(embed=e)
        await inter.response.send_message("✅ Vouch posted!", ephemeral=True)

    @app_commands.command(name="vouches", description="See someone's vouches")
    async def vouches(self, inter: discord.Interaction, member: discord.Member | None = None):
        member = member or inter.user
        t = db.one("SELECT COUNT(*) c, AVG(stars) a FROM vouches WHERE guild=? AND to_user=?",
                   (inter.guild.id, member.id))
        avg = f"{t['a']:.1f}★" if t["a"] else "-"
        await inter.response.send_message(embed=utils.embed(f"⭐ {member.display_name}",
                                                            f"**{t['c']} vouches** • {avg} average"))

    # ---------------------------------------------------------- insights
    @commands.Cog.listener()
    async def on_member_join(self, m):
        if not m.bot:
            bump(m.guild.id, "joins")

    @commands.Cog.listener()
    async def on_member_remove(self, m):
        if not m.bot:
            bump(m.guild.id, "leaves")

    @commands.Cog.listener()
    async def on_message(self, msg):
        if msg.guild and not msg.author.bot:
            bump(msg.guild.id, "messages")

    def _insights(self, guild, days=7):
        rows = db.all_("SELECT * FROM stats WHERE guild=? ORDER BY day DESC LIMIT ?", (guild.id, days))
        if not rows:
            return utils.embed("📈 Insights", "No data yet.")
        lines = [f"`{r['day']}`  +{r['joins']} / -{r['leaves']}  •  {r['messages']} msgs" for r in rows]
        j = sum(r["joins"] for r in rows)
        l = sum(r["leaves"] for r in rows)
        msgs = sum(r["messages"] for r in rows)
        e = utils.embed(f"📈 Insights — last {len(rows)} days", "\n".join(lines))
        e.add_field(name="Members now", value=str(guild.member_count))
        e.add_field(name="Net growth", value=f"{j - l:+d}")
        e.add_field(name="Messages", value=f"{msgs:,}")
        return e

    @app_commands.command(name="insights", description="Server growth for the last 7 days")
    @utils.need("promote")
    async def insights(self, inter: discord.Interaction):
        await inter.response.send_message(embed=self._insights(inter.guild), ephemeral=True)

    @tasks.loop(time=dt.time(hour=5, minute=0))  # midnight Toronto (winter)
    async def daily_insights(self):
        for g in self.bot.guilds:
            ch = utils.channel(g, "insights")
            if ch:
                await ch.send(embed=self._insights(g, 1))

    @daily_insights.before_loop
    async def _wait(self):
        await self.bot.wait_until_ready()


class PartnerAdModal(discord.ui.Modal, title="Partner ad"):
    ad = discord.ui.TextInput(label="Their server ad", style=discord.TextStyle.paragraph, max_length=1800)

    def __init__(self, name, invite, members, rep, ping):
        super().__init__()
        self.name, self.invite, self.members, self.rep, self.ping = name, invite, members, rep, ping

    async def on_submit(self, inter: discord.Interaction):
        ch = utils.channel(inter.guild, "partners")
        if not ch:
            return await inter.response.send_message("Partners channel missing.", ephemeral=True)
        text = f"{self.ad.value}\n\n{self.invite}"
        footer = f"\n\n🤝 Partnered by {inter.user.mention} • Rep: {self.rep.mention} • {self.members:,} members"
        content = (f"{self.ping}\n" if self.ping else "") + text + footer
        await ch.send(content[:2000], allowed_mentions=discord.AllowedMentions(everyone=bool(self.ping), users=True))
        r = utils.role(inter.guild, "partner_role")
        if r:
            try:
                await self.rep.add_roles(r, reason="Partner")
            except discord.HTTPException:
                pass
        await utils.staff_log(inter.guild, inter.user, f"Partnered {self.name} ({self.members} members)", self.rep)
        await inter.response.send_message(
            f"✅ Posted in {ch.mention}. Now send them our ad from the our-ad channel to post in their server.")


class OurAdModal(discord.ui.Modal, title="Our server ad"):
    text = discord.ui.TextInput(label="Ad text (include your invite link)",
                                style=discord.TextStyle.paragraph, max_length=1900)

    async def on_submit(self, inter: discord.Interaction):
        db.set_(inter.guild.id, "our_ad", self.text.value)
        ch = utils.channel(inter.guild, "our_ad")
        if ch:
            await ch.purge(limit=20, check=lambda m: m.author.id == inter.client.user.id)
            await ch.send(self.text.value)
        await inter.response.send_message("✅ Ad saved and posted.", ephemeral=True)


async def setup(bot):
    await bot.add_cog(Growth(bot))
