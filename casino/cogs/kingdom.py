"""👑 The Kingdom: the King (server owner), the Tax Collector, and the Royal Treasury.

- The King hands out jobs with /king assign (Tax Collector, Kidnapper).
- The Tax Collector taxes people (/tax), and once a week everyone (/taxday). They keep a cut, the rest goes to the treasury.
- Bank loans come out of the treasury and repayments go back in. Everyone can look at it with /treasury.
- Only the King can override anything (/king ...). The King is the server owner, plus anyone in KING_IDS in settings.py.

Settings: the TAX_ / TREASURY_ / KING_ lines in settings.py.
"""
import asyncio
import math
import random
import time

import discord
from discord import app_commands
from discord.ext import commands

from .. import config
from ..bank import bank
from ..ui import GOLD, GREEN, RED, coins, oops

S = lambda name, default: getattr(config, name, default)  # noqa: E731
HOUR = 3600


async def is_king(interaction):
    user = interaction.user
    if interaction.guild and user.id == interaction.guild.owner_id:
        return True
    return user.id in S("KING_IDS", []) or await interaction.client.is_owner(user)


# The royal jobs the King can hand out with /king assign. Add a new job here (and its powers in its own cog).
JOBS = {
    "tax": {"title": "Tax Collector", "emoji": "🧾", "setting": "TAX_COLLECTOR_ROLE", "color": 0x1ABC9C,
            "announce": "📜 **By order of the King**, {user} is now the **🧾 Tax Collector**!\n"
                        "-# They can `/tax` people and call `/taxday`. They keep {cut}% of everything. Be afraid."},
    "sheriff": {"title": "Sheriff", "emoji": "👮", "setting": "SHERIFF_ROLE", "color": 0x3498DB,
                "announce": "👮 **By order of the King**, {user} is now the **Sheriff**!\n"
                            "-# They can `/arrest` robbers and kidnappers (see `/wanted`). Crime doesn't pay anymore. 🤠"},
    "spy": {"title": "Spy", "emoji": "🕵️", "setting": "SPY_ROLE", "color": 0x2F3136, "secret": True,
            "announce": "🕵️ {user}, you are now the King's **Spy**. Tell no one. 🤫\n"
                        "-# `/spy @victim` finds out who robbed them · then 📨 tip the Sheriff (you get a cut)"},
    "treasurer": {"title": "Royal Treasurer", "emoji": "💰", "setting": "TREASURER_ROLE", "color": 0xF1C40F,
                  "announce": "💰 **By order of the King**, {user} is now the **Royal Treasurer**!\n"
                              "-# They watch every coin in the treasury (`/treasury details:True`) and can pay grants from it "
                              "(`/treasury pay:`), up to a daily limit. The King sees everything. 👀"},
    "witch": {"title": "Witch", "emoji": "🧙‍♀️", "setting": "WITCH_ROLE", "color": 0x8E44AD,
              "announce": "🧙‍♀️ **By order of the King**, {user} is now the **Witch**!\n"
                          "-# `/curse` people (🐸 frog, 💀 hex, 🧈 butterfingers), `/brew` potions, lift curses for a price. "
                          "Witchcraft is still a crime though... 👮🔥"},
    "kidnapper": {"title": "Kidnapper", "emoji": "🦹", "setting": "KIDNAPPER_ROLE", "color": 0x2C2F33,
                  "announce": "🦹 **By (secret) order of the King**, {user} is now the **Kidnapper**!\n"
                              "-# They can `/kidnap` people for ransom. Lock your doors. 🚐"},
}


# Things the King can switch off with /king toggle (feature -> (label, the commands it blocks))
FEATURES = {
    "tax": ("🧾 Taxes", {"tax", "taxday"}),
    "kidnap": ("🦹 Kidnapping", {"kidnap"}),
    "sheriff": ("👮 Sheriff & jail", {"arrest"}),
    "spy": ("🕵️ Spy", {"spy"}),
    "rob": ("💰 Robbing", {"rob"}),
    "steal": ("🎭 Role stealing", {"steal"}),
    "jailchat": ("💬 Jail & van chat only", set()),
    "work": ("💼 Careers & /work", {"work"}),
    "items": ("🎒 Shop items", {"inventory"}),
    "witch": ("🧙‍♀️ Witch", {"curse", "brew"}),
    "council": ("🏛️ Council votes on new members", set()),
    "inactive": ("🧹 2-week inactivity rule", set()),
    "events": ("🎉 Random events", set()),
    "apply": ("📝 Application gate", set()),
}


def switches(guild_id):
    return bank.data.setdefault("switches", {}).setdefault(str(guild_id), {})


def is_on(guild_id, feature):
    s = switches(guild_id)
    return s.get("all", True) and s.get(feature, True)


def blocked_by(guild_id, command_name):
    """The label of the switched-off feature this command belongs to, or None."""
    for key, (label, cmds) in FEATURES.items():
        if command_name in cmds and not is_on(guild_id, key):
            return label
    return None


# Areas: "/king here area:🛒 Shop" inside a channel = those commands only work there (and Gester posts there)
AREAS = {
    "casino": ("🎰 Casino games", set()),  # (uses the casino channel list, like /casino channel)
    "shop": ("🛒 Shop", {"shop", "inventory"}),
    "badges": ("🏅 Achievements", {"badges"}),
    "work": ("💼 Career center", {"work"}),
    "court": ("👑 Royal court", {"jobs", "treasury"}),
    "jail": ("🔒 Jail chat", {"jail"}),
    "icebreaker": ("⛏️ Icebreakers", {"question"}),
    "council": ("🏛️ Council", set()),
    "hideout": ("🚐 Kidnap hideout", set()),
    "logs": ("🛠️ Bot logs", set()),
    "events": ("🎉 Events", set()),  # (random events are posted here)  # (permission problems and other warnings go here)  # (hostages can only talk here; kidnap news is posted here)  # (new-member votes and the inactivity list are posted here)
}


def areas(guild_id):
    return bank.data.setdefault("areas", {}).setdefault(str(guild_id), {})


def area_channel(guild, area):
    """The channel the King picked for this area (or None)."""
    return guild.get_channel(areas(guild.id).get(area, 0)) if guild else None


async def report(guild, text):
    """Sends a warning to the 🛠️ Bot logs channel. False if there isn't one (then the caller posts it itself)."""
    channel = area_channel(guild, "logs")
    if not channel:
        return False
    try:
        await channel.send(f"🛠️ {text}", allowed_mentions=discord.AllowedMentions.none())
    except discord.HTTPException:
        return False
    return True


def wrong_area(interaction, command_name):
    """'🛒 That's over in #shop' if this command belongs in another channel, else None."""
    if not interaction.guild_id:
        return None
    for key, (label, cmds) in AREAS.items():
        where = areas(interaction.guild_id).get(key)
        if command_name in cmds and where and interaction.channel_id != where and \
                getattr(interaction.channel, "parent_id", None) != where:
            return f"{label.split()[0]} That's over in <#{where}>!"
    return None


def job_role_name(job):
    info = JOBS[job]
    return S(info["setting"], f"{info['emoji']} {info['title']}")


def collector_role(guild):
    return discord.utils.get(guild.roles, name=S("TAX_COLLECTOR_ROLE", "🧾 Tax Collector"))


def is_collector(member):
    return any(r.name == S("TAX_COLLECTOR_ROLE", "🧾 Tax Collector") for r in getattr(member, "roles", []))


def tax_amount(balance, rate):
    return min(S("TAX_MAX", 1000), math.ceil(balance * rate / 100))


def exempt_reason(guild, member):
    """Why this person can't be taxed (None = they can)."""
    k = bank.kingdom()
    if member.bot:
        return "🤖 Bots don't pay taxes."
    if member.id == guild.owner_id or member.id in S("KING_IDS", []):
        return "👑 You can't tax the King. Bow."
    if str(member.id) in k["immune"]:
        return f"🛡️ {member.display_name} has a royal tax exemption."
    if is_collector(member):
        return "🧾 Tax collectors don't tax each other. Professional courtesy."
    if bank.balance(member.id) < S("TAX_MIN_BALANCE", 500):
        return f"🥺 {member.display_name} is too poor to tax. Even you have limits."
    return None


def collect(guild, collector, target_id, amount, kind):
    """Moves a tax: from the target, a cut to the collector, the rest to the treasury. Returns (paid, cut)."""
    paid = min(amount, bank.balance(target_id))
    bank.take(target_id, paid)
    cut = math.floor(paid * S("TAX_CUT", 10) / 100) if collector else 0
    if cut:
        bank.add(collector.id, cut)
    bank.treasury_add(paid - cut)
    k = bank.kingdom()
    k["collected"] += paid
    k["log"].append({"guild": guild.id, "target": target_id, "collector": collector.id if collector else None,
                     "paid": paid, "cut": cut, "time": time.time(), "kind": kind})
    del k["log"][:-200]
    bank.dirty = True
    return paid, cut


class TaxDemand(discord.ui.View):
    def __init__(self, collector, target, amount):
        super().__init__(timeout=30)
        self.collector, self.target, self.amount = collector, target, amount
        self.done = False
        self.message = None

    async def interaction_check(self, interaction):
        if interaction.user.id != self.target.id:
            await oops(interaction, "🍿 This is between them and the taxman. Grab popcorn.")
            return False
        return True

    async def settle(self, choice, interaction=None):
        if self.done:
            return
        self.done = True
        self.stop()
        c, t = self.collector.mention, self.target.mention
        if choice == "pay":
            paid, cut = collect(self.target.guild, self.collector, self.target.id, self.amount, "tax")
            text = f"💰 {t} paid their taxes like a good citizen: **{coins(paid)}**."
            color = GREEN
        elif choice == "froze":
            paid, cut = collect(self.target.guild, self.collector, self.target.id, self.amount, "tax")
            text = f"🧊 {t} froze in fear. {c} took **{coins(paid)}** from their pockets."
            color = GOLD
        elif random.random() < 0.5:
            paid, cut = 0, 0
            text = random.choice([f"🏃💨 {t} jumped out of a window and ESCAPED the taxman! {c} is furious.",
                                  f"🐎 {t} stole a horse and fled the kingdom. No taxes today.",
                                  f"🌫️ {t} vanished in a puff of smoke. {c} taxed the air instead."])
            color = GOLD
        else:
            paid, cut = collect(self.target.guild, self.collector, self.target.id, self.amount * 2, "tax (caught running)")
            text = random.choice([f"🚨 {t} tried to run but tripped over a goose! Pays **double**: **{coins(paid)}**.",
                                  f"⛓️ {c} caught {t} at the city gates. Double tax: **{coins(paid)}**.",
                                  f"🐕 The royal hounds dragged {t} back. That's **{coins(paid)}** now."])
            color = RED
        if paid:
            text += f"\n-# 🏦 {coins(paid - cut)} to the Royal Treasury · 🧾 {coins(cut)} for the collector"
        embed = discord.Embed(title="🧾 Taxes", description=text, color=color)
        if interaction:
            await interaction.response.edit_message(content=None, embed=embed, view=None)
        elif self.message:
            try:
                await self.message.edit(content=None, embed=embed, view=None)
            except discord.HTTPException:
                pass

    @discord.ui.button(label="Pay up", emoji="💰", style=discord.ButtonStyle.green)
    async def pay(self, interaction, button):
        await self.settle("pay", interaction)

    @discord.ui.button(label="RUN!", emoji="🏃", style=discord.ButtonStyle.red)
    async def run(self, interaction, button):
        await self.settle("run", interaction)

    async def on_timeout(self):
        await self.settle("froze")


class Kingdom(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # ---------- everyone ----------
    @app_commands.command(name="treasury", description="🏦 The Royal Treasury (Treasurer: see every coin, pay grants)")
    @app_commands.describe(details="(Treasurer/King) where the money came from and went",
                           pay="(Treasurer/King) pay someone from the treasury", amount="How much to pay",
                           reason="What it's for (shown to everyone)")
    @app_commands.guild_only()
    async def treasury(self, interaction: discord.Interaction, details: bool = False, pay: discord.Member = None,
                       amount: app_commands.Range[int, 1] = None, reason: str = None):
        k, guild, me = bank.kingdom(), interaction.guild, interaction.user
        boss = me.id == guild.owner_id or me.id in S("KING_IDS", []) or \
            any(r.name == job_role_name("treasurer") for r in getattr(me, "roles", []))
        if pay or details:
            if not boss:
                return await oops(interaction, "🙅 Only the 💰 Royal Treasurer (or the King) can do that.")
        if pay:
            if pay.bot or not amount:
                return await oops(interaction, "🤨 Pick a person and an amount.")
            king = me.id == guild.owner_id or me.id in S("KING_IDS", [])
            today = time.strftime("%Y-%m-%d")
            spent = k.setdefault("grants", {})
            used = spent.get(today, 0)
            limit = S("TREASURER_DAILY_LIMIT", 2000)
            if not king and used + amount > limit:
                return await oops(interaction, f"🏦 Daily limit: {coins(limit)}. Already paid today: {coins(used)}. "
                                               "Ask the King for more.")
            if not bank.treasury_take(amount, f"💰 grant to {pay.display_name}" + (f": {reason[:40]}" if reason else "")):
                return await oops(interaction, f"🏦 The treasury only has {coins(k['treasury'])}.")
            if not king:
                spent.clear()
                spent[today] = used + amount
            bank.add(pay.id, amount)
            bank.dirty = True
            text = (f"💰 {me.mention} paid {pay.mention} **{coins(amount)}** from the Royal Treasury"
                    + (f" for *{reason[:100]}*" if reason else "") + f". Treasury left: {coins(k['treasury'])}")
            await interaction.response.send_message(text, allowed_mentions=discord.AllowedMentions(users=[pay]))
            court = area_channel(guild, "court")
            if court and court.id != interaction.channel_id:
                try:
                    await court.send(f"📜 {text}", allowed_mentions=discord.AllowedMentions.none())
                except discord.HTTPException:
                    pass
            return
        role = collector_role(interaction.guild)
        holders = [m.mention for m in role.members] if role else []
        trole = discord.utils.get(guild.roles, name=job_role_name("treasurer"))
        treasurers = [m.mention for m in trole.members] if trole else []
        last = k["taxday"].get(str(interaction.guild_id), 0)
        next_day = last + S("TAXDAY_DAYS", 7) * 86400
        week = [e for e in k.get("ledger", []) if time.time() - e[0] < 7 * 86400]
        came, went = sum(e[1] for e in week if e[1] > 0), -sum(e[1] for e in week if e[1] < 0)
        embed = discord.Embed(title="🏦 The Royal Treasury", color=GOLD, description=f"# {coins(k['treasury'])}")
        embed.add_field(name="💰 Treasurer", value=", ".join(treasurers) or "nobody yet (`/king assign`)")
        embed.add_field(name="🧾 Tax Collector", value=", ".join(holders) or "nobody yet")
        embed.add_field(name="📅 Next Tax Day", value="ready!" if time.time() >= next_day else f"<t:{int(next_day)}:R>")
        embed.add_field(name="📈 This week", value=f"in {coins(came)} · out {coins(went)}", inline=False)
        if details:
            by = {}
            for e in week:
                name = "💰 grants" if e[2].startswith("💰 grant") else e[2].split(":")[0]
                by.setdefault(name, [0, 0])[0 if e[1] > 0 else 1] += abs(e[1])
            embed.add_field(name="🧮 Where it came from / went (7 days)", inline=False, value="\n".join(
                f"{name}: " + (f"+{coins(a)}" if a else "") + (" " if a and b else "") + (f"-{coins(b)}" if b else "")
                for name, (a, b) in sorted(by.items(), key=lambda x: -(x[1][0] + x[1][1]))) or "nothing yet")
            embed.add_field(name="🧾 Last moves", inline=False, value="\n".join(
                f"<t:{e[0]}:R> {'➕' if e[1] > 0 else '➖'} {coins(abs(e[1]))} · {e[2]}"
                for e in reversed(k.get("ledger", [])[-10:])) or "nothing yet")
        embed.set_footer(text="Taxes, fines and fees flow in · loans, payday and grants flow out · long live the King 👑")
        await interaction.response.send_message(embed=embed, ephemeral=details,
                                                allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="jobs", description="👑 The royal jobs and who has them")
    @app_commands.guild_only()
    async def jobs(self, interaction: discord.Interaction):
        guild = interaction.guild
        king = guild.owner
        embed = discord.Embed(title="👑 The Royal Court", color=GOLD,
                              description=f"👑 **King:** {king.mention if king else 'the server owner'}")
        powers = {"tax": "`/tax` · `/taxday`", "sheriff": "`/arrest` · `/wanted`", "kidnapper": "`/kidnap`",
                  "spy": "`/spy`", "witch": "`/curse` · `/brew`", "treasurer": "`/treasury`"}
        for key, info in JOBS.items():
            role = discord.utils.get(guild.roles, name=job_role_name(key))
            holders = [m.mention for m in role.members] if role else []
            if info.get("secret"):
                holders = ["❓ *(top secret)*"] if holders else []
            embed.add_field(name=f"{info['emoji']} {info['title']}", inline=False,
                            value=(", ".join(holders) or "*vacant*") + (f"\n-# {powers[key]}" if key in powers else ""))
        embed.set_footer(text="Hire: /king assign <job> @person · Fire: /king fire")
        await interaction.response.send_message(embed=embed, allowed_mentions=discord.AllowedMentions.none())

    # ---------- the tax collector ----------
    @app_commands.command(name="tax", description="🧾 (Tax Collector) Demand taxes from someone")
    @app_commands.guild_only()
    async def tax(self, interaction: discord.Interaction, victim: discord.Member):
        me = interaction.user
        if not is_collector(me) and not await is_king(interaction):
            return await oops(interaction, "🙅 Only the 🧾 Tax Collector can do that. Want the job? Suck up to the King (`/king assign`).")
        if victim.id == me.id:
            return await oops(interaction, "🤨 Taxing yourself? Bold. No.")
        why = exempt_reason(interaction.guild, victim)
        if why:
            return await oops(interaction, why)
        k, now = bank.kingdom(), time.time()
        wait = int(k["collector_used"].get(str(me.id), 0) + S("TAX_COOLDOWN_MINUTES", 10) * 60 - now)
        if wait > 0:
            return await oops(interaction, f"⏳ Catch your breath, taxman. Next /tax in {wait // 60 + 1} min.")
        again = int(k["taxed"].get(str(victim.id), 0) + S("TAX_TARGET_COOLDOWN_HOURS", 24) * HOUR - now)
        if again > 0:
            return await oops(interaction, f"📜 {victim.display_name} already paid recently. Try again in {again // HOUR + 1}h.")
        amount = tax_amount(bank.balance(victim.id), S("TAX_RATE", 5))
        k["collector_used"][str(me.id)] = now
        k["taxed"][str(victim.id)] = now
        bank.dirty = True
        view = TaxDemand(me, victim, amount)
        embed = discord.Embed(title="🧾 THE TAXMAN COMETH", color=RED,
                              description=f"{me.mention} knocks on {victim.mention}'s door.\n"
                                          f"**\"You owe the crown {coins(amount)}.\"**\n\n"
                                          f"💰 **Pay up**, or 🏃 **RUN** (50% escape, or pay **double**)\n"
                                          f"-# 30 seconds to decide. Do nothing and the taxman takes it anyway.")
        await interaction.response.send_message(content=victim.mention, embed=embed, view=view)
        view.message = await interaction.original_response()

    @app_commands.command(name="taxday", description="🧾 (Tax Collector) Tax the whole kingdom at once (once a week)")
    @app_commands.guild_only()
    async def taxday(self, interaction: discord.Interaction):
        king = await is_king(interaction)
        if not is_collector(interaction.user) and not king:
            return await oops(interaction, "🙅 Only the 🧾 Tax Collector can call Tax Day.")
        k, gid, now = bank.kingdom(), str(interaction.guild_id), time.time()
        ready = k["taxday"].get(gid, 0) + S("TAXDAY_DAYS", 7) * 86400
        if now < ready and not king:
            return await oops(interaction, f"📅 Tax Day isn't ready yet. Next one <t:{int(ready)}:R>.")
        members = [m for m in interaction.guild.members if not m.bot]
        if not members:  # (no member list: use everyone who has played)
            members = [m for m in (interaction.guild.get_member(int(u)) for u in bank.data["users"]) if m]
        k["taxday"][gid] = now
        await interaction.response.send_message("📯 *The royal trumpets sound...* 🎺 **IT IS TAX DAY.**")
        await asyncio.sleep(2)
        taxed, total, cut_total = [], 0, 0
        collector = interaction.user if is_collector(interaction.user) else None
        for m in members:
            if m.id == interaction.user.id or exempt_reason(interaction.guild, m):
                continue
            paid, cut = collect(interaction.guild, collector, m.id, tax_amount(bank.balance(m.id), S("TAXDAY_RATE", 2)), "tax day")
            if paid:
                taxed.append((paid, m))
                total += paid
                cut_total += cut
        if not taxed:
            return await interaction.edit_original_response(content="📯 Tax Day... but everyone's broke or exempt. 🦗")
        taxed.sort(key=lambda x: x[0], reverse=True)
        top = "\n".join(f"{['🥇', '🥈', '🥉'][i]} {m.mention}: {coins(p)}" for i, (p, m) in enumerate(taxed[:3]))
        embed = discord.Embed(title="📯 TAX DAY", color=GOLD,
                              description=f"**{len(taxed)}** citizens paid **{coins(total)}** to the crown.\n\n"
                                          f"**Biggest payers:**\n{top}\n\n"
                                          f"🏦 Treasury: {coins(bank.treasury())}"
                                          + (f" · 🧾 {interaction.user.mention} keeps {coins(cut_total)}" if cut_total else ""))
        embed.set_footer(text="Thank you for your service to the kingdom 👑")
        await interaction.edit_original_response(content=None, embed=embed, allowed_mentions=discord.AllowedMentions.none())

    # ---------- the King ----------
    king = app_commands.Group(name="king", description="👑 The King's powers (server owner only)",
                              default_permissions=discord.Permissions(administrator=True), guild_only=True)

    async def interaction_check(self, interaction):
        if interaction.command and interaction.command.parent and interaction.command.parent.name == "king":
            if not await is_king(interaction):
                await oops(interaction, "👑 Only the King can do that. You are but a peasant.")
                return False
        return True

    @king.command(name="assign", description="Give someone a royal job (Tax Collector, Kidnapper...)")
    @app_commands.describe(job="Which job", user="Who gets it (the old one loses it)")
    @app_commands.choices(job=[app_commands.Choice(name=f"{v['emoji']} {v['title']}", value=k) for k, v in JOBS.items()])
    async def assign(self, interaction: discord.Interaction, job: app_commands.Choice[str], user: discord.Member):
        info = JOBS[job.value]
        guild = interaction.guild
        name = job_role_name(job.value)
        role = discord.utils.get(guild.roles, name=name)
        try:
            if role is None:
                role = await guild.create_role(name=name, colour=discord.Colour(info["color"]), hoist=not info.get("secret"),
                                               reason=f"The King appointed a {info['title']}")
            for old in list(role.members):
                if old.id != user.id:
                    await old.remove_roles(role, reason=f"Replaced as {info['title']}")
            await user.add_roles(role, reason=f"{info['title']}, by order of the King")
        except discord.HTTPException:
            return await oops(interaction, "⚠️ I can't hand out that role. Give me **Manage Roles** and put my role above it.")
        if info.get("secret"):  # (only the King sees it; the spy gets a DM)
            await interaction.response.send_message(f"🤫 {user.mention} is your secret {info['emoji']} {info['title']}.",
                                                    ephemeral=True)
            try:
                await user.send(info["announce"].format(user=user.display_name, cut=0))
            except discord.HTTPException:
                pass
            return
        await interaction.response.send_message(info["announce"].format(user=user.mention, cut=S("TAX_CUT", 10)))

    @king.command(name="fire", description="Take a royal job away")
    @app_commands.describe(job="Which job (empty = all jobs)", user="Who (empty = whoever has it)")
    @app_commands.choices(job=[app_commands.Choice(name=f"{v['emoji']} {v['title']}", value=k) for k, v in JOBS.items()])
    async def fire(self, interaction: discord.Interaction, job: app_commands.Choice[str] = None,
                   user: discord.Member = None):
        wanted = [job_role_name(job.value)] if job else [job_role_name(k) for k in JOBS]
        roles = [r for r in (discord.utils.get(interaction.guild.roles, name=n) for n in wanted) if r]
        fired = []
        for role in roles:
            for m in ([user] if user else list(role.members)):
                if role in m.roles:
                    await m.remove_roles(role, reason="Fired by the King")
                    fired.append(f"{m.mention} ({role.name})")
        if not fired:
            return await oops(interaction, "🤷 Nobody to fire.")
        await interaction.response.send_message(f"🪓 **Fired:** {', '.join(fired)}. The people rejoice! 🎉")

    @king.command(name="free", description="Let someone out of jail or the kidnapper's van (same as /release)")
    async def free(self, interaction: discord.Interaction, user: discord.Member):
        from .release import free
        await free(self.bot, interaction, user)

    @king.command(name="here", description="Use INSIDE a channel: make it the shop / career center / court / jail...")
    @app_commands.describe(area="What this channel is for (empty = see all)", remove="Undo: that area works anywhere again")
    @app_commands.choices(area=[app_commands.Choice(name=label, value=key) for key, (label, _) in AREAS.items()])
    async def here(self, interaction: discord.Interaction, area: app_commands.Choice[str] = None, remove: bool = False):
        gid, ch = interaction.guild_id, interaction.channel
        a = areas(gid)
        if area is None:
            lines = [f"{label}: " + (f"<#{a[key]}>" if a.get(key) else "*anywhere*") for key, (label, _) in AREAS.items()]
            return await interaction.response.send_message(
                "**📍 Where things go**\n" + "\n".join(lines) + "\n-# Go to a channel and type `/king here area:...`",
                ephemeral=True)
        key, label = area.value, area.name
        if remove:
            a.pop(key, None)
            if key == "casino":
                bank.data["channels"][str(gid)] = []
            if key == "jail":
                from .sheriff import data as sheriff_data
                sheriff_data()["jailchat"].pop(str(gid), None)
            bank.dirty = True
            return await interaction.response.send_message(f"✅ **{label}** works anywhere again.", ephemeral=True)
        a[key] = ch.id
        if key == "casino":
            bank.data["channels"][str(gid)] = [ch.id]  # (games only here)
        if key == "jail":
            from .sheriff import data as sheriff_data
            sheriff_data()["jailchat"][str(gid)] = ch.id  # (prisoners talk here)
        bank.dirty = True
        cmds = AREAS[key][1]
        await interaction.response.send_message(
            f"📍 This is now the **{label}**!" + (f"\n-# {' · '.join('/' + c for c in sorted(cmds))} only work here now."
                                                  if cmds else "\n-# Casino games only work here now."), ephemeral=True)

    @king.command(name="reset", description="Reset cooldowns (one kind or everything, one person or everyone)")
    @app_commands.describe(what="Which cooldown", user="Only this person (empty = everyone)")
    @app_commands.choices(what=[app_commands.Choice(name=n, value=v) for n, v in [
        ("⚡ Everything (not daily)", "all"), ("💼 /work", "work"), ("💰 /rob", "rob"), ("🎭 /steal", "steal"),
        ("🦹 /kidnap", "kidnap"), ("🦸 rescue", "rescue"), ("🧙‍♀️ /curse", "curse"), ("🫕 /brew", "brew"),
        ("🕵️ /spy", "investigate"), ("👮 /arrest", "arrest"), ("🎲 /reroll", "reroll"),
        ("🎁 /daily (+ weekly)", "daily")]])
    async def reset(self, interaction: discord.Interaction, what: app_commands.Choice[str], user: discord.Member = None):
        from . import kidnap, sheriff, steal, witch, work
        kinds = ["work", "rob", "steal", "kidnap", "rescue", "curse", "brew", "investigate", "arrest", "reroll"] \
            if what.value == "all" else [what.value]
        uid = str(user.id) if user else None

        def clear(d):  # {user id: time} -> forget one person, or everyone
            if uid:
                d.pop(uid, None)
            else:
                d.clear()

        for k in kinds:
            if k == "work":
                for key, p in work.data()["people"].items():
                    if not uid or key == uid:
                        p["last"] = 0
            elif k in ("rob", "daily"):
                fields = ["last_rob"] if k == "rob" else ["last_daily", "last_weekly"]
                for key, u in bank.data["users"].items():
                    if not uid or key == uid:
                        for f in fields:
                            u[f] = 0
            elif k == "steal":
                clear(steal.steal_data()["last"])
                clear(steal.steal_data()["robbed"])  # (and the "just got robbed" protection)
            elif k == "kidnap":
                clear(kidnap.data()["cooldown"])
                clear(kidnap.data()["protected"])  # (and the "just released, leave them alone" protection)
            elif k == "rescue":
                clear(kidnap.data()["rescue_last"])
            elif k == "curse":
                clear(witch.data()["last_curse"])
            elif k == "brew":
                clear(witch.data()["last_brew"])
            elif k == "investigate":
                clear(sheriff.data()["last_spy"])
            elif k == "arrest":
                clear(sheriff.data()["last_arrest"])
            elif k == "reroll":
                from .reroll import data as reroll_data, save as reroll_save
                for key, entry in reroll_data().get(str(interaction.guild_id), {}).items():
                    if isinstance(entry, dict) and (not uid or key == uid):
                        entry.pop("last", None)
                reroll_save()
        bank.dirty = True
        await interaction.response.send_message(
            f"⏱️ **{what.name}** cooldown reset for {user.mention if user else '**everyone**'}. Go wild. 👑",
            allowed_mentions=discord.AllowedMentions.none())

    @king.command(name="council", description="Add or remove someone from the 🏛️ Royal Council (or see who's on it)")
    @app_commands.choices(action=[app_commands.Choice(name=n, value=n) for n in ("add", "remove", "list")])
    async def council(self, interaction: discord.Interaction, action: app_commands.Choice[str], user: discord.Member = None):
        from .council import council_members, council_role
        guild = interaction.guild
        name = S("COUNCIL_ROLE", "🏛️ Royal Council")
        if action.value == "list" or not user:
            people = council_members(guild)
            return await interaction.response.send_message(
                f"🏛️ **{name}:** " + (", ".join(m.mention for m in people) or "just you") +
                "\n-# The King and admins always count as council.", ephemeral=True,
                allowed_mentions=discord.AllowedMentions.none())
        role = council_role(guild)
        try:
            if role is None:
                role = await guild.create_role(name=name, colour=discord.Colour(0xF1C40F), hoist=True,
                                               reason="The King made a council")
            if not role.hoist:  # (show the council as its own group in the member list)
                await role.edit(hoist=True, reason="Council shows separately")
            if action.value == "add":
                await user.add_roles(role, reason="Appointed to the council")
            else:
                await user.remove_roles(role, reason="Removed from the council")
        except discord.HTTPException:
            return await oops(interaction, "⚠️ I can't hand out that role. Give me **Manage Roles** and put my role above it.")
        await interaction.response.send_message(
            f"🏛️ {user.mention} {'joins' if action.value == 'add' else 'leaves'} the **{name}**.",
            allowed_mentions=discord.AllowedMentions.none())

    @king.command(name="safe", description="Protect someone from the 2-week inactivity rule (or undo it)")
    async def safe(self, interaction: discord.Interaction, user: discord.Member):
        from .council import data as council_data
        safe = council_data()["safe"].setdefault(str(interaction.guild_id), [])
        if str(user.id) in safe:
            safe.remove(str(user.id))
            text = f"🧹 {user.display_name} follows the 2-week rule again."
        else:
            safe.append(str(user.id))
            text = f"🛡️ {user.display_name} is safe from the inactivity rule."
        bank.dirty = True
        await interaction.response.send_message(text, ephemeral=True)

    @king.command(name="inactive", description="Who's been quiet the longest (and when they'll be removed)")
    @app_commands.describe(rescan="Read the last 2 weeks of chat again (after giving me access to more channels)")
    async def inactive(self, interaction: discord.Interaction, rescan: bool = False):
        from .council import data as council_data, days_quiet, exempt
        if rescan:
            council_data()["scanned"].pop(str(interaction.guild_id), None)
            council_data()["sweeps"].clear()
            bank.dirty = True
            await interaction.response.send_message("🔎 Reading the last 2 weeks of chat again... the new list will "
                                                    "show up in the council channel in a minute.", ephemeral=True)
            cog = self.bot.get_cog("Council")
            if cog:
                await cog.first_scan(interaction.guild)
            return
        rows = sorted(((days_quiet(m), m) for m in interaction.guild.members if not exempt(m)), key=lambda x: -x[0])
        warn, days = S("INACTIVE_WARN_DAYS", 10), S("INACTIVE_DAYS", 14)
        lines = [f"{'🔴' if q >= days else '🟠' if q >= warn else '🟢'} {m.display_name}: {int(q)}d quiet"
                 for q, m in rows[:25]]
        await interaction.response.send_message(
            f"🧹 **Quietest people** (warned at {warn}d, removed at {days}d)\n" + ("\n".join(lines) or "everyone's active 🎉"),
            ephemeral=True)

    @king.command(name="apply", description="📝 The application gate: set it up, see it, or undo it")
    @app_commands.choices(action=[app_commands.Choice(name="🛠️ setup (does everything)", value="setup"),
                                  app_commands.Choice(name="📊 status", value="status"),
                                  app_commands.Choice(name="↩️ undo (back to normal)", value="undo")])
    async def apply_cmd(self, interaction: discord.Interaction, action: app_commands.Choice[str]):
        from . import apply
        guild = interaction.guild
        if action.value == "setup":
            await interaction.response.send_message("🛠️ Setting up the gate... (giving everyone the role can take a minute)",
                                                    ephemeral=True)
            report = await apply.setup_gate(guild, interaction.user.display_name)
            return await interaction.followup.send(f"📝 **Application gate**\n{report}", ephemeral=True)
        if action.value == "undo":
            return await interaction.response.send_message(await apply.undo_gate(guild), ephemeral=True)
        from .council import data as council_data
        waiting = [v for v in council_data()["votes"].values()
                   if v.get("answers") and v["guild"] == guild.id and not v.get("closed")]
        role = apply.citizen_role(guild)
        ch = guild.get_channel(apply.gconf(guild.id).get("channel", 0))
        unapproved = [m for m in guild.members if not apply.approved(m)]
        await interaction.response.send_message(
            f"📝 **Application gate: {'ON ✅' if apply.gate_on(guild) else 'OFF ⛔'}**\n"
            f"Role: {role.mention if role else '*not made yet*'} · channel: {ch.mention if ch else '*not made yet*'}\n"
            f"⏳ Applications being voted on: **{len(waiting)}**\n"
            f"🚪 Waiting in #apply (not let in yet): **{len(unapproved)}**", ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none())

    @king.command(name="event", description="Start a random event now (or see them all)")
    @app_commands.describe(which="Which event (empty = see the list)")
    @app_commands.choices(which=[app_commands.Choice(name="🎲 Surprise me", value="random")] +
                          [app_commands.Choice(name=label, value=key)
                           for key, (label, _) in __import__("casino.cogs.events", fromlist=["EVENTS"]).EVENTS.items()])
    async def event(self, interaction: discord.Interaction, which: app_commands.Choice[str] = None):
        from . import events
        cog = self.bot.get_cog("Events")
        if which is None or not cog:
            w = events.weights()
            nxt = events.state().get("next", 0)
            lines = [f"{label} · {'off' if not w.get(k) else f'weight {w[k]}'}" for k, (label, _) in events.EVENTS.items()]
            return await interaction.response.send_message(
                "**🎉 Events**\n" + "\n".join(lines) + f"\n\n⏰ next random one: <t:{int(nxt)}:R> (if people are around)"
                "\n-# `/king event which:` starts one now · switch them all off: `/king toggle` · weights: EVENT_WEIGHTS",
                ephemeral=True)
        text = await cog.start(interaction.guild, None if which.value == "random" else which.value)
        await interaction.response.send_message(text, ephemeral=True)

    @king.command(name="toggle", description="Switch role powers on/off (taxes, kidnapping, sheriff, spy, robbing...)")
    @app_commands.describe(feature="Which one (or everything)", state="On or off (empty = show what's on)")
    @app_commands.choices(feature=[app_commands.Choice(name="⚡ Everything", value="all")] +
                          [app_commands.Choice(name=label, value=key) for key, (label, _) in FEATURES.items()],
                          state=[app_commands.Choice(name="✅ On", value="on"), app_commands.Choice(name="⛔ Off", value="off")])
    async def toggle(self, interaction: discord.Interaction, feature: app_commands.Choice[str] = None,
                     state: app_commands.Choice[str] = None):
        gid = interaction.guild_id
        if feature and state:
            on = state.value == "on"
            switches(gid)[feature.value] = on
            if feature.value == "all" and on:
                switches(gid).clear()  # ("everything on" = really everything)
            bank.dirty = True
            freed = []
            if not on and feature.value in ("all", "kidnap"):
                from .kidnap import data as kidnap_data
                cog = self.bot.get_cog("Kidnap")
                for vid, rec in list(kidnap_data()["held"].items()):
                    if rec["guild"] == gid and cog:
                        await cog.release(interaction.guild, vid, f"🕊️ The King banned kidnapping. "
                                                                  f"**{rec.get('name', 'The hostage')}** is free!")
                        freed.append(rec.get("name", "a hostage"))
            if not on and feature.value in ("all", "sheriff"):
                from .sheriff import data as sheriff_data
                cog = self.bot.get_cog("Sheriff")
                for uid, j in list(sheriff_data()["jail"].items()):
                    if j["guild"] == gid and cog:
                        await cog.release(gid, uid, None)
                        freed.append(j.get("name", "a prisoner"))
            label = "Everything" if feature.value == "all" else FEATURES[feature.value][0]
            text = (f"✅ **{label}** is back on." if on else f"⛔ **{label}** is switched off by royal decree.")
            if freed:
                text += f"\n🕊️ Freed: {', '.join(freed)}"
            return await interaction.response.send_message(text)
        everything = switches(gid).get("all", True)
        lines = [f"{'✅' if everything and switches(gid).get(k, True) else '⛔'} {label}" for k, (label, _) in FEATURES.items()]
        await interaction.response.send_message(
            ("" if everything else "⛔ **Everything is switched off.**\n") + "\n".join(lines)
            + "\n-# `/king toggle feature: state:` to change", ephemeral=True)

    @king.command(name="jail", description="Pick the jail voice channel and/or the jail text chat")
    @app_commands.describe(voice="Voice channel prisoners get dragged into (empty = 🔒 County Jail, made automatically)",
                           chat="Text channel prisoners have to talk in while they're inside")
    async def jail_channel(self, interaction: discord.Interaction, voice: discord.VoiceChannel = None,
                           chat: discord.TextChannel = None):
        from .sheriff import data as sheriff_data
        d, gid = sheriff_data(), str(interaction.guild_id)
        if not voice and not chat:
            d["county"].pop(gid, None)
            d["jailchat"].pop(gid, None)
            bank.dirty = True
            return await interaction.response.send_message(
                "🔒 Reset: prisoners go to **🔒 County Jail** in voice, and can talk anywhere.", ephemeral=True)
        if voice:
            d["county"][gid] = voice.id
        if chat:
            d["jailchat"][gid] = chat.id
        bank.dirty = True
        await interaction.response.send_message(
            "🔒 Done!" + (f"\n🔊 Prisoners in voice get dragged into **{voice.name}**." if voice else "")
            + (f"\n💬 Prisoners can only talk in {chat.mention} (I delete their messages anywhere else). "
               "Give me **Manage Messages** for that." if chat else ""), ephemeral=True)

    @king.command(name="hideout", description="Pick the voice channel hostages get dragged into (empty = 🚐 The Van)")
    async def hideout(self, interaction: discord.Interaction, channel: discord.VoiceChannel = None):
        from .kidnap import data as kidnap_data
        hideouts = kidnap_data()["hideout"]
        if channel:
            hideouts[str(interaction.guild_id)] = channel.id
        else:
            hideouts.pop(str(interaction.guild_id), None)
        bank.dirty = True
        await interaction.response.send_message(
            f"🏚️ Hostages will be dragged into **{channel.name}**." if channel else
            "🚐 Hostages will be thrown into **🚐 The Van** (made automatically).", ephemeral=True)

    @king.command(name="treasury", description="Add, take or set the coins in the Royal Treasury")
    @app_commands.choices(action=[app_commands.Choice(name=n, value=n) for n in ("add", "take", "set")])
    async def treasury_cmd(self, interaction: discord.Interaction, action: app_commands.Choice[str],
                           amount: app_commands.Range[int, 0]):
        k = bank.kingdom()
        before = k["treasury"]
        if action.value == "add":
            k["treasury"] += amount
        elif action.value == "take":
            k["treasury"] = max(0, k["treasury"] - amount)
        else:
            k["treasury"] = amount
        if k["treasury"] != before:
            bank.ledger(k["treasury"] - before, "👑 the King")
        bank.dirty = True
        await interaction.response.send_message(f"🏦 Treasury is now **{coins(k['treasury'])}**.", ephemeral=True)

    @king.command(name="refund", description="Give someone back their last tax")
    async def refund(self, interaction: discord.Interaction, user: discord.Member):
        k = bank.kingdom()
        entry = next((e for e in reversed(k["log"]) if e["target"] == user.id and e["guild"] == interaction.guild_id
                      and not e.get("refunded")), None)
        if not entry:
            return await oops(interaction, f"🤷 {user.display_name} hasn't been taxed.")
        entry["refunded"] = True
        bank.add(user.id, entry["paid"])
        back = min(k["treasury"], entry["paid"] - entry["cut"])
        k["treasury"] -= back
        bank.ledger(-back, "🧾 tax refund")
        if entry["cut"] and entry["collector"]:
            bank.take(entry["collector"], min(entry["cut"], bank.balance(entry["collector"])))
        bank.dirty = True
        await interaction.response.send_message(
            f"👑 The King has shown mercy. {user.mention} gets their **{coins(entry['paid'])}** back."
            + (f" <@{entry['collector']}> returns their cut. 😤" if entry["cut"] and entry["collector"] else ""))

    @king.command(name="immune", description="Make someone tax-free (run again to remove it)")
    async def immune(self, interaction: discord.Interaction, user: discord.Member):
        k = bank.kingdom()
        if str(user.id) in k["immune"]:
            k["immune"].pop(str(user.id))
            text = f"📜 {user.mention} lost their tax exemption. Welcome back to the system. 🧾"
        else:
            k["immune"][str(user.id)] = time.time()
            text = f"🛡️ By royal decree, {user.mention} is **tax-free**. Must be nice."
        bank.dirty = True
        await interaction.response.send_message(text)


async def setup(bot):
    await bot.add_cog(Kingdom(bot))
