"""Tickets: one panel, a category per type, claim/close buttons, transcripts."""
import io

import discord
from discord import app_commands
from discord.ext import commands

import config
import db
import utils


async def open_ticket(inter: discord.Interaction, kind: str, details: dict | None = None):
    guild = inter.guild
    label, emoji, cat_key, _ = config.TICKET_TYPES[kind]
    existing = db.one("SELECT channel FROM tickets WHERE guild=? AND owner=? AND type=?",
                      (guild.id, inter.user.id, kind))
    if existing and guild.get_channel(existing["channel"]):
        return await inter.response.send_message(
            f"You already have one open: <#{existing['channel']}>", ephemeral=True)

    category = utils.channel(guild, cat_key)
    if not category:
        return await inter.response.send_message("Tickets aren't set up yet.", ephemeral=True)

    P = discord.PermissionOverwrite
    ow = {
        guild.default_role: P(view_channel=False),
        guild.me: P(view_channel=True, send_messages=True, manage_channels=True, read_message_history=True),
        inter.user: P(view_channel=True, send_messages=True, attach_files=True, read_message_history=True),
    }
    min_key = "mod" if kind in ("partner", "staff_app") else "trial_staff"
    for key in config.STAFF_KEYS[config.STAFF_KEYS.index(min_key):]:
        r = utils.role(guild, key)
        if r:
            ow[r] = P(view_channel=True, send_messages=True, read_message_history=True)

    name = f"{kind.replace('_', '-')}-{inter.user.name}"[:90]
    ch = await category.create_text_channel(name, overwrites=ow, topic=f"{label} ticket for {inter.user}")
    db.run("INSERT OR REPLACE INTO tickets (channel, guild, owner, type, ts) VALUES (?,?,?,?,?)",
           (ch.id, guild.id, inter.user.id, kind, db.now()))

    e = utils.embed(f"{emoji} {label}", f"Hey {inter.user.mention}! Staff will be with you soon.\n"
                    "Tell us everything we need while you wait.")
    for k, v in (details or {}).items():
        e.add_field(name=k, value=v[:1000] or "-", inline=False)
    if kind == "partner":
        reqs = "\n".join(f"• **{m}+ members** → {p or 'no ping'}" for m, p in config.PARTNER_TIERS)
        e.add_field(name="Partner requirements", value=reqs, inline=False)
    await ch.send(content=inter.user.mention, embed=e, view=TicketControls())
    msg = f"✅ Ticket opened: {ch.mention}"
    if inter.response.is_done():
        await inter.followup.send(msg, ephemeral=True)
    else:
        await inter.response.send_message(msg, ephemeral=True)


class PartnerModal(discord.ui.Modal, title="Partner request"):
    server = discord.ui.TextInput(label="Server name", max_length=100)
    members = discord.ui.TextInput(label="Member count", max_length=10, placeholder="e.g. 750")
    invite = discord.ui.TextInput(label="Permanent invite link", max_length=100)
    ad = discord.ui.TextInput(label="Your server ad", style=discord.TextStyle.paragraph, max_length=1500)

    async def on_submit(self, inter: discord.Interaction):
        await open_ticket(inter, "partner", {
            "Server": self.server.value, "Members": self.members.value,
            "Invite": self.invite.value, "Ad": self.ad.value})


class StaffAppModal(discord.ui.Modal, title="Staff application"):
    age = discord.ui.TextInput(label="How old are you?", max_length=3)
    tz = discord.ui.TextInput(label="Time zone and when you're active", max_length=100)
    exp = discord.ui.TextInput(label="Staff experience", style=discord.TextStyle.paragraph, max_length=800)
    why = discord.ui.TextInput(label="Why do you want to be staff?", style=discord.TextStyle.paragraph,
                               max_length=800)

    async def on_submit(self, inter: discord.Interaction):
        await open_ticket(inter, "staff_app", {
            "Age": self.age.value, "Active": self.tz.value,
            "Experience": self.exp.value, "Why": self.why.value})


class TicketSelect(discord.ui.Select):
    def __init__(self):
        opts = [discord.SelectOption(label=l, emoji=e, value=k, description=d)
                for k, (l, e, _, d) in config.TICKET_TYPES.items()]
        super().__init__(placeholder="Choose a ticket type…", options=opts, custom_id="storm:ticket:open")

    async def callback(self, inter: discord.Interaction):
        kind = self.values[0]
        if kind == "partner":
            return await inter.response.send_modal(PartnerModal())
        if kind == "staff_app":
            return await inter.response.send_modal(StaffAppModal())
        await open_ticket(inter, kind)


class TicketPanel(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketSelect())


class TicketControls(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Claim", emoji="🙋", style=discord.ButtonStyle.primary, custom_id="storm:ticket:claim")
    async def claim(self, inter: discord.Interaction, _):
        if not utils.is_staff(inter.user):
            return await inter.response.send_message("Only staff can claim.", ephemeral=True)
        db.run("UPDATE tickets SET claimed_by=? WHERE channel=?", (inter.user.id, inter.channel.id))
        await inter.response.send_message(f"🙋 {inter.user.mention} claimed this ticket.")
        await utils.staff_log(inter.guild, inter.user, f"Claimed ticket #{inter.channel.name}")

    @discord.ui.button(label="Close", emoji="🔒", style=discord.ButtonStyle.danger, custom_id="storm:ticket:close")
    async def close(self, inter: discord.Interaction, _):
        row = db.one("SELECT * FROM tickets WHERE channel=?", (inter.channel.id,))
        if not row:
            return await inter.response.send_message("This isn't a ticket.", ephemeral=True)
        if not utils.is_staff(inter.user) and inter.user.id != row["owner"]:
            return await inter.response.send_message("You can't close this.", ephemeral=True)
        await inter.response.send_message("🔒 Closing and saving transcript…")
        await close_ticket(inter.channel, inter.user, row)


async def close_ticket(channel: discord.TextChannel, closer, row):
    lines = [f"Transcript of #{channel.name} — {config.SERVER_NAME}", ""]
    async for m in channel.history(limit=None, oldest_first=True):
        when = m.created_at.strftime("%Y-%m-%d %H:%M")
        text = m.content
        for e in m.embeds:
            text += f" [embed: {e.title or ''} {e.description or ''}]"
            for f in e.fields:
                text += f" [{f.name}: {f.value}]"
        for a in m.attachments:
            text += f" [file: {a.url}]"
        lines.append(f"[{when}] {m.author}: {text}")
    data = "\n".join(lines).encode("utf-8")

    e = utils.embed("🗂️ Ticket closed")
    e.add_field(name="Ticket", value=channel.name)
    e.add_field(name="Opened by", value=f"<@{row['owner']}>")
    e.add_field(name="Closed by", value=closer.mention)
    if row["claimed_by"]:
        e.add_field(name="Claimed by", value=f"<@{row['claimed_by']}>")
    tr = utils.channel(channel.guild, "transcripts")
    if tr:
        await tr.send(embed=e, file=discord.File(io.BytesIO(data), filename=f"{channel.name}.txt"))
    owner = channel.guild.get_member(row["owner"])
    if owner:
        try:
            await owner.send(f"🗂️ Your ticket in **{channel.guild.name}** was closed. Transcript:",
                             file=discord.File(io.BytesIO(data), filename=f"{channel.name}.txt"))
        except discord.HTTPException:
            pass
    db.run("DELETE FROM tickets WHERE channel=?", (channel.id,))
    if utils.is_staff(closer):
        await utils.staff_log(channel.guild, closer, f"Closed ticket #{channel.name}")
    await channel.delete(reason=f"Ticket closed by {closer}")


class Tickets(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        bot.add_view(TicketPanel())
        bot.add_view(TicketControls())

    async def post_panels(self, guild):
        ch = utils.channel(guild, "support")
        if not ch:
            return []
        desc = "\n".join(f"{e} **{l}** — {d}" for l, e, _, d in config.TICKET_TYPES.values())
        await ch.send(embed=utils.embed("🎟️ Open a ticket", desc + "\n\nPick a type below."),
                      view=TicketPanel())
        return ["ticket panel"]

    ticket = app_commands.Group(name="ticket", description="Ticket tools")

    @ticket.command(name="add", description="Add someone to this ticket")
    @utils.need("tickets")
    async def add(self, inter: discord.Interaction, member: discord.Member):
        await inter.channel.set_permissions(member, view_channel=True, send_messages=True)
        await inter.response.send_message(f"➕ Added {member.mention}.")

    @ticket.command(name="close", description="Close this ticket")
    async def close_cmd(self, inter: discord.Interaction):
        row = db.one("SELECT * FROM tickets WHERE channel=?", (inter.channel.id,))
        if not row:
            return await inter.response.send_message("This isn't a ticket.", ephemeral=True)
        if not utils.is_staff(inter.user) and inter.user.id != row["owner"]:
            return await inter.response.send_message("You can't close this.", ephemeral=True)
        await inter.response.send_message("🔒 Closing…")
        await close_ticket(inter.channel, inter.user, row)


async def setup(bot):
    await bot.add_cog(Tickets(bot))
