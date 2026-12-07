"""Join-to-create voice channels and /vc controls."""
import discord
from discord import app_commands
from discord.ext import commands

import db
import utils


async def make_temp_vc(guild: discord.Guild, owner: discord.Member, name: str, limit: int = 0):
    """Create a temp VC in the party chat category. Deleted when empty."""
    cat = utils.channel(guild, "cat_party")
    verified = utils.role(guild, "verified")
    ow = {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        guild.me: discord.PermissionOverwrite(view_channel=True, connect=True, manage_channels=True,
                                              move_members=True),
        owner: discord.PermissionOverwrite(view_channel=True, connect=True, speak=True),
    }
    if verified:
        ow[verified] = discord.PermissionOverwrite(view_channel=True, connect=True, speak=True)
    vc = await guild.create_voice_channel(name[:90], category=cat, user_limit=limit, overwrites=ow)
    db.run("INSERT OR REPLACE INTO temp_vcs (channel, guild, owner) VALUES (?,?,?)",
           (vc.id, guild.id, owner.id))
    return vc


def _owned_vc(member: discord.Member):
    if not member.voice or not member.voice.channel:
        return None, "Join your VC first."
    row = db.one("SELECT owner FROM temp_vcs WHERE channel=?", (member.voice.channel.id,))
    if not row:
        return None, "This isn't a Create VC channel."
    if row["owner"] != member.id and not utils.is_staff(member):
        return None, "Only the VC owner can do that."
    return member.voice.channel, None


class Voice(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        guild = member.guild
        create = utils.channel(guild, "create_vc")
        if create and after.channel and after.channel.id == create.id:
            try:
                vc = await make_temp_vc(guild, member, f"🎮 {member.display_name}'s VC")
                await member.move_to(vc)
            except discord.HTTPException:
                pass
        if before.channel and before.channel != after.channel:
            row = db.one("SELECT channel FROM temp_vcs WHERE channel=?", (before.channel.id,))
            if row and len(before.channel.members) == 0:
                db.run("DELETE FROM temp_vcs WHERE channel=?", (before.channel.id,))
                try:
                    await before.channel.delete(reason="Temp VC empty")
                except discord.HTTPException:
                    pass

    vc = app_commands.Group(name="vc", description="Control your own voice channel")

    @vc.command(name="lock", description="Stop new people joining your VC")
    async def lock(self, inter: discord.Interaction):
        ch, err = _owned_vc(inter.user)
        if err:
            return await inter.response.send_message(err, ephemeral=True)
        verified = utils.role(inter.guild, "verified")
        if verified:
            await ch.set_permissions(verified, view_channel=True, connect=False)
        await inter.response.send_message("🔒 VC locked.", ephemeral=True)

    @vc.command(name="unlock", description="Let people join your VC again")
    async def unlock(self, inter: discord.Interaction):
        ch, err = _owned_vc(inter.user)
        if err:
            return await inter.response.send_message(err, ephemeral=True)
        verified = utils.role(inter.guild, "verified")
        if verified:
            await ch.set_permissions(verified, view_channel=True, connect=True, speak=True)
        await inter.response.send_message("🔓 VC unlocked.", ephemeral=True)

    @vc.command(name="rename", description="Rename your VC")
    async def rename(self, inter: discord.Interaction, name: app_commands.Range[str, 1, 60]):
        ch, err = _owned_vc(inter.user)
        if err:
            return await inter.response.send_message(err, ephemeral=True)
        await ch.edit(name=name)
        await inter.response.send_message(f"✏️ Renamed to **{name}**.", ephemeral=True)

    @vc.command(name="limit", description="Set how many people can join (0 = no limit)")
    async def limit(self, inter: discord.Interaction, amount: app_commands.Range[int, 0, 99]):
        ch, err = _owned_vc(inter.user)
        if err:
            return await inter.response.send_message(err, ephemeral=True)
        await ch.edit(user_limit=amount)
        await inter.response.send_message(f"👥 Limit set to **{amount or 'none'}**.", ephemeral=True)

    @vc.command(name="kick", description="Kick someone from your VC")
    async def kick(self, inter: discord.Interaction, member: discord.Member):
        ch, err = _owned_vc(inter.user)
        if err:
            return await inter.response.send_message(err, ephemeral=True)
        if member.voice and member.voice.channel == ch:
            await member.move_to(None)
        await ch.set_permissions(member, connect=False)
        await inter.response.send_message(f"👢 {member.mention} removed from your VC.", ephemeral=True)


async def setup(bot):
    await bot.add_cog(Voice(bot))
