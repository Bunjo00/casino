"""🛒 Shop items: things you buy in /shop and keep in your /inventory.

🛡️ Shield        1h safe from /rob, /steal and /kidnap (used right away)
🔓 Lockpick      better /steal chance (used up automatically on your next steal)
🃏 Jail card     use it in jail to walk out
🧨 Smoke bomb    escape the next kidnapping (used up automatically)
🕶️ Disguise      the Spy's next /spy on you fails (used up automatically)
🍀 Lucky charm   +LUCKY_BONUS% on your next game win (use it first)

Prices: ITEM_PRICES in settings.py.
"""
import time

import discord
from discord import app_commands
from discord.ext import commands

from .. import config
from ..bank import bank
from ..ui import GOLD, coins, oops

S = lambda name, default: getattr(config, name, default)  # noqa: E731

ITEMS = {
    "shield": ("🛡️", "Shield", 500, "1 hour safe from rob, steal and kidnap (starts when you buy it)"),
    "lockpick": ("🔓", "Lockpick", 300, "much better chance on your next /steal (used automatically)"),
    "jailcard": ("🃏", "Get Out of Jail card", 800, "use it in jail to walk right out"),
    "smoke": ("🧨", "Smoke bomb", 400, "escape the next kidnapping (used automatically)"),
    "disguise": ("🕶️", "Disguise", 600, "the Spy's next investigation of you fails (used automatically)"),
    "charm": ("🍀", "Lucky charm", 200, "use it: +10% on your next game win"),
}


# 🧙‍♀️ potions: only the Witch can make them (/brew), then sell or give them away (/give)
POTIONS = {
    "luckpotion": ("🧪", "Luck potion", 0, "use it: +25% on your next win"),
    "invis": ("👻", "Invisibility potion", 0, "the Spy's next investigation of you fails (used automatically)"),
    "antidote": ("💚", "Antidote", 0, "use it to break a curse on you"),
}
ALL = {**ITEMS, **POTIONS}


def price(key):
    return S("ITEM_PRICES", {}).get(key, ITEMS[key][2])


def label(key):
    return f"{ALL[key][0]} {ALL[key][1]}"


def inv(uid):
    return bank.data.setdefault("items", {}).setdefault(str(uid), {})


def effects(uid):
    return bank.data.setdefault("effects", {}).setdefault(str(uid), {})


def has(uid, key):
    return inv(uid).get(key, 0) > 0


def take_item(uid, key):
    """Uses up one. True if they had it."""
    if not has(uid, key):
        return False
    inv(uid)[key] -= 1
    if inv(uid)[key] <= 0:
        inv(uid).pop(key)
    bank.dirty = True
    return True


def give_item(uid, key, n=1):
    inv(uid)[key] = inv(uid).get(key, 0) + n
    bank.dirty = True


def shielded(uid):
    """Seconds of shield left (0 = none)."""
    return max(0, int(effects(uid).get("shield", 0) - time.time()))


def shield_message(member):
    left = shielded(member.id)
    return f"🛡️ {member.display_name} has a shield up for {left // 60 + 1} more min. Not today." if left else None


def charm_hook(uid, bet, payout):
    """Lucky charm (+LUCKY_BONUS%) or luck potion (+25%) on the next win, once."""
    if payout > bet:
        luck = effects(uid).pop("charm", None)
        if luck:
            pct = S("LUCKY_BONUS", 10) if luck is True else int(luck)
            bank.add(uid, max(1, (payout - bet) * pct // 100))
            bank.dirty = True


USABLE = ("jailcard", "charm", "luckpotion", "antidote")  # (the rest work by themselves)


class UseButtons(discord.ui.View):
    def __init__(self, cog, uid, keys):
        super().__init__(timeout=300)
        self.cog, self.uid = cog, uid
        for k in keys:
            b = discord.ui.Button(label=f"Use {ALL[k][1]}", emoji=ALL[k][0], style=discord.ButtonStyle.blurple)
            b.callback = self.go(k)
            self.add_item(b)

    def go(self, key):
        async def callback(interaction):
            await self.cog.use(interaction, key)
        return callback


class Items(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        if charm_hook not in bank.hooks:
            bank.hooks.append(charm_hook)

    @app_commands.command(name="inventory", description="🎒 Your items")
    async def inventory(self, interaction: discord.Interaction, user: discord.Member = None):
        user = user or interaction.user
        lines = [f"{label(k)} ×{n}" for k, n in inv(user.id).items() if k in ALL]
        if shielded(user.id):
            lines.append(f"🛡️ *shield up: {shielded(user.id) // 60 + 1} min left*")
        if effects(user.id).get("charm"):
            lines.append(f"🍀 *luck active: +{effects(user.id)['charm'] if effects(user.id)['charm'] is not True else 10}% on your next win*")
        from .witch import curse_of
        c = curse_of(user.id)
        if c:
            lines.append(f"🧙‍♀️ *cursed: {c['label']}*")
        mine = user.id == interaction.user.id
        embed = discord.Embed(title=f"🎒 {user.display_name}'s stuff", color=GOLD,
                              description="\n".join(lines) or "Empty. Just lint and a bus ticket. `/shop`")
        if mine and lines:
            embed.set_footer(text="Use something with the buttons · give it away with /give")
        usable = [k for k in USABLE if has(user.id, k)] if mine else []
        if usable:
            return await interaction.response.send_message(embed=embed, view=UseButtons(self, user.id, usable), ephemeral=True)
        await interaction.response.send_message(embed=embed, ephemeral=mine)

    async def use(self, interaction, item):
        """item = a key like "jailcard" (from the 🎒 buttons under /inventory)."""
        uid = interaction.user.id
        if not has(uid, item):
            return await oops(interaction, f"🎒 You don't have a {label(item)}. `/shop`")
        if item == "jailcard":
            from .sheriff import jailed
            j = jailed(uid)
            if not j:
                return await oops(interaction, "😇 You're not in jail. Save it for later.")
            take_item(uid, "jailcard")
            await interaction.response.send_message(f"🃏 {interaction.user.mention} slapped down a **Get Out of Jail card**!")
            cog = self.bot.get_cog("Sheriff")
            if cog:
                await cog.release(j["guild"], uid, None)
            from . import badges
            badges.unlock(uid, "card")
        elif item == "antidote":
            from .witch import curse_of
            if not curse_of(uid):
                return await oops(interaction, "💚 You're not cursed. Save it for when the Witch gets you.")
            take_item(uid, "antidote")
            cog = self.bot.get_cog("Witch")
            if cog:
                await cog.lift(interaction.guild, uid)
            await interaction.response.send_message(f"💚 {interaction.user.mention} drank an **Antidote**. The curse is broken! ✨")
        else:
            if effects(uid).get("charm"):
                return await oops(interaction, "🍀 You already have some luck going. One at a time!")
            take_item(uid, item)
            pct = 25 if item == "luckpotion" else S("LUCKY_BONUS", 10)
            effects(uid)["charm"] = pct
            await interaction.response.send_message(f"{ALL[item][0]} Luck active: +{pct}% on your next win.",
                                                    ephemeral=True)



async def buy_item(interaction, key):
    """Called by the /shop menu for items."""
    uid = interaction.user.id
    cost = price(key)
    if not bank.take(uid, cost):
        return await oops(interaction, f"💸 A {label(key)} costs {coins(cost)}. You have {coins(bank.balance(uid))}.")
    if key == "shield":
        effects(uid)["shield"] = max(time.time(), effects(uid).get("shield", 0)) + S("SHIELD_MINUTES", 60) * 60
        text = f"🛡️ {interaction.user.mention} raised a **Shield** for {S('SHIELD_MINUTES', 60)} min. Robbers, cry."
    else:
        give_item(uid, key)
        text = f"🛒 {interaction.user.mention} bought a **{label(key)}**. `/inventory`"
    bank.dirty = True
    await interaction.response.send_message(text + f"\n-# Left: {coins(bank.balance(uid))}")


async def setup(bot):
    await bot.add_cog(Items(bot))
