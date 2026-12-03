"""🧙‍♀️ The Witch: the King hires one (/king assign witch).

/curse @person   a random curse for CURSE_MINUTES (one curse per person, the witch waits CURSE_COOLDOWN_MINUTES):
                 🐸 Frog (nickname becomes "🐸 name") · 💀 Hex (next win pays half) · 🧈 Butterfingers (next /work pays 0)
                 Shields block curses. Witchcraft is a crime: it goes on the witch's record (👮 witch hunt!).
/brew            a random potion every BREW_HOURS: 🧪 Luck potion · 👻 Invisibility potion · 💚 Antidote
                 Sell or give them away with /give.
✨ Lift curse   a button on every curse message (Witch only; charge them with /give... or don't 😏)
"""
import random
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .. import config
from ..bank import bank
from ..ui import oops

S = lambda name, default: getattr(config, name, default)  # noqa: E731
CURSES = {
    "frog": "🐸 Frog",
    "hex": "💀 Hex (next win pays half)",
    "butter": "🧈 Butterfingers (next /work pays nothing)",
}


def data():
    d = bank.data.setdefault("witch", {})
    for key in ("curses", "last_curse", "last_brew"):
        d.setdefault(key, {})
    return d


def is_witch(member):
    return any(r.name == S("WITCH_ROLE", "🧙‍♀️ Witch") for r in getattr(member, "roles", []))


def curse_of(uid):
    c = data()["curses"].get(str(uid))
    return c if c and c["until"] > time.time() else None


def use_curse(uid, kind):
    """For other cogs: True (and the curse is used up) if they have this curse right now."""
    c = curse_of(uid)
    if c and c["kind"] == kind:
        data()["curses"].pop(str(uid), None)
        bank.dirty = True
        return True
    return False


def hex_hook(uid, bet, payout):
    """💀 Hex: the next win pays half."""
    if payout > bet and use_curse(uid, "hex"):
        bank.take(uid, (payout - bet) // 2)


class LiftCurse(discord.ui.View):
    """✨ under a curse message: only a Witch can press it (sell it, or be nice)."""

    def __init__(self, cog, victim):
        super().__init__(timeout=S("CURSE_MINUTES", 30) * 60)
        self.cog, self.victim = cog, victim

    @discord.ui.button(label="Lift curse", emoji="✨", style=discord.ButtonStyle.secondary)
    async def lift_it(self, interaction, button):
        if not is_witch(interaction.user):
            return await interaction.response.send_message("🙅 Only the Witch can lift curses. Or a 💚 Antidote.",
                                                           ephemeral=True)
        if not curse_of(self.victim.id):
            return await interaction.response.edit_message(view=None)
        await self.cog.lift(interaction.guild, self.victim.id)
        await interaction.response.edit_message(view=None)
        await interaction.followup.send(f"✨ {interaction.user.mention} waves her wand... {self.victim.mention}'s curse is lifted!",
                                        allowed_mentions=discord.AllowedMentions(users=[self.victim]))


class Witch(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        if hex_hook not in bank.hooks:
            bank.hooks.append(hex_hook)
        self.ticker.start()

    async def cog_unload(self):
        self.ticker.cancel()

    async def lift(self, guild, uid):
        """Removes a curse (and the frog nickname)."""
        c = data()["curses"].pop(str(uid), None)
        bank.dirty = True
        if c and c["kind"] == "frog" and guild:
            member = guild.get_member(int(uid))
            if member:
                try:
                    await member.edit(nick=c.get("old_nick"), reason="The frog curse wore off")
                except discord.HTTPException:
                    pass

    @tasks.loop(minutes=1)
    async def ticker(self):
        now = time.time()
        for uid, c in list(data()["curses"].items()):
            if c["until"] <= now:
                await self.lift(self.bot.get_guild(c.get("guild", 0)), uid)

    @ticker.before_loop
    async def before(self):
        await self.bot.wait_until_ready()

    @app_commands.command(name="curse", description="🧙‍♀️ (Witch) Put a random curse on someone")
    @app_commands.guild_only()
    async def curse(self, interaction: discord.Interaction, victim: discord.Member):
        witch, guild, now = interaction.user, interaction.guild, time.time()
        if not is_witch(witch):
            return await oops(interaction, "🙅 You're not a witch. You just waved a stick around. 🪄")
        if victim.bot or victim.id == witch.id:
            return await oops(interaction, "🤨 Pick a real victim.")
        if victim.id == guild.owner_id or victim.id in S("KING_IDS", []):
            return await oops(interaction, "👑 The King's crown reflects the curse. You turn into a frog for a second. 🐸")
        from .items import shield_message
        if shield_message(victim):
            return await oops(interaction, shield_message(victim).replace("Not today", "The curse bounces off"))
        if curse_of(victim.id):
            return await oops(interaction, f"🧙‍♀️ {victim.display_name} is already cursed. Don't be greedy.")
        wait = int(data()["last_curse"].get(str(witch.id), 0) + S("CURSE_COOLDOWN_MINUTES", 60) * 60 - now)
        from .events import active
        if wait > 0 and not active("fullmoon"):  # (🌕 Full Moon: no waiting)
            return await oops(interaction, f"🧙‍♀️ Your cauldron is still bubbling. {wait // 60 + 1} min.")
        data()["last_curse"][str(witch.id)] = now
        text = await self.cast(guild, victim, witch.id)
        await interaction.response.send_message(text, allowed_mentions=discord.AllowedMentions(users=[victim]),
                                                view=LiftCurse(self, victim))

    async def cast(self, guild, victim, by_id, kind=None):
        """Puts a curse on someone (checks already done). Returns the announcement text. Used by /curse and the Full Moon."""
        now = time.time()
        kind = kind or random.choice(list(CURSES))
        minutes = S("CURSE_MINUTES", 30)
        rec = {"kind": kind, "label": CURSES[kind], "until": now + minutes * 60, "by": by_id, "guild": guild.id}
        extra = ""
        if kind == "frog":
            rec["old_nick"] = victim.nick
            try:
                await victim.edit(nick=f"🐸 {victim.display_name}"[:32], reason="Cursed by the Witch")
            except discord.HTTPException:
                from .kingdom import report
                if not await report(guild, f"⚠️ I couldn't frog **{victim.display_name}**'s nickname: give me **Manage "
                                           "Nicknames** and put my role above theirs."):
                    extra = "\n-# (I couldn't change their nickname: give me **Manage Nicknames**. Imagine it.)"
        data()["curses"][str(victim.id)] = rec
        bank.dirty = True
        from . import badges
        if by_id:
            from .sheriff import log_crime
            log_crime(by_id, "witchcraft", victim.id)
            badges.count(by_id, "curses")
        if kind == "frog":
            badges.unlock(victim.id, "ribbit")
        intro = random.choice(["🧙‍♀️ *Eye of newt, toe of frog...*", "🧙‍♀️ *Bubble bubble, toil and trouble...*",
                               "🧙‍♀️ *Abra-ca-DON'T...*"])
        what = {"frog": f"{victim.mention} has been turned into a **🐸 FROG**! Ribbit.",
                "hex": f"{victim.mention} has been **💀 HEXED**! Their next win pays half.",
                "butter": f"{victim.mention} has **🧈 BUTTERFINGERS**! Their next paycheck slips right out of their hands."}[kind]
        return f"{intro}\n{what}\n-# Lasts {minutes} min · 💚 an Antidote or the Witch can break it{extra}"

    @app_commands.command(name="brew", description="🧙‍♀️ (Witch) Brew a random potion")
    async def brew(self, interaction: discord.Interaction):
        witch, now = interaction.user, time.time()
        if not is_witch(witch):
            return await oops(interaction, "🙅 You put random stuff in a pot. It's soup now. Only the Witch can brew.")
        wait = int(data()["last_brew"].get(str(witch.id), 0) + S("BREW_HOURS", 2) * 3600 - now)
        if wait > 0:
            h, m = divmod(-(-wait // 60), 60)
            return await oops(interaction, f"🫕 The cauldron needs {f'{h}h ' if h else ''}{m}m to cool down.")
        data()["last_brew"][str(witch.id)] = now
        from .items import POTIONS, give_item, label
        key = random.choice(list(POTIONS))
        give_item(witch.id, key)
        await interaction.response.send_message(
            f"🫕 *bubble bubble...* {witch.mention} brewed a **{label(key)}**!\n-# {POTIONS[key][3]} · "
            f"sell it or hand it out with `/give`")


async def setup(bot):
    await bot.add_cog(Witch(bot))
