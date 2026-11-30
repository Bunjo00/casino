"""💼 Careers: /work (the first time you pick a job, 🔄 to change it). Get paid once in a while. Level up every LEVEL_SHIFTS shifts.

Each job plays differently (pay, how often, a special). 15% of shifts something funny happens.
The 💻 Hacker earns big but can get caught: that's a crime on their record (/wanted, the Sheriff, the Spy...).
👑 Royal payday: once a week the treasury pays the royal jobs a salary (ROYAL_SALARIES), posted in the court.

Settings: the WORK_ / LEVEL_ / ROYAL_ lines in settings.py.
"""
import random
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .. import config
from ..bank import bank
from ..ui import GOLD, GREEN, RED, coins, oops

S = lambda name, default: getattr(config, name, default)  # noqa: E731

#   key: emoji, name, pay range, minutes between shifts, level titles, what's special
CAREERS = {
    "miner": ("⛏️", "Miner", (90, 130), 60, ["Rock Kicker", "Miner", "Tunnel Boss", "Gem Lord", "Mountain King"],
              "steady pay · 5% chance of a 💎 gem (×5)"),
    "chef": ("🍳", "Chef", (70, 140), 60, ["Dishwasher", "Line Cook", "Sous Chef", "Head Chef", "Gordon"],
             "medium pay · 30% chance of tips"),
    "streamer": ("🎮", "Streamer", (5, 450), 60, ["0 Viewers", "Lurker Magnet", "Partner", "Big Streamer", "Legend"],
                 "pure chaos: tiny or HUGE donations"),
    "courier": ("🚚", "Courier", (55, 85), 30, ["Bike Kid", "Delivery Guy", "Van Driver", "Fleet Boss", "Speed Demon"],
                "lower pay, but you can work every 30 min"),
    "hacker": ("💻", "Hacker", (150, 260), 60, ["Script Kiddie", "Hacker", "Black Hat", "Mastermind", "Ghost"],
               "big pay · 20% chance to get caught (it's a crime 👮)"),
}
EVENTS = [  # (chance weight, multiplier, text)
    (3, 2.0, "A celebrity showed up and tipped everyone! **Double pay!** 🤩"),
    (3, 1.5, "Your boss was in a good mood. **+50% bonus.** 😊"),
    (2, 0.0, "You fell asleep on the job. **No pay.** 😴"),
    (2, 0.5, "You broke something expensive. **Half pay.** 💥"),
    (2, 1.0, "A raccoon stole your lunch. Still got paid though. 🦝"),
    (1, 3.0, "You found a wallet and the owner gave you a reward. **Triple pay!** 👛"),
]


def data():
    d = bank.data.setdefault("work", {})
    d.setdefault("people", {})
    d.setdefault("payday", {})
    return d


def person(uid):
    p = data()["people"].setdefault(str(uid), {})
    p.setdefault("career", None)
    p.setdefault("shifts", {})
    p.setdefault("last", 0)
    return p


def level_of(p, career):
    titles = CAREERS[career][4]
    return min(len(titles) - 1, p["shifts"].get(career, 0) // S("LEVEL_SHIFTS", 10))


def title(p, career):
    return CAREERS[career][4][level_of(p, career)]


class JobPicker(discord.ui.View):
    def __init__(self, cog, uid):
        super().__init__(timeout=300)
        self.cog, self.uid = cog, uid
        pick = discord.ui.Select(placeholder="💼 Pick a job...", options=[
            discord.SelectOption(label=v[1], emoji=v[0], value=k, description=v[5][:100]) for k, v in CAREERS.items()])
        pick.callback = self.picked
        self.add_item(pick)
        self.pick = pick

    async def picked(self, interaction):
        if interaction.user.id != self.uid:
            return await oops(interaction, "🙅 Pick your own job with `/work`.")
        p = person(self.uid)
        key = self.pick.values[0]
        p["career"] = key
        bank.dirty = True
        e, n = CAREERS[key][:2]
        await interaction.response.edit_message(
            content=f"{e} You're now a **{n}** ({title(p, key)}). Now `/work`!", embed=None, view=None)


class ChangeJob(discord.ui.View):
    def __init__(self, cog, uid):
        super().__init__(timeout=120)
        self.cog, self.uid = cog, uid

    @discord.ui.button(label="Change job", emoji="🔄", style=discord.ButtonStyle.secondary)
    async def change(self, interaction, button):
        if interaction.user.id != self.uid:
            return await oops(interaction, "🙅 Not your job! `/work` for your own.")
        await interaction.response.send_message(embed=self.cog.careers_embed(self.uid), view=JobPicker(self.cog, self.uid),
                                                ephemeral=True)


class Work(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.payday.start()

    async def cog_unload(self):
        self.payday.cancel()

    def careers_embed(self, uid):
        p = person(uid)
        embed = discord.Embed(title="💼 Pick a job", color=GOLD,
                              description="Choose from the menu below. Your progress in each job is kept if you switch.")
        for k, (e, n, pay, every, titles, special) in CAREERS.items():
            mine = f"\n✅ **yours** · {title(p, k)} (level {level_of(p, k) + 1})" if p["career"] == k else \
                (f"\n-# you were: {title(p, k)}" if p["shifts"].get(k) else "")
            embed.add_field(name=f"{e} {n}", value=f"{coins(pay[0])}-{pay[1]} · every {every} min\n{special}{mine}",
                            inline=False)
        return embed

    @app_commands.command(name="work", description="💼 Work a shift and get paid")
    async def work(self, interaction: discord.Interaction):
        uid, now = interaction.user.id, time.time()
        p = person(uid)
        if not p["career"]:
            return await interaction.response.send_message(embed=self.careers_embed(uid), view=JobPicker(self, uid),
                                                           ephemeral=True)
        key = p["career"]
        e, n, (low, high), every, titles, _ = CAREERS[key]
        wait = int(p["last"] + every * S("WORK_COOLDOWN_SCALE", 1.0) * 60 - now)
        if wait > 0:
            return await oops(interaction, f"😮‍💨 You're on break. Back to work in **{wait // 60 + 1} min**.")
        p["last"] = now
        old_level = level_of(p, key)
        pay = random.randint(low, high)
        extra = []
        if key == "streamer" and random.random() < 0.08:
            pay = random.randint(800, 2000)
            extra.append("🎉 **A whale donated!**")
        if key == "miner" and random.random() < 0.05:
            pay *= 5
            extra.append("💎 **You found a gem!** ×5")
        if key == "chef" and random.random() < 0.30:
            tip = random.randint(20, 80)
            pay += tip
            extra.append(f"💵 Tips: +{tip}")
        if key == "hacker" and random.random() < S("HACKER_CATCH_CHANCE", 0.20):
            from .sheriff import log_crime
            log_crime(uid, "hack")
            bank.dirty = True
            return await interaction.response.send_message(embed=discord.Embed(
                color=RED, title="💻 TRACE DETECTED",
                description=f"{interaction.user.mention}'s hack got traced! **No pay**, and it's on your record now. 👮\n"
                            f"-# Better hope the Sheriff isn't watching `/wanted`..."))
        from .witch import use_curse
        if use_curse(uid, "butter"):
            p["shifts"][key] = p["shifts"].get(key, 0) + 1
            bank.dirty = True
            return await interaction.response.send_message(
                f"🧈 {interaction.user.mention} worked a whole shift... and the paycheck **slipped right out of their "
                f"hands** into a drain. **+🪙 0**. (Cursed by the Witch 🧙‍♀️)")
        event = ""
        if random.random() < S("WORK_EVENT_CHANCE", 0.15):
            weights = [w for w, _, _ in EVENTS]
            _, mult, event = random.choices(EVENTS, weights)[0]
            pay = int(pay * mult)
        pay = int(pay * (1 + 0.1 * old_level))  # (+10% per level)
        bank.add(uid, pay)
        p["shifts"][key] = p["shifts"].get(key, 0) + 1
        bank.dirty = True
        from . import badges
        badges.count(uid, "shifts")
        badges.check_balance(uid)
        new_level = level_of(p, key)
        lines = [f"{e} {random.choice(SHIFT_LINES[key])}", *extra]
        if event:
            lines.append(event)
        lines.append(f"**+{coins(pay)}**")
        if new_level > old_level:
            lines.append(f"🎉 **PROMOTED!** You're now a **{titles[new_level]}** (+10% pay)")
            if new_level == len(titles) - 1:
                badges.unlock(uid, "boss")
        embed = discord.Embed(title=f"{e} {title(p, key)} {interaction.user.display_name}", color=GREEN,
                              description="\n".join(lines))
        left = S("LEVEL_SHIFTS", 10) - p["shifts"][key] % S("LEVEL_SHIFTS", 10)
        embed.set_footer(text=(f"{left} shifts to the next promotion · " if new_level < len(titles) - 1 else "Max level · ")
                              + f"Balance: {bank.balance(uid):,} · next shift in {every} min")
        await interaction.response.send_message(embed=embed, view=ChangeJob(self, uid))

    # ---------- 👑 royal payday ----------
    @tasks.loop(minutes=30)
    async def payday(self):
        if not S("ROYAL_PAYDAY", True):
            return
        from .kingdom import JOBS, area_channel, is_on, job_role_name
        for guild in self.bot.guilds:
            last = data()["payday"].get(str(guild.id), 0)
            if not last:
                data()["payday"][str(guild.id)] = time.time()  # (first payday a week from now)
                bank.dirty = True
                continue
            if time.time() - last < 7 * 86400:
                continue
            data()["payday"][str(guild.id)] = time.time()
            bank.dirty = True
            paid = []
            for job, salary in S("ROYAL_SALARIES", {}).items():
                if job not in JOBS or salary <= 0:
                    continue
                role = discord.utils.get(guild.roles, name=job_role_name(job))
                for m in (role.members if role else []):
                    if bank.treasury_take(salary):
                        bank.add(m.id, salary)
                        secret = JOBS[job].get("secret")
                        paid.append(f"{JOBS[job]['emoji']} {'❓ a certain someone' if secret else m.mention}: {coins(salary)}")
            channel = area_channel(guild, "court")
            if paid and channel:
                try:
                    await channel.send(embed=discord.Embed(title="👑 Royal Payday", color=GOLD,
                                                           description="The treasury pays the King's servants:\n" +
                                                                       "\n".join(paid)),
                                       allowed_mentions=discord.AllowedMentions.none())
                except discord.HTTPException:
                    pass

    @payday.before_loop
    async def before(self):
        await self.bot.wait_until_ready()


SHIFT_LINES = {
    "miner": ["You swung a pickaxe for an hour.", "You dug a very respectable hole.", "You found rocks. Lots of rocks.",
              "You mined so hard a dwarf saluted you."],
    "chef": ["You flipped 200 burgers.", "Nobody got food poisoning today. Probably.", "You yelled 'YES CHEF' 47 times.",
             "You made a soup. It was soup."],
    "streamer": ["You streamed for 3 hours. Chat was... present.", "You said 'let's gooo' 80 times.",
                 "You raged at a game on camera. Clips are out there.", "You read every chat message in a funny voice."],
    "courier": ["You delivered 30 packages and only threw 2 over the fence.", "You speedran your delivery route.",
                "A dog chased you for three blocks. You delivered anyway.", "You rang the doorbell and ran. Professionally."],
    "hacker": ["You typed really fast in a dark room.", "You said 'I'm in' and you were, in fact, in.",
               "You hacked the mainframe. Nobody knows what that means.", "You wore a hoodie indoors. Very effective."],
}


async def setup(bot):
    await bot.add_cog(Work(bot))
