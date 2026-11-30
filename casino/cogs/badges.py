"""🏅 Achievements: badges that unlock by themselves, pay a reward, and get announced in the shop channel.

/badges [@person]  see someone's collection (and what's still locked)
They show on /profile too. Announcements go to the "🛒 Shop & badges" area (/king here), else the casino channel.
"""
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .. import config
from ..bank import bank
from ..ui import GOLD, coins

S = lambda name, default: getattr(config, name, default)  # noqa: E731

#        key: (emoji, name, how to get it, reward)
BADGES = {
    "rookie": ("🎲", "Rookie", "play your first game", 50),
    "lucky": ("✨", "Beginner's Luck", "win a game", 50),
    "regular": ("🎰", "Regular", "play 100 games", 300),
    "furniture": ("🪑", "Part of the Furniture", "play 1,000 games", 1500),
    "natural": ("🃏", "Natural", "get a blackjack on the deal", 200),
    "jackpot": ("💥", "Jackpot", "win 5,000+ in one game", 500),
    "tengrand": ("💵", "Ten Grand", "have 10,000 coins", 300),
    "fatcat": ("💰", "Fat Cat", "have 100,000 coins", 1000),
    "broke": ("🫠", "Rock Bottom", "hit 0 coins", 100),
    "shift": ("👷", "First Shift", "work your first shift", 50),
    "workaholic": ("💼", "Workaholic", "work 100 shifts", 500),
    "boss": ("🏆", "Top of the Ladder", "reach the top level in a career", 1000),
    "heist": ("🦹", "First Heist", "pull off a robbery or role theft", 100),
    "mastermind": ("🎭", "Mastermind", "pull off 10 heists", 500),
    "hostage": ("📦", "Survivor", "get kidnapped (and live)", 100),
    "hero": ("🦸", "Hero", "rescue a hostage", 300),
    "jailbird": ("🔒", "Jailbird", "get arrested 3 times", 100),
    "bart": ("✍️", "Bart Simpson", "write your way out of jail", 100),
    "card": ("🃏", "Monopoly Money", "use a Get Out of Jail card", 50),
    "lawman": ("👮", "Lawman", "make 10 arrests", 500),
    "debtfree": ("🕊️", "Debt-Free", "pay off a bank loan", 200),
    "generous": ("🎁", "Generous", "give away 1,000 coins in total", 200),
    "houdini": ("🏃", "Houdini", "escape from jail or a kidnapper", 300),
    "ribbit": ("🐸", "Ribbit", "get turned into a frog by the Witch", 50),
    "hexmaster": ("🧙‍♀️", "Hex Master", "curse 10 people", 500),
}
SECRET = {"heist", "mastermind"}  # (crime badges: DM'd privately and hidden from others, or they'd snitch)

COUNTERS = {  # counter -> [(how many, badge)]
    "games": [(1, "rookie"), (100, "regular"), (1000, "furniture")],
    "shifts": [(1, "shift"), (100, "workaholic")],
    "heists": [(1, "heist"), (10, "mastermind")],
    "jailed": [(3, "jailbird")],
    "arrests": [(10, "lawman")],
    "given": [(1000, "generous")],
    "curses": [(10, "hexmaster")],
}


def me(uid):
    d = bank.data.setdefault("badges", {}).setdefault(str(uid), {})
    d.setdefault("have", {})
    d.setdefault("n", {})
    return d


def news():
    return bank.data.setdefault("badge_news", [])


def unlock(uid, key):
    """Gives a badge (once): reward + announcement. Safe to call any time."""
    if not S("ACHIEVEMENTS", True) or key not in BADGES or key in me(uid)["have"]:
        return
    me(uid)["have"][key] = time.time()
    bank.add(uid, BADGES[key][3])
    news().append([uid, key])
    bank.dirty = True


def count(uid, counter, n=1):
    d = me(uid)["n"]
    d[counter] = d.get(counter, 0) + n
    bank.dirty = True
    for need, key in COUNTERS.get(counter, []):
        if d[counter] >= need:
            unlock(uid, key)


def check_balance(uid):
    bal = bank.balance(uid)
    if bal >= 10_000:
        unlock(uid, "tengrand")
    if bal >= 100_000:
        unlock(uid, "fatcat")
    if bal <= 0:
        unlock(uid, "broke")


def game_hook(uid, bet, payout):
    count(uid, "games")
    if payout > bet:
        unlock(uid, "lucky")
        if payout - bet >= 5000:
            unlock(uid, "jackpot")
    check_balance(uid)


def summary(uid, own=True):
    have = [k for k in me(uid)["have"] if k in BADGES and (own or k not in SECRET)]
    return f"{len(have)}/{len(BADGES)} " + "".join(BADGES[k][0] for k in have)


class Badges(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        if game_hook not in bank.hooks:
            bank.hooks.append(game_hook)
        self.announcer.start()

    async def cog_unload(self):
        self.announcer.cancel()

    @tasks.loop(seconds=15)
    async def announcer(self):
        if not news():
            return
        queue = list(news())
        news().clear()
        bank.dirty = True
        from .kingdom import area_channel
        for uid, key in queue:
            emoji, name, how, reward = BADGES[key]
            if key in SECRET:  # 🤫 only they find out
                user = self.bot.get_user(int(uid))
                if user:
                    try:
                        await user.send(f"🤫 Psst... you unlocked a **secret badge**: **{emoji} {name}** *({how})* "
                                        f"+{coins(reward)}\n-# Nobody else can see this one.")
                    except discord.HTTPException:
                        pass
                continue
            for guild in self.bot.guilds:
                member = guild.get_member(int(uid))
                if not member:
                    continue
                channel = area_channel(guild, "badges") or area_channel(guild, "shop")
                if channel is None:
                    ids = sorted(bank.channels(guild.id))
                    channel = guild.get_channel(ids[0]) if ids else None
                if channel:
                    try:
                        await channel.send(f"🏅 {member.mention} unlocked **{emoji} {name}**! *({how})* +{coins(reward)}",
                                           allowed_mentions=discord.AllowedMentions.none())
                    except discord.HTTPException:
                        pass

    @announcer.before_loop
    async def before(self):
        await self.bot.wait_until_ready()

    @app_commands.command(name="badges", description="🏅 Achievements (yours or someone's)")
    async def badges(self, interaction: discord.Interaction, user: discord.Member = None):
        user = user or interaction.user
        own = user.id == interaction.user.id
        have = {k for k in me(user.id)["have"] if own or k not in SECRET}
        got = [f"{e} **{n}**" + (" 🤫" if k in SECRET else "") for k, (e, n, how, r) in BADGES.items() if k in have]
        locked = [f"🔒 {n} · *{how}* (+{r:,})" for k, (e, n, how, r) in BADGES.items()
                  if k not in have and (own or k not in SECRET)]
        embed = discord.Embed(title=f"🏅 {user.display_name}'s badges · {len(have)}/{len(BADGES)}", color=GOLD)
        embed.add_field(name="✅ Unlocked", value="\n".join(got) or "none yet... go do something!", inline=False)
        if locked:
            embed.add_field(name="🔒 Still to find", value="\n".join(locked)[:1024], inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=own and any(k in SECRET for k in have))


async def setup(bot):
    await bot.add_cog(Badges(bot))
