"""🧹 Housekeeping: every few hours, forget old stuff so casino.json (and memory) don't grow forever.

Cooldown timestamps, expired crimes, expired shields, old intel, made-channel lists... everything that only
matters for a few hours or days gets dropped once it's stale. Nobody notices anything, it just stays small and fast.
"""
import time

from discord.ext import commands, tasks

from ..bank import bank

DAY = 86400


def prune_times(d, older_than):
    """{key: timestamp} -> drop entries older than this many seconds."""
    if not isinstance(d, dict):
        return 0
    now, gone = time.time(), 0
    for k in list(d):
        v = d[k]
        if isinstance(v, (int, float)) and now - v > older_than:
            del d[k]
            gone += 1
    return gone


def tidy():
    data, gone = bank.data, 0
    k = data.get("kidnap", {})
    for key, age in (("cooldown", 2 * DAY), ("protected", 2 * DAY), ("rescue_last", DAY)):
        gone += prune_times(k.get(key), age)
    if isinstance(k.get("made_vans"), list):
        k["made_vans"] = k["made_vans"][-10:]
    st = data.get("steal", {})
    gone += prune_times(st.get("last"), 2 * DAY) + prune_times(st.get("robbed"), DAY)
    sh = data.get("sheriff", {})
    gone += prune_times(sh.get("last_arrest"), DAY) + prune_times(sh.get("last_spy"), DAY)
    for uid in list(sh.get("crimes", {})):
        from .sheriff import record
        fresh = record(uid)
        if fresh:
            sh["crimes"][uid] = fresh
        else:
            del sh["crimes"][uid]
            gone += 1
    for spy, found in list(sh.get("intel", {}).items()):
        gone += prune_times(found, 3 * DAY)
        if not found:
            del sh["intel"][spy]
    for uid in list(sh.get("tips", {})):
        if uid not in sh.get("crimes", {}):
            del sh["tips"][uid]
    if isinstance(sh.get("made_cells"), list):
        sh["made_cells"] = sh["made_cells"][-10:]
    w = data.get("witch", {})
    gone += prune_times(w.get("last_curse"), DAY) + prune_times(w.get("last_brew"), DAY)
    gone += prune_times(data.get("escape"), DAY)
    for uid, eff in list(data.get("effects", {}).items()):
        if isinstance(eff.get("shield"), (int, float)) and eff["shield"] < time.time():
            eff.pop("shield")
        if not eff:
            del data["effects"][uid]
    for uid, inv in list(data.get("items", {}).items()):
        if not inv:
            del data["items"][uid]
    for gid, acts in data.get("council", {}).get("activity", {}).items():
        gone += prune_times(acts, 120 * DAY)  # (people who left long ago)
    if gone:
        bank.dirty = True
    return gone


class Upkeep(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.loop.start()

    async def cog_unload(self):
        self.loop.cancel()

    @tasks.loop(hours=6)
    async def loop(self):
        try:
            gone = tidy()
            if gone:
                print(f"🧹 tidied {gone} old entries")
        except Exception as e:
            print(f"⚠️ upkeep: {e!r}")

    @loop.before_loop
    async def before(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(Upkeep(bot))
