"""🏃 /escape: a quick mini game for hostages and prisoners.

Three ways out, one works (it's random every time). Win = you're out (prisoners: "jailbreak" goes on your record 👮).
Lose = caught: jail +ESCAPE_FAIL_MINUTES, or the kidnapper raises the ransom by ESCAPE_FAIL_RANSOM %.
One try every ESCAPE_COOLDOWN_MINUTES.
"""
import random
import time

import discord
from discord import app_commands
from discord.ext import commands

from .. import config
from ..bank import bank
from ..ui import GREEN, RED, coins, oops

S = lambda name, default: getattr(config, name, default)  # noqa: E731
JAIL_WAYS = [("🥄", "Dig with a spoon"), ("🔑", "Swipe the guard's keys"), ("🧱", "Climb the wall"),
             ("🧺", "Hide in the laundry"), ("🕳️", "Crawl through the vent")]
VAN_WAYS = [("🪟", "Smash the window"), ("🚪", "Kick the door"), ("🕳️", "Squeeze through the vent"),
            ("🪢", "Chew through the rope"), ("🐀", "Follow the rat")]
_last_try = {}


def tries():
    return bank.data.setdefault("escape", {})


class Escape(discord.ui.View):
    def __init__(self, cog, user, where):
        super().__init__(timeout=30)
        self.cog, self.user, self.where = cog, user, where
        ways = random.sample(JAIL_WAYS if where == "jail" else VAN_WAYS, 3)
        lucky = random.randrange(3)
        for i, (emoji, label) in enumerate(ways):
            button = discord.ui.Button(label=label, emoji=emoji, style=discord.ButtonStyle.secondary)
            button.callback = self.pick(i == lucky, f"{emoji} {label}")
            self.add_item(button)

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user.id:
            await interaction.response.send_message("🙅 Not your escape! Get yourself locked up first.", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        if getattr(self, "message", None):
            try:
                await self.message.edit(content="⌛ Too slow! The guard walked by. (`/escape` again later)", view=None)
            except discord.HTTPException:
                pass

    def pick(self, works, label):
        async def callback(interaction):
            self.stop()
            await self.cog.result(interaction, self.user, self.where, works, label)
        return callback


class EscapeCog(commands.Cog, name="EscapeGame"):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="escape", description="🏃 Try to break out (jail or a kidnapper's van)")
    @app_commands.guild_only()
    async def escape(self, interaction: discord.Interaction):
        from .kidnap import held
        from .sheriff import jailed
        uid = interaction.user.id
        where = "jail" if jailed(uid) else "van" if held(uid) else None
        if not where:
            return await oops(interaction, "😇 You're free! Nothing to escape from... except your responsibilities.")
        wait = int(tries().get(str(uid), 0) + S("ESCAPE_COOLDOWN_MINUTES", 15) * 60 - time.time())
        if wait > 0:
            return await oops(interaction, f"🥵 You're still out of breath from the last try. {wait // 60 + 1} min.")
        tries()[str(uid)] = time.time()
        bank.dirty = True
        intro = ("🔒 **JAILBREAK!** Pick your way out (one of these works):" if where == "jail" else
                 "📦 **ESCAPE THE VAN!** Pick your way out (one of these works):")
        view = Escape(self, interaction.user, where)
        await interaction.response.send_message(intro, view=view)
        try:
            view.message = await interaction.original_response()
        except discord.HTTPException:
            pass

    async def result(self, interaction, user, where, works, label):
        from .kidnap import held
        from .sheriff import jailed
        guild = interaction.guild
        if works:
            if where == "jail" and jailed(user.id):
                await interaction.response.edit_message(content=f"🏃 {label}... **{user.mention} ESCAPED FROM JAIL!** 🎉\n"
                                                                f"-# A jailbreak is a crime though. 👮 `/wanted`", view=None)
                from .sheriff import log_crime
                log_crime(user.id, "jailbreak")
                cog = self.bot.get_cog("Sheriff")
                if cog:
                    await cog.release(guild.id, user.id, None)
            elif where == "van" and held(user.id):
                await interaction.response.edit_message(content=f"🏃 {label}... **{user.mention} ESCAPED!** 🎉 "
                                                                f"The kidnapper gets nothing.", view=None)
                cog = self.bot.get_cog("Kidnap")
                if cog:
                    await cog.release(guild, user.id, f"🏃 **{user.display_name} escaped** from the kidnapper! No ransom. 😎")
            else:
                return await interaction.response.edit_message(content="😇 You're already out.", view=None)
            from . import badges
            badges.unlock(user.id, "houdini")
            return
        # caught!
        if where == "jail":
            from .sheriff import data as sheriff_data
            j = sheriff_data()["jail"].get(str(user.id))
            extra = S("ESCAPE_FAIL_MINUTES", 5)
            if j:
                j["until"] += extra * 60
            text = f"🚨 {label}... **CAUGHT!** The guards drag {user.mention} back. **+{extra} min** in jail."
        else:
            from .kidnap import data as kidnap_data
            rec = kidnap_data()["held"].get(str(user.id))
            text = f"🚨 {label}... **CAUGHT!**"
            if rec:
                more = rec["ransom"] * S("ESCAPE_FAIL_RANSOM", 10) // 100
                rec["ransom"] += more
                text += f" {rec['kname']} ties the knots tighter. Ransom is now **{coins(rec['ransom'])}** (+{coins(more)})."
        bank.dirty = True
        await interaction.response.edit_message(content=text + f"\n-# Try again in {S('ESCAPE_COOLDOWN_MINUTES', 15)} min.",
                                                view=None)


async def setup(bot):
    await bot.add_cog(EscapeCog(bot))
