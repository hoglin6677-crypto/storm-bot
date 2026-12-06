"""Verification button, welcome messages and the info posts in @.001 drop in."""
import discord
from discord.ext import commands

import config
import db
import utils

MIN_ACCOUNT_DAYS = 3  # brand-new accounts must wait (stops alt raids)


class VerifyView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Verify", emoji="✅", style=discord.ButtonStyle.success,
                       custom_id="storm:verify")
    async def verify(self, inter: discord.Interaction, _):
        member = inter.user
        r = utils.role(inter.guild, "verified")
        if not r:
            return await inter.response.send_message("Verification isn't set up yet.", ephemeral=True)
        if r in member.roles:
            return await inter.response.send_message("You're already verified! 🎉", ephemeral=True)
        age_days = (discord.utils.utcnow() - member.created_at).days
        if age_days < MIN_ACCOUNT_DAYS:
            await utils.log(inter.guild, "mod_updates", utils.embed(
                "⛔ Blocked new account", f"{member.mention} — account is {age_days} day(s) old",
                config.COLOR_BAD))
            return await inter.response.send_message(
                f"Your account is too new. Accounts must be at least {MIN_ACCOUNT_DAYS} days old. "
                "Open a ticket later if you think this is wrong.", ephemeral=True)
        await member.add_roles(r, reason="Verified")
        await inter.response.send_message(
            "✅ You're in! Grab your roles and find a squad. Welcome to the drop 🪂", ephemeral=True)
        general = utils.channel(inter.guild, "general")
        if general:
            e = utils.embed(None, f"🪂 {member.mention} just dropped into **{config.SERVER_NAME}**! "
                            f"We're now **{inter.guild.member_count}** strong.")
            e.set_thumbnail(url=member.display_avatar.url)
            await general.send(embed=e)


class Verify(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        bot.add_view(VerifyView())

    async def post_panels(self, guild: discord.Guild):
        out = []
        v = utils.channel(guild, "verification")
        if v:
            e = utils.embed("✅ Verification",
                            f"Welcome to **{config.SERVER_NAME}**!\n\n"
                            "Click **Verify** below to unlock the server.\n"
                            "By verifying you agree to the rules in rules-info.")
            await v.send(embed=e, view=VerifyView())
            out.append("verification panel")

        rules = utils.channel(guild, "rules")
        if rules:
            await rules.send(embed=utils.embed("📜 Rules", (
                "**1.** Be respectful. No hate, slurs or harassment.\n"
                "**2.** No spam, flooding or mass pings.\n"
                "**3.** No advertising outside self-promo.\n"
                "**4.** No NSFW, gore or shock content.\n"
                "**5.** No scams, fake links or selling accounts.\n"
                "**6.** No cheating talk or selling cheats.\n"
                "**7.** English in main chats so staff can moderate.\n"
                "**8.** Follow Discord's Terms of Service and Guidelines.\n"
                "**9.** Staff have the final say. Disagree? Open a ticket.")))
            out.append("rules")

        tut = utils.channel(guild, "tutorial")
        if tut:
            await tut.send(embed=utils.embed("📖 How this server works", (
                "**Find teammates:** use `/lfg` in the ready-up channels.\n"
                "**Get roles:** pick region, platform and rank in topics.\n"
                "**Your own VC:** join **➕ Create VC**.\n"
                "**Compete:** sign up for scrims in the arena and climb `/leaderboard`.\n"
                "**Level up:** chat to earn XP and unlock level roles.\n"
                "**Need help:** open a ticket in support.")))
            out.append("tutorial")

        tag = utils.channel(guild, "tag")
        if tag:
            await tag.send(embed=utils.embed(f"🏷️ Wear the {config.TAG} tag", (
                f"Show you're part of **{config.SERVER_NAME}** by wearing our server tag!\n\n"
                "**How:** User Settings → Profiles → Server Tag → pick us.\n"
                "**Perk:** open a Role request ticket to get the **Tag Wearer** role.")))
            out.append("server tag info")
        return out

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.bot:
            return
        try:
            await member.send(f"🪂 Welcome to **{member.guild.name}**! Verify in the verification "
                              "channel to unlock the server.")
        except discord.HTTPException:
            pass


async def setup(bot):
    await bot.add_cog(Verify(bot))
