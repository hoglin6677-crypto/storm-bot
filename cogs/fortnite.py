"""Fortnite features: LFG, scrims, points leaderboard, tournaments, item shop."""
import datetime as dt
from zoneinfo import ZoneInfo

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks

import config
import db
import utils
from cogs.voice import make_temp_vc

TZ = ZoneInfo("America/Toronto")
SIZES = {"duos": 2, "trios": 3, "squads": 4}
LFG_CHANNEL = {"duos": "lfg_duos", "trios": "lfg_trios", "squads": "lfg_squads", "tournament": "lfg_tournaments"}


def ping_role(guild, name):
    r = utils.role(guild, f"self:{name}")
    return r.mention if r else ""


# ================================================================ LFG
def _lfg_load(guild_id, msg_id):
    raw = db.get(guild_id, f"lfg:{msg_id}")
    if not raw:
        return None
    host, size, vc, members = raw.split("|")
    return int(host), int(size), int(vc), [int(x) for x in members.split(",") if x]


def _lfg_save(guild_id, msg_id, host, size, vc, members):
    db.set_(guild_id, f"lfg:{msg_id}", f"{host}|{size}|{vc}|{','.join(map(str, members))}")


def _lfg_embed(old: discord.Embed, members, size):
    e = old.copy()
    e.clear_fields()
    e.add_field(name=f"Team ({len(members)}/{size})", value="\n".join(f"<@{m}>" for m in members))
    if len(members) >= size:
        e.title = "✅ TEAM FULL — " + (old.title or "").replace("✅ TEAM FULL — ", "")
        e.color = config.COLOR_GOOD
    return e


class LfgView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Join", emoji="🎮", style=discord.ButtonStyle.success, custom_id="storm:lfg:join")
    async def join(self, inter: discord.Interaction, _):
        data = _lfg_load(inter.guild.id, inter.message.id)
        if not data:
            return await inter.response.send_message("This LFG post expired.", ephemeral=True)
        host, size, vc_id, members = data
        if inter.user.id in members:
            return await inter.response.send_message("You're already in this team.", ephemeral=True)
        if len(members) >= size:
            return await inter.response.send_message("This team is full.", ephemeral=True)
        members.append(inter.user.id)
        _lfg_save(inter.guild.id, inter.message.id, host, size, vc_id, members)
        full = len(members) >= size
        await inter.response.edit_message(embed=_lfg_embed(inter.message.embeds[0], members, size),
                                          view=None if full else self)
        vc = inter.guild.get_channel(vc_id)
        where = f" Hop in {vc.mention}!" if vc else ""
        await inter.followup.send(f"✅ You joined <@{host}>'s team.{where}", ephemeral=True)
        if full:
            await inter.channel.send(" ".join(f"<@{m}>" for m in members) +
                                     f" — your team is full! 🪂{where}", delete_after=120)
            db.delete(inter.guild.id, f"lfg:{inter.message.id}")
            try:
                await inter.message.delete(delay=120)
            except discord.HTTPException:
                pass

    @discord.ui.button(label="Leave", emoji="🚪", style=discord.ButtonStyle.secondary, custom_id="storm:lfg:leave")
    async def leave(self, inter: discord.Interaction, _):
        data = _lfg_load(inter.guild.id, inter.message.id)
        if not data:
            return await inter.response.send_message("This LFG post expired.", ephemeral=True)
        host, size, vc_id, members = data
        if inter.user.id == host:
            db.delete(inter.guild.id, f"lfg:{inter.message.id}")
            await inter.message.delete()
            return await inter.response.send_message("🗑️ Your LFG post was removed.", ephemeral=True)
        if inter.user.id not in members:
            return await inter.response.send_message("You aren't in this team.", ephemeral=True)
        members.remove(inter.user.id)
        _lfg_save(inter.guild.id, inter.message.id, host, size, vc_id, members)
        await inter.response.edit_message(embed=_lfg_embed(inter.message.embeds[0], members, size), view=self)


# ================================================================ scrims
class ScrimView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    def _scrim(self, inter):
        return db.one("SELECT * FROM scrims WHERE message=? AND status='open'", (inter.message.id,))

    async def _refresh(self, inter, scrim):
        n = db.one("SELECT COUNT(*) c FROM scrim_players WHERE scrim=?", (scrim["id"],))["c"]
        e = inter.message.embeds[0]
        e.set_field_at(0, name="Signed up", value=str(n))
        await inter.message.edit(embed=e)

    @discord.ui.button(label="Sign up", emoji="✍️", style=discord.ButtonStyle.success, custom_id="storm:scrim:in")
    async def sign(self, inter: discord.Interaction, _):
        s = self._scrim(inter)
        if not s:
            return await inter.response.send_message("Sign-ups are closed.", ephemeral=True)
        db.run("INSERT OR IGNORE INTO scrim_players (scrim, user) VALUES (?,?)", (s["id"], inter.user.id))
        await inter.response.send_message("✍️ You're signed up! The code will be sent to your DMs.",
                                          ephemeral=True)
        await self._refresh(inter, s)

    @discord.ui.button(label="Leave", emoji="🚪", style=discord.ButtonStyle.secondary, custom_id="storm:scrim:out")
    async def out(self, inter: discord.Interaction, _):
        s = self._scrim(inter)
        if not s:
            return await inter.response.send_message("Sign-ups are closed.", ephemeral=True)
        db.run("DELETE FROM scrim_players WHERE scrim=? AND user=?", (s["id"], inter.user.id))
        await inter.response.send_message("You left the scrim.", ephemeral=True)
        await self._refresh(inter, s)


def add_points(guild_id, user_id, pts, win=0, kills=0):
    db.run("INSERT INTO points (guild, user, points, wins, kills) VALUES (?,?,?,?,?) "
           "ON CONFLICT(guild, user) DO UPDATE SET points=points+excluded.points, "
           "wins=wins+excluded.wins, kills=kills+excluded.kills",
           (guild_id, user_id, pts, win, kills))


def _parse_when(text: str):
    """'2026-12-20 19:00' in Toronto time -> unix seconds."""
    try:
        d = dt.datetime.strptime(text.strip(), "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
        return int(d.timestamp())
    except ValueError:
        return None


class Fortnite(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        bot.add_view(LfgView())
        bot.add_view(ScrimView())
        self.reminders.start()
        self.daily_shop.start()
        self.weekly_top.start()

    def cog_unload(self):
        self.reminders.cancel()
        self.daily_shop.cancel()
        self.weekly_top.cancel()

    async def post_panels(self, guild):
        ch = utils.channel(guild, "lfg_duos")
        if ch:
            await ch.send(embed=utils.embed("🎮 Find teammates",
                                            "Use **/lfg** in any ready-up channel.\n"
                                            "Your post gets a Join button and its own voice channel."))
            return ["LFG how-to"]
        return []

    # ---------------------------------------------------------- /lfg
    @app_commands.command(name="lfg", description="Look for teammates")
    @app_commands.choices(
        mode=[app_commands.Choice(name=n, value=v) for n, v in
              [("Duos", "duos"), ("Trios", "trios"), ("Squads", "squads"), ("Tournament team", "tournament")]],
        region=[app_commands.Choice(name=r, value=r) for r in ["NA-East", "NA-West", "EU", "Other"]],
        gamemode=[app_commands.Choice(name=g, value=g) for g in
                  ["Ranked BR", "Unranked BR", "Zero Build", "Reload", "Creative / Zone Wars", "Tournament"]],
    )
    @app_commands.describe(team_size="Only for tournament teams (2-4)", note="Anything else, e.g. 'chill, have mic'")
    @app_commands.checks.cooldown(1, 120)
    async def lfg(self, inter: discord.Interaction, mode: app_commands.Choice[str],
                  region: app_commands.Choice[str], gamemode: app_commands.Choice[str],
                  team_size: app_commands.Range[int, 2, 4] = 2, note: str = ""):
        ch = utils.channel(inter.guild, LFG_CHANNEL[mode.value])
        if not ch:
            return await inter.response.send_message("LFG channels aren't set up yet.", ephemeral=True)
        size = SIZES.get(mode.value, team_size)
        rank = next((r.name for r in inter.user.roles
                     if r.name in [n for n, _ in config.SELF_ROLES["rank"]["roles"]]), "Unknown rank")
        await inter.response.defer(ephemeral=True)
        try:
            vc = await make_temp_vc(inter.guild, inter.user, f"🎮 {inter.user.display_name}'s {mode.value}", size)
        except discord.HTTPException:
            vc = None
        e = utils.embed(f"{mode.name} • {gamemode.value}",
                        f"**Host:** {inter.user.mention}\n**Region:** {region.value}\n**Rank:** {rank}"
                        + (f"\n**Note:** {note[:200]}" if note else "")
                        + (f"\n**VC:** {vc.mention}" if vc else ""))
        e.add_field(name=f"Team (1/{size})", value=inter.user.mention)
        e.set_thumbnail(url=inter.user.display_avatar.url)
        msg = await ch.send(content=ping_role(inter.guild, "LFG Ping"), embed=e, view=LfgView(),
                            allowed_mentions=discord.AllowedMentions(roles=True))
        _lfg_save(inter.guild.id, msg.id, inter.user.id, size, vc.id if vc else 0, [inter.user.id])
        await inter.followup.send(f"✅ Posted in {ch.mention}" + (f" — your VC is {vc.mention}" if vc else ""),
                                  ephemeral=True)

    # ---------------------------------------------------------- scrims
    scrim = app_commands.Group(name="scrim", description="Host scrims (staff)")

    @scrim.command(name="start", description="Open scrim sign-ups")
    @app_commands.describe(starts_in="Minutes until it starts", mode="e.g. Solos, Duos, Zone Wars")
    @utils.need("scrim")
    async def scrim_start(self, inter: discord.Interaction, mode: str, starts_in: app_commands.Range[int, 5, 1440]):
        ch = utils.channel(inter.guild, "scrims")
        if not ch:
            return await inter.response.send_message("Scrims channel missing.", ephemeral=True)
        when = db.now() + starts_in * 60
        e = utils.embed(f"⚔️ Scrim — {mode}",
                        f"**Host:** {inter.user.mention}\n**Starts:** <t:{when}:t> (<t:{when}:R>)\n\n"
                        "Press **Sign up**. The custom code is sent by DM before it starts.")
        e.add_field(name="Signed up", value="0")
        msg = await ch.send(content=ping_role(inter.guild, "Scrim Ping"), embed=e, view=ScrimView(),
                            allowed_mentions=discord.AllowedMentions(roles=True))
        db.run("INSERT INTO scrims (guild, message, host, mode, ts, status) VALUES (?,?,?,?,?,?)",
               (inter.guild.id, msg.id, inter.user.id, mode, when, "open"))
        await inter.response.send_message(f"✅ Scrim posted in {ch.mention}.", ephemeral=True)
        await utils.staff_log(inter.guild, inter.user, f"Hosted scrim ({mode})")

    def _latest_scrim(self, guild_id):
        return db.one("SELECT * FROM scrims WHERE guild=? AND status='open' ORDER BY id DESC LIMIT 1", (guild_id,))

    @scrim.command(name="code", description="DM the custom code to everyone signed up")
    @utils.need("scrim")
    async def scrim_code(self, inter: discord.Interaction, code: str):
        s = self._latest_scrim(inter.guild.id)
        if not s:
            return await inter.response.send_message("No open scrim.", ephemeral=True)
        await inter.response.defer(ephemeral=True)
        sent = 0
        for row in db.all_("SELECT user FROM scrim_players WHERE scrim=?", (s["id"],)):
            m = inter.guild.get_member(row["user"])
            if m:
                try:
                    await m.send(f"⚔️ **{config.SERVER_NAME} scrim ({s['mode']})** — custom code: `{code}`\n"
                                 "Don't share it!")
                    sent += 1
                except discord.HTTPException:
                    pass
        await inter.followup.send(f"📨 Code sent to {sent} players.", ephemeral=True)

    @scrim.command(name="result", description="Give a player points for a game")
    @app_commands.describe(placement="1 = won", kills="Eliminations that game")
    @utils.need("scrim")
    async def scrim_result(self, inter: discord.Interaction, member: discord.Member,
                           placement: app_commands.Range[int, 1, 100], kills: app_commands.Range[int, 0, 99] = 0):
        pts = (config.PLACE_POINTS[placement - 1] if placement <= len(config.PLACE_POINTS)
               else config.PLACE_POINTS_REST) + kills * config.POINTS_PER_KILL
        add_points(inter.guild.id, member.id, pts, 1 if placement == 1 else 0, kills)
        ch = utils.channel(inter.guild, "results")
        if ch:
            await ch.send(f"{'🏆' if placement == 1 else '📊'} {member.mention} — **#{placement}**, "
                          f"{kills} kills → **+{pts} pts**")
        await inter.response.send_message(f"✅ +{pts} points to {member.mention}.", ephemeral=True)

    @scrim.command(name="end", description="Close the current scrim")
    @utils.need("scrim")
    async def scrim_end(self, inter: discord.Interaction):
        s = self._latest_scrim(inter.guild.id)
        if not s:
            return await inter.response.send_message("No open scrim.", ephemeral=True)
        db.run("UPDATE scrims SET status='done' WHERE id=?", (s["id"],))
        await inter.response.send_message("🏁 Scrim closed.", ephemeral=True)

    # ---------------------------------------------------------- points
    def _top(self, guild_id) -> discord.Embed:
        rows = db.all_("SELECT * FROM points WHERE guild=? ORDER BY points DESC LIMIT 10", (guild_id,))
        medals = ["🥇", "🥈", "🥉"] + ["🔹"] * 7
        lines = [f"{medals[i]} <@{r['user']}> — **{r['points']} pts** • {r['wins']} wins • {r['kills']} kills"
                 for i, r in enumerate(rows)]
        return utils.embed("🥇 Scrim leaderboard", "\n".join(lines) or "No points yet — join a scrim!")

    @app_commands.command(name="leaderboard", description="Top players by scrim points")
    async def leaderboard(self, inter: discord.Interaction):
        await inter.response.send_message(embed=self._top(inter.guild.id))

    @app_commands.command(name="points", description="See someone's scrim points")
    async def points(self, inter: discord.Interaction, member: discord.Member | None = None):
        member = member or inter.user
        r = db.one("SELECT * FROM points WHERE guild=? AND user=?", (inter.guild.id, member.id))
        p, w, k = (r["points"], r["wins"], r["kills"]) if r else (0, 0, 0)
        await inter.response.send_message(embed=utils.embed(
            f"📊 {member.display_name}", f"**{p} points** • {w} wins • {k} kills"))

    @app_commands.command(name="resetpoints", description="Reset the whole scrim leaderboard (new season)")
    @utils.need("promote")
    async def resetpoints(self, inter: discord.Interaction):
        db.run("DELETE FROM points WHERE guild=?", (inter.guild.id,))
        await inter.response.send_message("🔄 Leaderboard reset. New season!", ephemeral=True)
        await utils.staff_log(inter.guild, inter.user, "Reset scrim leaderboard")

    @tasks.loop(time=dt.time(hour=17, minute=0))  # noon Toronto (winter)
    async def weekly_top(self):
        if dt.datetime.utcnow().weekday() != 6:  # Sundays
            return
        for g in self.bot.guilds:
            ch = utils.channel(g, "leaderboard")
            if ch:
                await ch.send(embed=self._top(g.id))

    # ---------------------------------------------------------- tournaments
    tournament = app_commands.Group(name="tournament", description="Tournament schedule")

    @tournament.command(name="add", description="Add a tournament to the schedule")
    @app_commands.describe(when="Toronto time, like 2026-12-20 19:00")
    @utils.need("scrim")
    async def t_add(self, inter: discord.Interaction, name: str, when: str):
        ts = _parse_when(when)
        if not ts:
            return await inter.response.send_message("Use this format: `2026-12-20 19:00`", ephemeral=True)
        cur = db.run("INSERT INTO tournaments (guild, name, ts) VALUES (?,?,?)", (inter.guild.id, name, ts))
        ch = utils.channel(inter.guild, "tournament_schedule")
        if ch:
            await ch.send(embed=utils.embed(f"🏆 {name}", f"**When:** <t:{ts}:F> (<t:{ts}:R>)\n"
                                            "You'll get a ping 30 minutes before."))
        await inter.response.send_message(f"✅ Added (ID {cur.lastrowid}).", ephemeral=True)

    @tournament.command(name="list", description="Upcoming tournaments")
    async def t_list(self, inter: discord.Interaction):
        rows = db.all_("SELECT * FROM tournaments WHERE guild=? AND ts>? ORDER BY ts LIMIT 10",
                       (inter.guild.id, db.now()))
        lines = [f"`{r['id']}` **{r['name']}** — <t:{r['ts']}:F>" for r in rows]
        await inter.response.send_message(embed=utils.embed("📅 Upcoming", "\n".join(lines) or "Nothing yet."))

    @tournament.command(name="remove", description="Remove a tournament")
    @utils.need("scrim")
    async def t_remove(self, inter: discord.Interaction, tournament_id: int):
        db.run("DELETE FROM tournaments WHERE guild=? AND id=?", (inter.guild.id, tournament_id))
        await inter.response.send_message("🗑️ Removed.", ephemeral=True)

    @tasks.loop(minutes=1)
    async def reminders(self):
        soon = db.now() + 30 * 60
        for r in db.all_("SELECT * FROM tournaments WHERE reminded=0 AND ts<=?", (soon,)):
            db.run("UPDATE tournaments SET reminded=1 WHERE id=?", (r["id"],))
            g = self.bot.get_guild(r["guild"])
            ch = utils.channel(g, "tournament_schedule") if g else None
            if ch and r["ts"] > db.now() - 300:
                await ch.send(f"{ping_role(g, 'Tournament Ping')} 🏆 **{r['name']}** starts <t:{r['ts']}:R>! "
                              "Find a team with /lfg.", allowed_mentions=discord.AllowedMentions(roles=True))

    # ---------------------------------------------------------- item shop
    async def _fetch_shop(self):
        async with aiohttp.ClientSession() as s:
            async with s.get(config.ITEM_SHOP_URL, timeout=aiohttp.ClientTimeout(total=20)) as resp:
                if resp.status != 200:
                    return None
                return (await resp.json()).get("data")

    def _shop_embeds(self, data):
        items = []
        for entry in (data or {}).get("entries", []):
            price = entry.get("finalPrice")
            if entry.get("bundle"):
                name = entry["bundle"].get("name")
            else:
                br = entry.get("brItems") or []
                name = br[0].get("name") if br else None
            if name and price is not None and (name, price) not in items:
                items.append((name, price))
        if not items:
            return []
        lines = [f"• **{n}** — {p:,} V-Bucks" for n, p in items]
        embeds, chunk = [], ""
        for line in lines:
            if len(chunk) + len(line) > 3800:
                embeds.append(chunk)
                chunk = ""
            chunk += line + "\n"
        embeds.append(chunk)
        today = dt.datetime.now(dt.timezone.utc).strftime("%B %d, %Y")
        return [utils.embed(f"🛒 Item Shop — {today}" if i == 0 else None, c) for i, c in enumerate(embeds[:5])]

    async def _post_shop(self, guild):
        ch = utils.channel(guild, "item_shop")
        if not ch:
            return False
        data = await self._fetch_shop()
        embeds = self._shop_embeds(data)
        if not embeds:
            return False
        await ch.send(content=ping_role(guild, "Item Shop Ping"), embeds=embeds,
                      allowed_mentions=discord.AllowedMentions(roles=True))
        return True

    @tasks.loop(time=dt.time(hour=config.ITEM_SHOP_HOUR_UTC, minute=5))
    async def daily_shop(self):
        for g in self.bot.guilds:
            try:
                await self._post_shop(g)
            except Exception:  # never let the shop crash the bot
                pass

    @app_commands.command(name="itemshop", description="Post today's item shop now")
    @utils.need("setup")
    async def itemshop(self, inter: discord.Interaction):
        await inter.response.defer(ephemeral=True)
        try:
            ok = await self._post_shop(inter.guild)
        except Exception:
            ok = False
        await inter.followup.send("🛒 Posted!" if ok else "Couldn't load the shop right now.", ephemeral=True)

    @reminders.before_loop
    @daily_shop.before_loop
    @weekly_top.before_loop
    async def _wait(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(Fortnite(bot))
