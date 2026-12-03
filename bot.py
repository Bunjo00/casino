"""🎰 The Casino: blackjack, the guillotine, slots, crash, mines, party games and a role shop, all in one bot.
Start it with:  python bot.py
"""
import asyncio
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

from casino import config
from casino.bank import bank
from casino.ui import CasinoError

COGS = ["economy", "blackjack", "guillotine", "arcade", "party", "reroll", "icebreaker", "loans", "steal", "kingdom", "kidnap", "locked", "botplayer", "sheriff", "items", "badges", "work", "witch", "council", "escape", "upkeep", "luckyhour", "dragging", "release", "events", "apply"]


class Casino(commands.Bot):
    async def setup_hook(self):
        for cog in COGS:
            await self.load_extension(f"casino.cogs.{cog}")
        self.tree.on_error = on_app_error
        self.tree.interaction_check = only_way_out
        from casino import botlog
        import asyncio

        def logs_channel():
            from casino.cogs.kingdom import area_channel
            for g in self.guilds:
                ch = area_channel(g, "logs")
                if ch:
                    return ch
            return None
        asyncio.create_task(botlog.flush_loop(logs_channel))
        if config.GUILD_ID:  # instant commands on your server
            guild = discord.Object(id=int(config.GUILD_ID))
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            self.tree.clear_commands(guild=None)
            await self.tree.sync()  # (removes old global copies so nothing shows twice)
        else:
            synced = await self.tree.sync()
        print(f"✅ {len(synced)} slash commands ready" + ("" if config.GUILD_ID else " (can take a few minutes to appear)"))
        self.saver = asyncio.create_task(bank.autosave())

    async def close(self):
        bank.save()
        print("💾 saved")
        await super().close()


LOOKING = {"balance", "profile", "leaderboard", "wanted", "jail", "jobs", "treasury", "help", "hostages", "locked",
           "shop"}  # (looking at things is fine, doing things isn't)
LOOKING |= {"badges", "inventory"}
JAIL_ALLOWED = LOOKING  # (the /jail panel has the ways out: lines, escape, bail)
HOSTAGE_ALLOWED = LOOKING  # (the /hostages panel has the ways out)


async def only_way_out(interaction):
    """In jail or kidnapped: every command is blocked except the ways out."""
    name = interaction.command.qualified_name.split()[0] if interaction.command else ""
    from casino.cogs.kidnap import held
    from casino.cogs.sheriff import jail_message, jailed
    uid = interaction.user.id
    from casino.cogs.apply import approved
    if interaction.guild and not approved(interaction.user):
        raise CasinoError("📝 You need to be let in first: press **Apply** in #apply.")
    from casino.cogs.kingdom import blocked_by
    off = blocked_by(interaction.guild_id, name) if interaction.guild_id else None
    if off:
        raise CasinoError(f"⛔ The King has switched off **{off}** for now.")
    from casino.cogs.kingdom import wrong_area
    elsewhere = wrong_area(interaction, name)
    if elsewhere:
        raise CasinoError(elsewhere)
    if jailed(uid) and name not in JAIL_ALLOWED:
        raise CasinoError(jail_message(uid))
    if held(uid) and name not in HOSTAGE_ALLOWED:
        raise CasinoError("📦 Mmmph! You're tied up in a trunk. All you can do is beg for a ransom (`/hostages`) or try to 🏃 escape.")
    return True


async def on_app_error(interaction, error):
    if isinstance(error, CasinoError):
        msg = str(error)
    elif isinstance(error, app_commands.CommandOnCooldown):
        msg = f"⏳ Slow down! Try again in {error.retry_after:.0f}s."
    elif isinstance(error, app_commands.MissingPermissions):
        msg = "🚫 Only the royal executioners (mods) can do that."
    elif isinstance(error, app_commands.CheckFailure):
        msg = "🚫 You can't use that here."
    else:
        original = getattr(error, "original", error)
        print(f"⚠️ /{interaction.command.name if interaction.command else '?'}: {original!r}")
        msg = f"⚠️ Something broke: `{original}`"
    try:
        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)
    except discord.HTTPException:
        pass


def main():
    load_dotenv(os.path.join(HERE, ".env"))
    token = (os.getenv("DISCORD_TOKEN") or os.getenv("Discord_Token") or os.getenv("TOKEN") or "").strip().strip('"')
    if not token:
        raise SystemExit("❌ No token found. Add a variable DISCORD_TOKEN with your bot token "
                         "(Railway: Variables tab · your PC: the .env file next to bot.py).")
    from casino import botlog
    botlog.install(getattr(config, "LOG_EVERYTHING", False))
    intents = discord.Intents.default()
    intents.members = True  # /reroll cleans up roles of people who left (needs "Server Members Intent")
    try:
        make_bot(intents).run(token)
    except discord.PrivilegedIntentsRequired:
        print("⚠️ 'Server Members Intent' is off in the Developer Portal (Bot tab). "
              "Starting anyway; /reroll just won't clean up old roles by itself.")
        intents.members = False
        make_bot(intents).run(token)


def make_bot(intents):
    bot = Casino(command_prefix=commands.when_mentioned, intents=intents, help_command=None)

    @bot.event
    async def on_ready():
        print(f"🟢 Gester online as {bot.user}, the casino is open!")
    return bot


if __name__ == "__main__":
    main()
