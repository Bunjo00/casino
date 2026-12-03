"""🎉 Random events: Gester throws something fun into the chat every now and then. No new commands for players,
just buttons. The King: /king event (start one now / see them) · /king toggle 🎉 Random events.

Only when people are around (someone used Gester in the last EVENT_NEEDS_ACTIVITY_MINUTES), never in quiet hours.
Posted in the 🎉 Events area (/king here), else the casino channel.

Each event is one function below + one line in EVENTS. Its weight in settings.py EVENT_WEIGHTS (0 = never).
  🪙 coinrain    coins fall: the first few to click Grab split them
  🏦 heist       rob the Royal Treasury together: more robbers = better odds; fail = everyone goes to jail
  🏇 race        bet on a horse, watch the race
  🎁 crate       a mystery crate: coins, an item... or a bomb
  🐉 boss        a boss shows up: every casino win hits it; beat it together for a reward
  🚨 crimewave   30 min: robbing/stealing works more often, the Sheriff's fines are doubled
  🌕 fullmoon    1 hour: the Witch curses without waiting, and random curses fall on people
  🤖 gremlin     Gremlin challenges someone to a coinflip (with his own coins)
"""
import asyncio
import random
import time

import discord
from discord.ext import commands, tasks

from .. import config
from ..bank import bank
from ..ui import GOLD, GREEN, RED, coins

S = lambda name, default: getattr(config, name, default)  # noqa: E731
_timed = {}      # timed events running right now: name -> (guild id, ends at)
_recent = {}     # guild id -> {user id: last time they used Gester}
_boss = {}       # guild id -> boss fight


def active(name, guild_id=None):
    """Is this timed event (crimewave, fullmoon, boss) on right now?"""
    run = _timed.get(name)
    return bool(run and time.time() < run[1] and (guild_id is None or run[0] == guild_id))


def recent_people(guild, minutes=60):
    cutoff = time.time() - minutes * 60
    ids = [uid for uid, t in _recent.get(guild.id, {}).items() if t > cutoff]
    return [m for m in (guild.get_member(i) for i in ids) if m and not m.bot]


def boss_hook(uid, bet, payout):
    """🐉 every casino win hits the boss."""
    if payout <= bet:
        return
    for gid, b in _boss.items():
        if time.time() < b["ends"] and b["hp"] > 0:
            hit = payout - bet
            b["hp"] = max(0, b["hp"] - hit)
            b["hits"][uid] = b["hits"].get(uid, 0) + hit


# ---------------------------------------------------------------- the events
async def coinrain(cog, channel):
    pile = random.randint(*S("COINRAIN_PILE", (400, 1500)))
    spots = S("COINRAIN_SPOTS", 5)
    grabbed = []

    class Grab(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=90)

        @discord.ui.button(label="Grab!", emoji="🪙", style=discord.ButtonStyle.green)
        async def grab(self, interaction, button):
            from .kidnap import held_message
            if held_message(interaction.user.id):
                return await interaction.response.send_message(held_message(interaction.user.id), ephemeral=True)
            if interaction.user.id in [u.id for u, _ in grabbed]:
                return await interaction.response.send_message("🤲 You already grabbed some, greedy!", ephemeral=True)
            share = random.randint(pile // (spots * 2), pile // spots + 1)
            grabbed.append((interaction.user, share))
            bank.add(interaction.user.id, share)
            bank.dirty = True
            done = len(grabbed) >= spots
            if done:
                self.stop()
            await interaction.response.edit_message(embed=embed(done), view=None if done else self)

    def embed(done=False):
        e = discord.Embed(title="🪙 IT'S RAINING COINS!" if not done else "🪙 The coin rain is over!", color=GOLD,
                          description=f"About **{coins(pile)}** is falling from the sky. First **{spots}** to grab get some!\n\n"
                                      + "\n".join(f"🤲 {u.mention} grabbed **{coins(c)}**" for u, c in grabbed))
        return e
    view = Grab()
    msg = await channel.send(embed=embed(), view=view)
    await view.wait()
    if len(grabbed) < spots:
        await msg.edit(embed=embed(True).set_footer(text="The rest blew away in the wind 🌬️"), view=None)


async def heist(cog, channel):
    k = bank.kingdom()
    loot = min(S("HEIST_MAX_LOOT", 6000), k["treasury"] * S("HEIST_LOOT_PCT", 8) // 100)
    if loot < 300:
        return await coinrain(cog, channel)  # (the treasury is too empty to rob)
    crew = []
    minutes = S("HEIST_JOIN_MINUTES", 3)

    class Join(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=minutes * 60)

        @discord.ui.button(label="Join the heist", emoji="🦹", style=discord.ButtonStyle.red)
        async def join(self, interaction, button):
            from .kidnap import held_message
            u = interaction.user
            if held_message(u.id):
                return await interaction.response.send_message(held_message(u.id), ephemeral=True)
            if u.id == interaction.guild.owner_id:
                return await interaction.response.send_message("👑 Robbing your own bank? The guards are confused.", ephemeral=True)
            if u in crew:
                return await interaction.response.send_message("🦹 You're already in. Act natural.", ephemeral=True)
            crew.append(u)
            await interaction.response.edit_message(embed=plan())

    def plan():
        odds = min(S("HEIST_MAX_ODDS", 0.75), S("HEIST_BASE_ODDS", 0.2) + S("HEIST_ODDS_PER_ROBBER", 0.1) * len(crew))
        return discord.Embed(title="🏦 A BANK HEIST IS BEING PLANNED", color=RED,
                             description=f"The Royal Treasury has **{coins(k['treasury'])}**. Up for grabs: **{coins(loot)}**.\n"
                                         f"More robbers = better odds. Fail = everyone goes to 🔒 jail.\n\n"
                                         f"🦹 Crew ({len(crew)}): " + (", ".join(u.mention for u in crew) or "nobody yet") +
                                         f"\n🎲 Odds right now: **{int(odds * 100)}%** · starts <t:{int(start)}:R>")
    start = time.time() + minutes * 60
    view = Join()
    msg = await channel.send(embed=plan(), view=view)
    await view.wait()
    if len(crew) < S("HEIST_MIN_CREW", 2):
        return await msg.edit(embed=discord.Embed(title="🏦 Heist called off", color=GOLD,
                                                  description="Not enough robbers showed up. The guards never knew. 🤫"), view=None)
    odds = min(S("HEIST_MAX_ODDS", 0.75), S("HEIST_BASE_ODDS", 0.2) + S("HEIST_ODDS_PER_ROBBER", 0.1) * len(crew))
    await msg.edit(embed=discord.Embed(title="🏦 The heist begins...", color=RED,
                                       description="🚐 The van pulls up... 🧨 the vault door... 🤫"), view=None)
    await asyncio.sleep(4)
    from .sheriff import log_crime
    if random.random() < odds and bank.treasury_take(loot, "🏦 bank heist"):
        each = loot // len(crew)
        for u in crew:
            bank.add(u.id, each)
            log_crime(u.id, "heist")
        await msg.edit(embed=discord.Embed(title="🏦💰 THE HEIST WORKED!", color=GREEN,
                                           description=f"The crew got away with **{coins(loot)}**! Everyone gets **{coins(each)}**.\n"
                                                       "-# It's on their record though... 👮 `/wanted`"))
    else:
        jail = cog.bot.get_cog("Sheriff")
        mins = S("HEIST_JAIL_MINUTES", 15)
        for u in crew:
            if jail:
                await jail.jail_for(channel.guild, u, mins, "heist", channel.id)
        await msg.edit(embed=discord.Embed(title="🚨 BUSTED!", color=RED,
                                           description=f"The alarm went off! The whole crew is in 🔒 jail for **{mins} min**: "
                                                       + ", ".join(u.mention for u in crew)))


async def race(cog, channel):
    horses = random.sample(["🐎", "🦄", "🐢", "🐇", "🦆", "🐖", "🦖", "🐌"], 4)
    names = [f"{h} {n}" for h, n in zip(horses, random.sample(["Thunder", "Sir Gallops", "Lightning", "Lasagna", "Bob",
                                                                "Zoomies", "Sparkles", "Turbo", "Doug", "Biscuit"], 4))]
    stake = S("RACE_BET", 100)
    bets = {}

    class Bet(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=S("RACE_BET_SECONDS", 75))
            for i, n in enumerate(names):
                b = discord.ui.Button(label=n.split(" ", 1)[1], emoji=n.split(" ")[0], style=discord.ButtonStyle.secondary)
                b.callback = self.pick(i)
                self.add_item(b)

        def pick(self, i):
            async def cb(interaction):
                from .kidnap import held_message
                uid = interaction.user.id
                if held_message(uid):
                    return await interaction.response.send_message(held_message(uid), ephemeral=True)
                if uid in bets:
                    return await interaction.response.send_message("🏇 You already bet!", ephemeral=True)
                if not bank.take(uid, stake):
                    return await interaction.response.send_message(f"💸 A bet costs {coins(stake)}.", ephemeral=True)
                bets[uid] = i
                bank.dirty = True
                await interaction.response.edit_message(embed=board())
            return cb

    def board():
        lines = [f"{n} · {sum(1 for v in bets.values() if v == i)} bets" for i, n in enumerate(names)]
        return discord.Embed(title="🏇 HORSE RACE! Place your bets", color=GOLD,
                             description=f"Bet **{coins(stake)}** on a racer. Winners split the pot (+{S('RACE_HOUSE_BONUS', 50)}% "
                                         f"from the house).\n\n" + "\n".join(lines))
    view = Bet()
    msg = await channel.send(embed=board(), view=view)
    await view.wait()
    if not bets:
        return await msg.edit(embed=discord.Embed(title="🏇 Race cancelled", description="Nobody bet. The horses went home. 🐴",
                                                  color=GOLD), view=None)
    pos, length = [0, 0, 0, 0], 12
    while max(pos) < length:
        for i in range(4):
            pos[i] = min(length, pos[i] + random.choice([0, 1, 1, 2, 3]))
        track = "\n".join(f"🏁{'·' * (length - p)}{names[i].split(' ')[0]}{'·' * p}| {names[i].split(' ', 1)[1]}"
                          for i, p in enumerate(pos))
        await msg.edit(embed=discord.Embed(title="🏇 THEY'RE OFF!", description=f"```\n{track}\n```", color=GOLD), view=None)
        await asyncio.sleep(1.6)
    best = max(pos)
    winner = random.choice([i for i, p in enumerate(pos) if p == best])
    pot = stake * len(bets) * (100 + S("RACE_HOUSE_BONUS", 50)) // 100
    winners = [uid for uid, i in bets.items() if i == winner]
    each = pot // len(winners) if winners else 0
    for uid in winners:
        bank.add(uid, each)
    bank.dirty = True
    await msg.edit(embed=discord.Embed(title=f"🏆 {names[winner]} WINS!", color=GREEN,
                                       description=(f"Winners: {', '.join(f'<@{u}>' for u in winners)} get **{coins(each)}** each!"
                                                    if winners else "Nobody bet on them. The house keeps the pot. 🏠")))


async def crate(cog, channel):
    class Open(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=300)

        @discord.ui.button(label="Open it", emoji="🎁", style=discord.ButtonStyle.blurple)
        async def open_it(self, interaction, button):
            from .kidnap import held_message
            uid = interaction.user.id
            if held_message(uid):
                return await interaction.response.send_message(held_message(uid), ephemeral=True)
            self.stop()
            roll = random.random()
            if roll < 0.5:
                got = random.randint(100, 800)
                bank.add(uid, got)
                text = f"💰 {interaction.user.mention} opened it: **{coins(got)}**!"
            elif roll < 0.8:
                from .items import ITEMS, give_item, label
                key = random.choice(list(ITEMS))
                give_item(uid, key)
                text = f"🎒 {interaction.user.mention} opened it: a **{label(key)}**!"
            else:
                lost = min(500, bank.balance(uid) // 10)
                bank.take(uid, lost)
                bank.treasury_add(lost, "🎁 crate bomb")
                text = f"💣 **BOOM!** It was a trap. {interaction.user.mention} loses **{coins(lost)}**. 🤡"
            bank.dirty = True
            await interaction.response.edit_message(embed=discord.Embed(title="🎁 The crate is open!", description=text,
                                                                        color=GOLD), view=None)
    view = Open()
    msg = await channel.send(embed=discord.Embed(title="🎁 A mystery crate fell from the sky!", color=GOLD,
                                                 description="The first one to open it gets what's inside... "
                                                             "coins? an item? 💣 Something worse?"), view=view)
    if await view.wait():
        await msg.edit(embed=discord.Embed(title="🎁 The crate rolled away...", description="Nobody was brave enough. 🐔",
                                           color=GOLD), view=None)


async def boss(cog, channel):
    gid = channel.guild.id
    people = max(3, len(recent_people(channel.guild)))
    hp = S("BOSS_HP_PER_PERSON", 1500) * people
    name = random.choice(["🐉 Gold-Eating Dragon", "👹 The Tax Ogre", "🦑 Casino Kraken", "🤖 Robo-Dealer 3000",
                          "🧌 Bridge Troll of Debt"])
    minutes = S("BOSS_MINUTES", 60)
    b = {"hp": hp, "max": hp, "hits": {}, "ends": time.time() + minutes * 60}
    _boss[gid] = b
    _timed["boss"] = (gid, b["ends"])

    def card():
        filled = round(10 * b["hp"] / b["max"])
        top = sorted(b["hits"].items(), key=lambda x: -x[1])[:5]
        return discord.Embed(title=f"{name} attacks the casino!", color=RED,
                             description=f"❤️ {'🟥' * filled}{'⬛' * (10 - filled)} **{b['hp']:,} / {b['max']:,}**\n"
                                         f"Every casino win hits it (your winnings = damage). Beat it <t:{int(b['ends'])}:R>!\n\n"
                                         + "\n".join(f"⚔️ <@{u}>: {d:,}" for u, d in top))
    msg = await channel.send(embed=card())
    last = -1
    while time.time() < b["ends"] and b["hp"] > 0:
        await asyncio.sleep(20)
        if b["hp"] != last:
            last = b["hp"]
            try:
                await msg.edit(embed=card())
            except discord.HTTPException:
                pass
    _timed.pop("boss", None)
    _boss.pop(gid, None)
    if b["hp"] <= 0:
        reward = S("BOSS_REWARD", 300)
        for uid, dmg in b["hits"].items():
            bank.add(uid, reward + dmg // 10)
        bank.dirty = True
        await channel.send(embed=discord.Embed(title=f"🏆 {name} is DEFEATED!", color=GREEN,
                                               description=f"Everyone who fought gets **{coins(reward)}** + a bonus for their damage!\n"
                                                           + "\n".join(f"⚔️ <@{u}>" for u in b["hits"])))
    else:
        await channel.send(embed=discord.Embed(title=f"🏃 {name} got away...", color=GOLD,
                                               description=f"It still had **{b['hp']:,}** HP. Next time, gamble harder. 🎰"))


async def crimewave(cog, channel):
    minutes = S("CRIME_WAVE_MINUTES", 30)
    _timed["crimewave"] = (channel.guild.id, time.time() + minutes * 60)
    await channel.send(embed=discord.Embed(title="🚨 CRIME WAVE!", color=RED,
                                           description=f"For **{minutes} minutes**, `/rob` and `/steal` work way more often...\n"
                                                       "but the 👮 Sheriff's fines are **doubled**. Feeling lucky? 🦹"))
    await asyncio.sleep(minutes * 60)
    _timed.pop("crimewave", None)
    await channel.send("🚓 The crime wave is over. The streets are calm again... for now.")


async def fullmoon(cog, channel):
    minutes = S("FULL_MOON_MINUTES", 60)
    _timed["fullmoon"] = (channel.guild.id, time.time() + minutes * 60)
    await channel.send(embed=discord.Embed(title="🌕 FULL MOON", color=0x8E44AD,
                                           description=f"For **{minutes} minutes** the 🧙‍♀️ Witch curses without waiting, and wild "
                                                       "curses fall on random people. Keep a 💚 Antidote close..."))
    witch = cog.bot.get_cog("Witch")
    from .items import shield_message
    from .witch import curse_of
    end = time.time() + minutes * 60
    while time.time() < end:
        await asyncio.sleep(S("FULL_MOON_CURSE_EVERY", 15) * 60)
        if time.time() >= end:
            break
        pool = [m for m in recent_people(channel.guild) if m.id != channel.guild.owner_id and not curse_of(m.id)
                and not shield_message(m)]
        if pool and witch:
            victim = random.choice(pool)
            text = await witch.cast(channel.guild, victim, None)
            await channel.send("🌕 *A wild curse falls from the moon...*\n" + text,
                               allowed_mentions=discord.AllowedMentions(users=[victim]))
    _timed.pop("fullmoon", None)
    await channel.send("🌅 The sun rises. The full moon is over.")


async def gremlin(cog, channel):
    guild = channel.guild
    from .botplayer import allowed
    grem = next((m for m in guild.members if m.bot and allowed(m)), None)
    people = [m for m in recent_people(guild) if m.id != guild.owner_id]
    stake = S("GREMLIN_CHALLENGE_BET", 100)
    if not grem or not people or bank.balance(grem.id) < stake:
        return await crate(cog, channel)
    target = random.choice(people)

    class Duel(discord.ui.View):
        def __init__(self):
            super().__init__(timeout=180)

        @discord.ui.button(label="Accept", emoji="🪙", style=discord.ButtonStyle.green)
        async def accept(self, interaction, button):
            if interaction.user.id != target.id:
                return await interaction.response.send_message("🙅 Gremlin didn't challenge YOU. (yet)", ephemeral=True)
            if not bank.take(target.id, stake):
                return await interaction.response.send_message(f"💸 You need {coins(stake)}.", ephemeral=True)
            if not bank.take(grem.id, stake):
                bank.add(target.id, stake)
                return await interaction.response.send_message("🤖 Gremlin is broke now lol. You win by default... of nothing.")
            self.stop()
            won = random.random() < 0.5
            bank.add(target.id if won else grem.id, stake * 2)
            bank.dirty = True
            await interaction.response.edit_message(embed=discord.Embed(
                title="🪙 *flip...*", color=GREEN if won else RED,
                description=(f"**{target.display_name} WINS** {coins(stake * 2)}! {grem.mention} is crying. 😭" if won else
                             f"**{grem.display_name} WINS** {coins(stake * 2)}! Get rekt, {target.mention}. 😈")), view=None)

        @discord.ui.button(label="Chicken out", emoji="🐔", style=discord.ButtonStyle.secondary)
        async def run(self, interaction, button):
            if interaction.user.id != target.id:
                return await interaction.response.send_message("🙅 Not your duel.", ephemeral=True)
            self.stop()
            await interaction.response.edit_message(embed=discord.Embed(
                title="🐔 BAWK BAWK", description=f"{target.mention} chickened out. {grem.mention} wins by intimidation.",
                color=GOLD), view=None)
    view = Duel()
    msg = await channel.send(content=target.mention, embed=discord.Embed(
        title=f"🤖 {grem.display_name} challenges {target.display_name}!", color=GOLD,
        description=f"A coinflip for **{coins(stake)}** each. Winner takes **{coins(stake * 2)}**. You scared? 😏"), view=view)
    if await view.wait():
        await msg.edit(embed=discord.Embed(title="⌛ No answer...", color=GOLD,
                                           description=f"{target.display_name} pretended not to see it. Suspicious. 👀"), view=None)


#            name: (label, function)
EVENTS = {
    "coinrain": ("🪙 Coin Rain", coinrain),
    "heist": ("🏦 Bank Heist", heist),
    "race": ("🏇 Horse Race", race),
    "crate": ("🎁 Mystery Crate", crate),
    "boss": ("🐉 Boss Raid", boss),
    "crimewave": ("🚨 Crime Wave", crimewave),
    "fullmoon": ("🌕 Full Moon", fullmoon),
    "gremlin": ("🤖 Gremlin's Challenge", gremlin),
}


def weights():
    w = {"coinrain": 4, "heist": 2, "race": 3, "crate": 3, "boss": 2, "crimewave": 1, "fullmoon": 1, "gremlin": 2}
    w.update(S("EVENT_WEIGHTS", {}))
    return {k: v for k, v in w.items() if k in EVENTS and v > 0}


def state():
    return bank.data.setdefault("events", {"next": 0})


class Events(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.running = set()  # guild ids with an event going

    async def cog_load(self):
        from ..bank import bank as b
        if boss_hook not in b.hooks:
            b.hooks.append(boss_hook)
        self.loop.start()

    async def cog_unload(self):
        self.loop.cancel()

    @commands.Cog.listener()
    async def on_interaction(self, interaction):
        if interaction.guild and not interaction.user.bot:
            _recent.setdefault(interaction.guild.id, {})[interaction.user.id] = time.time()

    def channel_for(self, guild):
        from .kingdom import area_channel
        ch = area_channel(guild, "events")
        if ch:
            return ch
        ids = sorted(bank.channels(guild.id))
        return guild.get_channel(ids[0]) if ids else None

    async def start(self, guild, name=None):
        """Starts an event now (random one if no name). Returns what started, or why not."""
        if guild.id in self.running:
            return "⏳ An event is already going."
        channel = self.channel_for(guild)
        if not channel:
            return "📍 No channel for events: use `/king here area:🎉 Events` (or set the casino channel)."
        w = weights()
        name = name or (random.choices(list(w), list(w.values()))[0] if w else None)
        if not name:
            return "🎉 All events have weight 0 in settings.py."
        label, fn = EVENTS[name]
        self.running.add(guild.id)

        async def go():
            try:
                await fn(self, channel)
            except Exception as e:
                print(f"⚠️ event {name}: {e!r}")
            finally:
                self.running.discard(guild.id)
        asyncio.create_task(go())
        return f"🎉 Started **{label}** in {channel.mention}!"

    def quiet(self):
        q = S("EVENT_QUIET_HOURS", S("ICE_QUIET_HOURS", (2, 10)))
        if not q:
            return False
        hour = (time.gmtime().tm_hour + S("ICE_UTC_OFFSET", 4)) % 24
        start, end = q
        return start <= hour < end if start < end else (hour >= start or hour < end)

    @tasks.loop(minutes=5)
    async def loop(self):
        if not S("EVENTS", True) or self.quiet():
            return
        st = state()
        if time.time() < st.get("next", 0):
            return
        low, high = S("EVENT_EVERY_MINUTES", (90, 180))
        st["next"] = time.time() + random.randint(low, high) * 60
        bank.dirty = True
        from .kingdom import is_on
        for guild in self.bot.guilds:
            if is_on(guild.id, "events") and recent_people(guild, S("EVENT_NEEDS_ACTIVITY_MINUTES", 30)):
                await self.start(guild)

    @loop.before_loop
    async def before(self):
        await self.bot.wait_until_ready()
        st = state()
        if st.get("next", 0) < time.time():
            st["next"] = time.time() + random.randint(20, 60) * 60  # (not right after a restart)


async def setup(bot):
    await bot.add_cog(Events(bot))
