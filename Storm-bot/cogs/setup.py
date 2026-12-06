"""/setup builds the whole server. /panels posts every button panel."""
import asyncio
import discord
from discord import app_commands
from discord.ext import commands

import config
import db
import utils


def _all_roles():
    """Every role Storm makes, highest first."""
    out = []
    for key, name, color in reversed(config.STAFF_LADDER):
        out.append((key, name, color))
    out += config.SPECIAL_ROLES
    out += [(k, n, c) for _, k, n, c in config.LEVEL_ROLES]
    for group in config.SELF_ROLES.values():
        for name, _ in group["roles"]:
            out.append((f"self:{name}", name, 0))
    out.append(config.VERIFIED)
    return out


class Setup(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # ---------------------------------------------------------- overwrites
    def _overwrites(self, guild: discord.Guild, kind: str):
        P = discord.PermissionOverwrite
        everyone = guild.default_role
        verified = utils.role(guild, "verified")
        staff = [utils.role(guild, k) for k in config.STAFF_KEYS]
        staff = [r for r in staff if r]
        mgmt = [utils.role(guild, k) for k in ("assistant_manager", "manager", "owner")]
        mgmt = [r for r in mgmt if r]
        booster = guild.premium_subscriber_role

        ow = {guild.me: P(view_channel=True, send_messages=True, manage_messages=True,
                          embed_links=True, attach_files=True, read_message_history=True,
                          manage_channels=True, connect=True, move_members=True)}

        def give(roles, **perms):
            for r in roles:
                if r:
                    ow[r] = P(**perms)

        if kind == "verify":
            ow[everyone] = P(view_channel=True, send_messages=False, add_reactions=False)
            give([verified], view_channel=False)
            give(staff, view_channel=True, send_messages=True)
        elif kind == "info":
            ow[everyone] = P(view_channel=True, send_messages=False, add_reactions=False)
            give(staff, send_messages=True)
        elif kind == "read":
            ow[everyone] = P(view_channel=False)
            give([verified], view_channel=True, send_messages=False, add_reactions=True,
                 create_public_threads=False)
            give(staff, view_channel=True, send_messages=True)
        elif kind in ("public", "forum"):
            ow[everyone] = P(view_channel=False)
            give([verified], view_channel=True, send_messages=True, attach_files=True,
                 embed_links=True)
            give(staff, view_channel=True, send_messages=True, manage_messages=True)
        elif kind == "voice":
            ow[everyone] = P(view_channel=False)
            give([verified], view_channel=True, connect=True, speak=True, stream=True)
        elif kind == "boost":
            ow[everyone] = P(view_channel=False)
            give([booster], view_channel=True, send_messages=True)
            give(staff, view_channel=True, send_messages=True)
        elif kind == "staff" or kind == "ticketcat":
            ow[everyone] = P(view_channel=False)
            give(staff, view_channel=True, send_messages=True, read_message_history=True)
        elif kind == "mgmt":
            ow[everyone] = P(view_channel=False)
            give(mgmt, view_channel=True, send_messages=True)
        return ow

    # ---------------------------------------------------------- /setup
    @app_commands.command(name="setup", description="Build every Zone Wars HQ category, channel and role")
    @app_commands.describe(dry_run="True = only show what would be made, change nothing")
    @utils.need("setup")
    async def setup_cmd(self, inter: discord.Interaction, dry_run: bool = False):
        guild = inter.guild
        await inter.response.defer(ephemeral=True, thinking=True)
        made, skipped = [], 0

        # 1) roles
        for key, name, color in _all_roles():
            existing = utils.role(guild, key) or utils.role_by_name(guild, name)
            if existing:
                db.set_(guild.id, f"role:{key}", existing.id)
                skipped += 1
                continue
            made.append(f"Role **{name}**")
            if not dry_run:
                r = await guild.create_role(name=name, colour=discord.Colour(color),
                                            hoist=key in config.STAFF_KEYS or key == "hof",
                                            reason="Storm setup")
                db.set_(guild.id, f"role:{key}", r.id)
                await asyncio.sleep(0.4)

        # 2) categories + channels
        for cat in config.LAYOUT:
            cat_kind = cat.get("kind")
            category = utils.channel(guild, cat["key"]) or discord.utils.get(guild.categories, name=cat["name"])
            if category:
                db.set_(guild.id, f"ch:{cat['key']}", category.id)
                skipped += 1
            else:
                made.append(f"Category **{cat['name']}**")
                if not dry_run:
                    ow = self._overwrites(guild, cat_kind) if cat_kind else None
                    category = await guild.create_category(cat["name"], overwrites=ow or {},
                                                           reason="Storm setup")
                    db.set_(guild.id, f"ch:{cat['key']}", category.id)
                    await asyncio.sleep(0.4)

            for key, name, kind in cat["channels"]:
                existing = utils.channel(guild, key)
                if not existing and category:
                    existing = discord.utils.get(category.channels, name=name)
                if existing:
                    db.set_(guild.id, f"ch:{key}", existing.id)
                    skipped += 1
                    continue
                made.append(f"#{name}")
                if dry_run:
                    continue
                ow = self._overwrites(guild, kind)
                try:
                    if kind == "voice":
                        c = await category.create_voice_channel(name, overwrites=ow, reason="Storm setup")
                    elif kind == "forum":
                        try:
                            c = await category.create_forum(name, overwrites=ow, reason="Storm setup")
                        except discord.HTTPException:
                            # Forums need Community turned on; fall back to a normal channel
                            c = await category.create_text_channel(name, overwrites=ow, reason="Storm setup")
                    else:
                        c = await category.create_text_channel(name, overwrites=ow, reason="Storm setup")
                    db.set_(guild.id, f"ch:{key}", c.id)
                except discord.HTTPException as err:
                    made.append(f"⚠️ failed: {name} ({err.text})")
                await asyncio.sleep(0.4)

        title = "🧪 Dry run — nothing was changed" if dry_run else "✅ Setup done"
        lines = "\n".join(made) if made else "Everything already exists."
        if len(lines) > 3500:
            lines = lines[:3500] + "\n…"
        e = utils.embed(title, f"{lines}\n\n**Already there (skipped):** {skipped}")
        if not dry_run:
            e.add_field(name="Next steps", value=(
                "1. Server Settings → Roles → drag the **Storm** role to the very top.\n"
                "2. Run **/panels** to post verification, self-roles, tickets and guides."),
                inline=False)
        await inter.followup.send(embed=e, ephemeral=True)

    # ---------------------------------------------------------- /panels
    @app_commands.command(name="panels", description="Post (or re-post) every Storm button panel")
    @utils.need("setup")
    async def panels(self, inter: discord.Interaction):
        await inter.response.defer(ephemeral=True, thinking=True)
        done = []
        for cog_name in ("Verify", "Roles", "Tickets", "Staff", "Growth", "Fortnite"):
            cog = self.bot.get_cog(cog_name)
            if cog and hasattr(cog, "post_panels"):
                try:
                    done += await cog.post_panels(inter.guild)
                except discord.HTTPException as err:
                    done.append(f"⚠️ {cog_name}: {err.text}")
        await inter.followup.send("Posted:\n" + "\n".join(f"• {d}" for d in done), ephemeral=True)


async def setup(bot):
    await bot.add_cog(Setup(bot))
