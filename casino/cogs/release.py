"""🔓 /release @person: one command to let someone out, whether they're jailed or kidnapped.

👑 King: anyone · 👮 Sheriff: prisoners · 🦹 the kidnapper: their own hostage.
(/king free does the same. Ransom, bail, lines and escape still work for everyone else.)
"""
import discord
from discord import app_commands
from discord.ext import commands

from .. import config
from ..ui import oops

S = lambda name, default: getattr(config, name, default)  # noqa: E731


def is_king(member):
    return member.id == member.guild.owner_id or member.id in S("KING_IDS", [])


async def free(bot, interaction, user):
    """Frees `user` from jail and/or the van, if interaction.user is allowed to. Shared by /release and /king free."""
    from .kidnap import held
    from .sheriff import is_sheriff, jailed
    me = interaction.user
    j, h = jailed(user.id), held(user.id)
    if not j and not h:
        return await oops(interaction, f"😇 {user.display_name} isn't locked up anywhere.")
    king = is_king(me)
    can_jail = j and (king or is_sheriff(me))
    can_van = h and (king or me.id == h["kidnapper"])
    if not can_jail and not can_van:
        if j:
            return await oops(interaction, "🙅 Only the 👮 Sheriff or the King can release prisoners. "
                                           "Everyone else: pay their bail with `/jail`.")
        return await oops(interaction, "🙅 Only the King or their kidnapper can let them go. "
                                       "Everyone else: pay the ransom or try a rescue with `/hostages`.")
    who = "👑 The King" if king else ("👮 The Sheriff" if can_jail else f"🦹 {me.display_name}")
    await interaction.response.send_message(f"🔓 {who} lets **{user.display_name}** go.",
                                            allowed_mentions=discord.AllowedMentions.none())
    if can_jail:
        cog = bot.get_cog("Sheriff")
        if cog:
            await cog.release(interaction.guild_id, user.id, None)
    if can_van:
        cog = bot.get_cog("Kidnap")
        if cog:
            await cog.release(interaction.guild, user.id,
                              f"🕊️ **{user.display_name} is free!** {who} untied the ropes. No ransom.")


class Release(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="release", description="🔓 Let someone out of jail or the kidnapper's van")
    @app_commands.describe(user="Who to let out")
    @app_commands.guild_only()
    async def release(self, interaction: discord.Interaction, user: discord.Member):
        await free(self.bot, interaction, user)


async def setup(bot):
    await bot.add_cog(Release(bot))
