"""🌟 Lucky Hour: once a day, at a random time (not at night), every casino win pays +LUCKY_HOUR_BONUS% for an hour.
Announced in the casino channel when it starts and ends. Switch: LUCKY_HOUR in settings.py.
"""
import random
import time
from datetime import datetime

import discord
from discord.ext import commands, tasks

from .. import config
from ..bank import bank
from ..ui import GOLD, coins

S = lambda name, default: getattr(config, name, default)  # noqa: E731


def state():
    return bank.data.setdefault("lucky_hour", {"day": "", "start": 0, "announced": False, "ended": True})


def active():
    st = state()
    return S("LUCKY_HOUR", True) and st["start"] <= time.time() < st["start"] + 3600


def lucky_hook(uid, bet, payout):
    if payout > bet and active():
        bonus = max(1, (payout - bet) * S("LUCKY_HOUR_BONUS", 25) // 100)
        bank.add(uid, bonus)
        bank.data.setdefault("lucky_hour_paid", {})
        bank.data["lucky_hour_paid"]["total"] = bank.data["lucky_hour_paid"].get("total", 0) + bonus


class LuckyHour(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        if lucky_hook not in bank.hooks:
            bank.hooks.append(lucky_hook)
        self.loop.start()

    async def cog_unload(self):
        self.loop.cancel()

    async def shout(self, text):
        for guild in self.bot.guilds:
            ids = sorted(bank.channels(guild.id))
            channel = guild.get_channel(ids[0]) if ids else None
            if channel:
                try:
                    await channel.send(embed=discord.Embed(description=text, color=GOLD))
                except discord.HTTPException:
                    pass

    @tasks.loop(minutes=1)
    async def loop(self):
        if not S("LUCKY_HOUR", True):
            return
        st, now = state(), datetime.now()
        today = now.strftime("%Y-%m-%d")
        if st["day"] != today:  # pick today's lucky hour (between 14:00 and 23:00 server time)
            hour = random.randint(*S("LUCKY_HOUR_RANGE", (14, 22)))
            start = now.replace(hour=hour, minute=random.choice([0, 15, 30, 45]), second=0, microsecond=0).timestamp()
            st.update(day=today, start=start, announced=False, ended=False)
            bank.dirty = True
        if not st["announced"] and st["start"] <= time.time() < st["start"] + 3600:
            st["announced"] = True
            bank.data["lucky_hour_paid"] = {"total": 0}
            bank.dirty = True
            await self.shout(f"🌟 **LUCKY HOUR!** 🌟\nFor the next hour every casino win pays **+{S('LUCKY_HOUR_BONUS', 25)}%**. "
                             f"Go go go! 🎰🃏🎡\n-# ends <t:{int(st['start'] + 3600)}:R>")
        elif st["announced"] and not st["ended"] and time.time() >= st["start"] + 3600:
            st["ended"] = True
            bank.dirty = True
            paid = bank.data.get("lucky_hour_paid", {}).get("total", 0)
            await self.shout(f"🌙 Lucky Hour is over. The casino handed out **{coins(paid)}** in bonuses. See you tomorrow! 👋")

    @loop.before_loop
    async def before(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(LuckyHour(bot))
