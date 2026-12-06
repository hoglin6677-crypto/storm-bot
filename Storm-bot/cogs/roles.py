"""Self-role menus (region, platform, rank, pings) and booster thank-yous."""
import discord
from discord.ext import commands

import config
import utils


class RoleSelect(discord.ui.Select):
    def __init__(self, group_key: str):
        g = config.SELF_ROLES[group_key]
        self.group_key = group_key
        options = [discord.SelectOption(label=name, emoji=emoji, value=name)
                   for name, emoji in g["roles"]]
        super().__init__(
            placeholder=f"Pick your {g['title'].split(' ', 1)[1].lower()}…",
            min_values=0,
            max_values=1 if g["pick_one"] else len(options),
            options=options,
            custom_id=f"storm:roles:{group_key}",
        )

    async def callback(self, inter: discord.Interaction):
        g = config.SELF_ROLES[self.group_key]
        member = inter.user
        group_roles = {}
        for name, _ in g["roles"]:
            r = utils.role(inter.guild, f"self:{name}")
            if r:
                group_roles[name] = r
        want = set(self.values)
        add = [r for n, r in group_roles.items() if n in want and r not in member.roles]
        remove = [r for n, r in group_roles.items() if n not in want and r in member.roles]
        try:
            if remove:
                await member.remove_roles(*remove, reason="Self roles")
            if add:
                await member.add_roles(*add, reason="Self roles")
        except discord.Forbidden:
            return await inter.response.send_message(
                "I can't give that role. Ask staff to move the Storm role higher.", ephemeral=True)
        now = ", ".join(sorted(want)) or "none"
        await inter.response.send_message(f"✅ {g['title']}: **{now}**", ephemeral=True)


class RolesView(discord.ui.View):
    def __init__(self, group_key: str):
        super().__init__(timeout=None)
        self.add_item(RoleSelect(group_key))


class Roles(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        for key in config.SELF_ROLES:
            bot.add_view(RolesView(key))

    async def post_panels(self, guild: discord.Guild):
        ch = utils.channel(guild, "topics")
        if not ch:
            return []
        await ch.send(embed=utils.embed("‼️ Pick your roles",
                                        "Choose below so teammates can find you. "
                                        "Pick nothing in a menu to clear it."))
        for key, g in config.SELF_ROLES.items():
            hint = "Pick one." if g["pick_one"] else "Pick as many as you want."
            await ch.send(embed=utils.embed(g["title"], hint), view=RolesView(key))
        return ["self-role menus"]

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.premium_since is None and after.premium_since is not None:
            ch = utils.channel(after.guild, "boosters")
            if ch:
                e = utils.embed("💎 New booster!",
                                f"Thank you {after.mention} for boosting **{config.SERVER_NAME}**! "
                                "You now have booster chat and giveaways unlocked.", config.COLOR)
                e.set_thumbnail(url=after.display_avatar.url)
                await ch.send(content=after.mention, embed=e)


async def setup(bot):
    await bot.add_cog(Roles(bot))
