"""👮 The Sheriff: the King hires one (/king assign → Sheriff). The kidnapper's and the robbers' worst nightmare.

- Every crime gets written down for a while: a successful /rob, /steal, /kidnap or a collected ransom.
- /wanted     everyone with a crime on their record right now
- /arrest     (Sheriff) jail someone who did a crime: they can't play, rob, steal, kidnap or claim dailies
              for JAIL_MINUTES, and pay a fine (the Sheriff gets a cut, the rest goes to the treasury).
              Arresting the kidnapper frees their hostage, for free. Arresting an innocent person costs the
              Sheriff a FALSE_ARREST_PAY apology to them. 🤦
- /bail       pay your way out of jail early (to the treasury)
- /jail       who's locked up
- The Sheriff's /rescue works much better (SHERIFF_RESCUE_CHANCE).

Settings: the SHERIFF_ / JAIL_ / ARREST_ / CRIME_ lines in settings.py.
"""
import random
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .. import config
from ..bank import bank
from ..ui import GOLD, RED, coins, oops

S = lambda name, default: getattr(config, name, default)  # noqa: E731
CRIME_NAMES = {"rob": "🦹 robbery", "steal": "🎭 role theft", "kidnap": "🚐 kidnapping", "ransom": "💰 collecting a ransom"}


def data():
    d = bank.data.setdefault("sheriff", {})
    for key in ("jail", "crimes", "last_arrest"):
        d.setdefault(key, {})
    return d


def save():
    bank.dirty = True


def sheriff_role_name():
    return S("SHERIFF_ROLE", "👮 Sheriff")


def jail_role_name():
    return S("JAIL_ROLE", "🔒 In Jail")


def is_sheriff(member):
    return any(r.name == sheriff_role_name() for r in getattr(member, "roles", []))


# ---------- used by the other cogs ----------
def log_crime(uid, what):
    """Call this when someone commits a crime (rob, steal, kidnap, ransom)."""
    now = time.time()
    keep = S("CRIME_MEMORY_HOURS", 24) * 3600
    crimes = [c for c in data()["crimes"].get(str(uid), []) if now - c[0] < keep]
    crimes.append([now, what])
    data()["crimes"][str(uid)] = crimes[-10:]
    save()


def record(uid):
    now = time.time()
    keep = S("CRIME_MEMORY_HOURS", 24) * 3600
    return [c for c in data()["crimes"].get(str(uid), []) if now - c[0] < keep]


def jailed(uid):
    j = data()["jail"].get(str(uid))
    return j if j and j["until"] > time.time() else None


def jail_message(uid):
    j = jailed(uid)
    if not j:
        return None
    left = int(j["until"] - time.time()) // 60 + 1
    return random.choice([f"🔒 You're in jail for **{left} more min**. No gambling behind bars. (`/bail` to get out)",
                          f"👮 Nice try. You're locked up for **{left} min**. Eat your prison soup. (`/bail`)",
                          f"🧱 The walls are thick and the Wi-Fi is worse. **{left} min** left. (`/bail`)"])


class Sheriff(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.ticker.start()

    async def cog_unload(self):
        self.ticker.cancel()

    async def member(self, guild, uid):
        m = guild.get_member(int(uid))
        if m:
            return m
        try:
            return await guild.fetch_member(int(uid))
        except discord.HTTPException:
            return None

    async def set_jail_role(self, guild, member, on):
        name = jail_role_name()
        role = discord.utils.get(guild.roles, name=name)
        try:
            if on:
                if role is None:
                    role = await guild.create_role(name=name, colour=discord.Colour(0x7F8C8D), reason="Jail")
                await member.add_roles(role, reason="Arrested")
            elif role and role in member.roles:
                await member.remove_roles(role, reason="Out of jail")
        except discord.HTTPException:
            pass  # (no Manage Roles: jail still works, just without the role)

    async def release(self, guild_id, uid, text):
        j = data()["jail"].pop(str(uid), None)
        save()
        guild = self.bot.get_guild(guild_id)
        if not guild:
            return
        member = await self.member(guild, uid)
        if member:
            await self.set_jail_role(guild, member, False)
        channel = guild.get_channel((j or {}).get("channel") or 0)
        if channel and text:
            try:
                await channel.send(text, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                pass

    @tasks.loop(minutes=1)
    async def ticker(self):
        now = time.time()
        for uid, j in list(data()["jail"].items()):
            if j["until"] <= now:
                await self.release(j["guild"], uid, f"🔓 **{j['name']}** served their time and walks out of jail. "
                                                    "Behave this time. 👀")

    @ticker.before_loop
    async def before(self):
        await self.bot.wait_until_ready()

    @app_commands.command(name="arrest", description="👮 (Sheriff) Throw a criminal in jail")
    @app_commands.guild_only()
    async def arrest(self, interaction: discord.Interaction, suspect: discord.Member):
        cop, guild, now = interaction.user, interaction.guild, time.time()
        if not is_sheriff(cop):
            return await oops(interaction, "🙅 Only the 👮 Sheriff can arrest people. The King hands out the badge with `/king assign`.")
        if suspect.bot or suspect.id == cop.id:
            return await oops(interaction, "🤨 Pick a real suspect.")
        if suspect.id == guild.owner_id or suspect.id in S("KING_IDS", []):
            return await oops(interaction, "👑 You can't arrest the King. The King IS the law.")
        if jailed(suspect.id):
            return await oops(interaction, f"🔒 {suspect.display_name} is already in jail.")
        wait = int(data()["last_arrest"].get(str(cop.id), 0) + S("ARREST_COOLDOWN_MINUTES", 10) * 60 - now)
        if wait > 0:
            return await oops(interaction, f"📝 Still doing paperwork from the last arrest. {wait // 60 + 1} min.")
        data()["last_arrest"][str(cop.id)] = now
        crimes = record(suspect.id)

        if not crimes:  # innocent!
            sorry = min(S("FALSE_ARREST_PAY", 200), bank.balance(cop.id))
            bank.take(cop.id, sorry)
            bank.add(suspect.id, sorry)
            save()
            return await interaction.response.send_message(random.choice([
                f"🤦 {cop.mention} slapped the cuffs on {suspect.mention}... who did **nothing wrong**. "
                f"The Sheriff pays **{coins(sorry)}** in apology money.",
                f"🚨 FALSE ARREST! {suspect.mention} was just minding their business. "
                f"{cop.mention} pays them **{coins(sorry)}** and a sincere 'my bad'.",
            ]), allowed_mentions=discord.AllowedMentions(users=[suspect]))

        fine = min(S("JAIL_FINE_MAX", 1000), bank.balance(suspect.id) * S("JAIL_FINE_PCT", 10) // 100)
        bank.take(suspect.id, fine)
        cut = fine * S("SHERIFF_CUT", 25) // 100
        bank.add(cop.id, cut)
        bank.treasury_add(fine - cut)
        minutes = S("JAIL_MINUTES", 30)
        data()["jail"][str(suspect.id)] = {"until": now + minutes * 60, "guild": guild.id, "name": suspect.display_name,
                                           "channel": interaction.channel_id, "bail": max(S("BAIL_MIN", 200), fine * 2)}
        data()["crimes"].pop(str(suspect.id), None)  # (their record is paid for)
        save()
        await self.set_jail_role(guild, suspect, True)
        charges = ", ".join(sorted({CRIME_NAMES.get(c[1], c[1]) for c in crimes}))
        embed = discord.Embed(title="🚨 ARRESTED!", color=RED,
                              description=f"👮 {cop.mention} cuffs {suspect.mention}!\n\n"
                                          f"**Charges:** {charges}\n**Sentence:** {minutes} minutes in jail 🔒\n"
                                          f"**Fine:** {coins(fine)} (👮 {coins(cut)} to the Sheriff · 🏦 the rest to the treasury)\n"
                                          f"-# No gambling, robbing, stealing or kidnapping behind bars. `/bail` costs "
                                          f"{coins(data()['jail'][str(suspect.id)]['bail'])}.")
        await interaction.response.send_message(content=suspect.mention, embed=embed)

        # arresting the kidnapper frees their hostage
        from . import kidnap
        for vid, rec in list(kidnap.data()["held"].items()):
            if rec["kidnapper"] == suspect.id:
                cog = self.bot.get_cog("Kidnap")
                if cog:
                    await cog.release(guild, vid, f"🕊️ **{rec.get('name', 'The hostage')} is FREE!** The Sheriff busted "
                                                  f"the kidnapper. No ransom needed. 👮")

    @app_commands.command(name="bail", description="🔓 Pay your bail and get out of jail early")
    @app_commands.guild_only()
    async def bail(self, interaction: discord.Interaction, prisoner: discord.Member = None):
        prisoner = prisoner or interaction.user
        j = jailed(prisoner.id)
        if not j:
            return await oops(interaction, f"😇 {prisoner.display_name} isn't in jail.")
        if not bank.take(interaction.user.id, j["bail"]):
            return await oops(interaction, f"💸 Bail is {coins(j['bail'])}. You have {coins(bank.balance(interaction.user.id))}.")
        bank.treasury_add(j["bail"])
        who = "themselves" if prisoner.id == interaction.user.id else prisoner.display_name
        await interaction.response.send_message(f"🔓 {interaction.user.mention} paid **{coins(j['bail'])}** bail for {who}.",
                                                allowed_mentions=discord.AllowedMentions.none())
        await self.release(interaction.guild_id, prisoner.id, None)

    @app_commands.command(name="wanted", description="📜 Everyone with a crime on their record")
    @app_commands.guild_only()
    async def wanted(self, interaction: discord.Interaction):
        lines = []
        for uid in list(data()["crimes"]):
            crimes = record(uid)
            if not crimes or jailed(uid):
                continue
            member = interaction.guild.get_member(int(uid))
            if member:
                what = ", ".join(sorted({CRIME_NAMES.get(c[1], c[1]) for c in crimes}))
                lines.append(f"🤠 **{member.display_name}**: {what} · <t:{int(crimes[-1][0])}:R>")
        sheriffs = [m.display_name for m in interaction.guild.members if is_sheriff(m)]
        embed = discord.Embed(title="📜 WANTED", color=GOLD,
                              description="\n".join(lines[:20]) or "Nobody. The town is quiet... too quiet. 🌵")
        embed.set_footer(text=f"Sheriff: {', '.join(sheriffs) or 'nobody yet (/king assign)'} · "
                              f"records fade after {S('CRIME_MEMORY_HOURS', 24)}h")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="jail", description="🔒 Who's locked up right now")
    @app_commands.guild_only()
    async def jail(self, interaction: discord.Interaction):
        lines = [f"🔒 **{j['name']}**: out <t:{int(j['until'])}:R> · bail {coins(j['bail'])}"
                 for uid, j in data()["jail"].items() if j["until"] > time.time() and j["guild"] == interaction.guild_id]
        await interaction.response.send_message("\n".join(lines) or "🔓 The jail is empty. 🕸️")


async def setup(bot):
    await bot.add_cog(Sheriff(bot))
