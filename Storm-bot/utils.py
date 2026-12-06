"""Shared helpers: find Storm's channels/roles, staff checks, logging."""
import os
import discord
from discord import app_commands

import config
import db

OWNER_IDS = {int(x) for x in os.getenv("OWNER_IDS", "").replace(" ", "").split(",") if x.isdigit()}


def channel(guild: discord.Guild, key: str):
    cid = db.get(guild.id, f"ch:{key}")
    return guild.get_channel(int(cid)) if cid else None


def role(guild: discord.Guild, key: str):
    rid = db.get(guild.id, f"role:{key}")
    return guild.get_role(int(rid)) if rid else None


def role_by_name(guild: discord.Guild, name: str):
    return discord.utils.get(guild.roles, name=name)


def staff_rank(member: discord.Member) -> int:
    """-1 = not staff. Otherwise index in STAFF_LADDER (higher = more power)."""
    if member.id in OWNER_IDS or member.id == member.guild.owner_id:
        return len(config.STAFF_KEYS)  # above everyone
    best = -1
    for i, key in enumerate(config.STAFF_KEYS):
        r = role(member.guild, key)
        if r and r in member.roles:
            best = i
    if best == -1 and member.guild_permissions.administrator:
        return config.STAFF_KEYS.index("manager")
    return best


def rank_index(key: str) -> int:
    return config.STAFF_KEYS.index(key)


def has_rank(member: discord.Member, need_key: str) -> bool:
    return staff_rank(member) >= rank_index(need_key)


def need(action: str):
    """Slash-command check: needs the staff rank set in config.NEED."""
    def predicate(inter: discord.Interaction) -> bool:
        if not isinstance(inter.user, discord.Member):
            return False
        if has_rank(inter.user, config.NEED[action]):
            return True
        nice = dict((k, n) for k, n, _ in config.STAFF_LADDER)[config.NEED[action]]
        raise app_commands.CheckFailure(f"You need **{nice}** or higher for this.")
    return app_commands.check(predicate)


def embed(title=None, desc=None, color=config.COLOR):
    e = discord.Embed(title=title, description=desc, color=color)
    e.set_footer(text=f"Powered by Storm • {config.SERVER_NAME}")
    return e


async def log(guild: discord.Guild, key: str, e: discord.Embed):
    ch = channel(guild, key)
    if ch:
        try:
            await ch.send(embed=e)
        except discord.HTTPException:
            pass


def record_action(guild: discord.Guild, staff: discord.abc.User, action: str, target=None):
    db.run("INSERT INTO staff_actions (guild, staff, action, target, ts) VALUES (?,?,?,?,?)",
           (guild.id, staff.id, action, getattr(target, "id", target), db.now()))


async def staff_log(guild, staff, action: str, target=None, reason: str = None):
    """Save a staff action and post it in staff-actions."""
    record_action(guild, staff, action, target)
    e = embed(f"📝 {action}", color=config.COLOR_WARN)
    e.add_field(name="Staff", value=staff.mention)
    if target is not None:
        e.add_field(name="Target", value=getattr(target, "mention", str(target)))
    if reason:
        e.add_field(name="Reason", value=reason[:1000], inline=False)
    await log(guild, "staff_actions", e)


def is_staff(member: discord.Member) -> bool:
    return staff_rank(member) >= 0
