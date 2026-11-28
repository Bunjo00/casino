"""🔒 /locked: one list of everything that's restricted in Gester.

It shows:
  - King-only commands (/king ...)
  - job-only commands (Tax Collector, Kidnapper)
  - admin-only commands (anything with default permissions, plus a few that check permissions themselves)
  - which channels the casino games are limited to
  - any locks set by hand in Server Settings > Integrations > Gester (roles, people, channels)
"""
import discord
from discord import app_commands
from discord.ext import commands

from .. import config
from ..bank import bank
from ..ui import PURPLE

S = lambda name, default: getattr(config, name, default)  # noqa: E731

# commands that check permissions/roles inside the code (Discord can't see these)
JOB_ONLY = {
    "tax": "🧾 Tax Collector", "taxday": "🧾 Tax Collector",
    "kidnap": "🦹 Kidnapper",
    "arrest": "👮 Sheriff",
    "curse": "🧙‍♀️ Witch", "brew": "🧙‍♀️ Witch", "uncurse": "🧙‍♀️ Witch",
    "investigate": "🕵️ Spy", "tip": "🕵️ Spy", "lines": "🔒 In Jail",
}
CHECKED_IN_CODE = {"execute": "Ban Members", "pardon": "Ban Members"}
PERMISSION_NAMES = {"manage_guild": "Manage Server", "administrator": "Administrator", "ban_members": "Ban Members"}


def needs(perms):
    """Readable names of the permissions a command needs."""
    on = [name for name, value in perms if value]
    return ", ".join(PERMISSION_NAMES.get(n, n.replace("_", " ").title()) for n in on) or "admins"


class Locked(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def discord_overrides(self, guild):
        """Locks set by hand in Server Settings > Integrations. Returns lines of text."""
        try:
            app_id = self.bot.application_id or (await self.bot.application_info()).id
            data = await self.bot.http.get_guild_application_command_permissions(app_id, guild.id)
        except Exception:
            return ["-# (couldn't read the Integrations settings)"]
        try:
            names = {c.id: c.name for c in await self.bot.tree.fetch_commands()}
            names.update({c.id: c.name for c in await self.bot.tree.fetch_commands(guild=guild)})
        except Exception:
            names = locals().get("names", {})
        lines = []
        for entry in data:
            cid = int(entry["id"])
            label = "every command" if cid == app_id else f"/{names.get(cid, '?')}"
            parts = []
            for p in entry.get("permissions", []):
                target, allowed = int(p["id"]), p["permission"]
                if p["type"] == 1:
                    who = "@everyone" if target == guild.id else f"<@&{target}>"
                elif p["type"] == 2:
                    who = f"<@{target}>"
                else:
                    who = "all channels" if target == guild.id - 1 else f"<#{target}>"
                parts.append(f"{'✅' if allowed else '⛔'} {who}")
            if parts:
                lines.append(f"`{label}` → " + " · ".join(parts))
        return lines

    @app_commands.command(name="locked", description="🔒 See every command that's restricted, and who can use it")
    @app_commands.guild_only()
    async def locked(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        king, admin = [], []
        for cmd in self.bot.tree.get_commands():
            if cmd.name == "king":
                king = [f"`/king {c.name}`" for c in cmd.commands]
            elif cmd.default_permissions is not None:
                subs = [f"`/{cmd.name} {c.name}`" for c in getattr(cmd, "commands", [])] or [f"`/{cmd.name}`"]
                admin.append(f"{', '.join(subs)} · needs **{needs(cmd.default_permissions)}**")
        admin += [f"`/{name}` · needs **{perm}**" for name, perm in CHECKED_IN_CODE.items()]

        def holders(role_name):
            role = discord.utils.get(guild.roles, name=role_name)
            return ", ".join(m.mention for m in role.members) if role and role.members else "nobody yet"

        jobs = {}
        for name, job in JOB_ONLY.items():
            jobs.setdefault(job, []).append(f"`/{name}`")
        job_lines = [f"{' '.join(cmds)} · **{job}** ({holders(S('TAX_COLLECTOR_ROLE', job) if 'Tax' in job else S('KIDNAPPER_ROLE', job))})"
                     for job, cmds in jobs.items()]

        channels = bank.channels(guild.id)
        embed = discord.Embed(title="🔒 Locked commands", color=PURPLE)
        embed.add_field(name="👑 King only", value=" ".join(king) + "\n-# the server owner" + (" + KING_IDS" if S("KING_IDS", []) else ""),
                        inline=False)
        embed.add_field(name="🎭 Royal jobs only", value="\n".join(job_lines), inline=False)
        embed.add_field(name="🛡️ Admins only", value="\n".join(admin)[:1024], inline=False)
        embed.add_field(name="🎰 Casino games only work in",
                        value=", ".join(f"<#{c}>" for c in sorted(channels)) if channels else "every channel (`/casino channel add` to limit)",
                        inline=False)
        hand = await self.discord_overrides(guild)
        embed.add_field(name="⚙️ Set by hand (Server Settings → Integrations → Gester)",
                        value="\n".join(hand)[:1024] if hand else "nothing extra", inline=False)
        embed.set_footer(text="Everything else: anyone can use")
        await interaction.followup.send(embed=embed, ephemeral=True)


async def setup(bot):
    await bot.add_cog(Locked(bot))
