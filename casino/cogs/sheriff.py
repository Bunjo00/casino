"""👮 The Sheriff, 🔒 the County Jail and 🕵️ the Spy.

Crimes: a successful /rob, /steal, /kidnap or a collected ransom goes on the record for CRIME_MEMORY_HOURS.
With SECRET_CRIMES on, robberies and role thefts are anonymous ("someone pickpocketed you!"):
/wanted shows the crime but not who did it, until the Spy finds out and tips off the Sheriff.
(Kidnappings are always public: the whole van scene happens in the open.)

👮 Sheriff (/king assign sheriff)
  /arrest @person   jail + fine for anyone with a crime on their record (guilty or not, it's checked).
                    Clean record = the Sheriff pays an apology. Arresting the kidnapper frees their hostage.
  rescues           work SHERIFF_RESCUE_CHANCE of the time for the Sheriff (/hostages)
🔒 County Jail
  In jail: no games, rob, steal, kidnap, daily, give. In voice = dragged into the 🔒 County Jail channel
  (and back again if they leave). Ways out (/jail): wait, write lines (each = LINE_MINUTES off), escape, bail.
🕵️ Spy (/king assign spy, a secret job)
  /spy @victim           finds out (privately) who did the latest crime against them. SPY_CHANCE to succeed.
  /tip @suspect          an anonymous tip: their crimes show up on /wanted. Spy gets SPY_CUT% of the fine.
  Or sell what you know to the victim, or blackmail the thief (/give). Spy stuff is up to you. 🤫

Settings: the SHERIFF_ / JAIL_ / LINE_ / SPY_ / CRIME_ lines in settings.py.
"""
import asyncio
import random
import re
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .. import config
from ..bank import bank
from ..ui import GOLD, RED, coins, oops

S = lambda name, default: getattr(config, name, default)  # noqa: E731
CRIME_NAMES = {"rob": "🦹 robbery", "steal": "🎭 role theft", "kidnap": "🚐 kidnapping", "ransom": "💰 ransom money",
               "hack": "💻 hacking", "witchcraft": "🧙‍♀️ witchcraft",
               "jailbreak": "🏃 jailbreak",
               "heist": "🏦 bank heist"}
LINE_VERBS = {"heist": "rob the royal bank", "rob": "rob people", "steal": "steal roles", "kidnap": "kidnap people", "ransom": "take ransom money", "hack": "hack computers", "witchcraft": "curse people", "jailbreak": "break out of jail"}
JAIL_NAME = "🔒 County Jail"


def data():
    d = bank.data.setdefault("sheriff", {})
    for key in ("jail", "crimes", "last_arrest", "county", "intel", "tips", "last_spy", "jailchat"):
        d.setdefault(key, {})
    return d


def save():
    bank.dirty = True


def has_role(member, setting, default):
    return any(r.name == S(setting, default) for r in getattr(member, "roles", []))


def is_sheriff(member):
    return has_role(member, "SHERIFF_ROLE", "👮 Sheriff")


def is_spy(member):
    return has_role(member, "SPY_ROLE", "🕵️ Spy")


# ---------- crimes (used by the other cogs) ----------
def secret(what):
    return S("SECRET_CRIMES", True) and what in ("rob", "steal")


def log_crime(uid, what, victim_id=None):
    """Writes a crime on someone's record. Each crime: {t, what, victim, known, id}."""
    now = time.time()
    crimes = record(uid)
    crimes.append({"t": now, "what": what, "victim": victim_id, "known": not secret(what),
                   "id": f"{uid}-{int(now * 1000)}"})
    data()["crimes"][str(uid)] = crimes[-10:]
    save()


def record(uid):
    """Their crimes from the last CRIME_MEMORY_HOURS."""
    keep, now, out = S("CRIME_MEMORY_HOURS", 24) * 3600, time.time(), []
    for c in data()["crimes"].get(str(uid), []):
        if isinstance(c, list):  # (old format)
            c = {"t": c[0], "what": c[1], "victim": None, "known": True, "id": f"{uid}-{int(c[0] * 1000)}"}
        if now - c["t"] < keep:
            out.append(c)
    return out


def charges(crimes):
    return ", ".join(sorted({CRIME_NAMES.get(c["what"], c["what"]) for c in crimes}))


# ---------- jail ----------
def jailed(uid):
    j = data()["jail"].get(str(uid))
    return j if j and j["until"] > time.time() else None


def jail_message(uid):
    j = jailed(uid)
    if not j:
        return None
    left = int(j["until"] - time.time()) // 60 + 1
    return random.choice([f"🔒 You're in jail for **{left} more min**. No gambling behind bars. (`/jail` to write lines, escape or pay bail)",
                          f"👮 Nice try. You're locked up for **{left} min**. Eat your prison soup. (`/jail`)",
                          f"🧱 The walls are thick and the Wi-Fi is worse. **{left} min** left. (`/jail`)"])


_lines = {}  # user id -> the line they have to write right now
_yelled = {}  # user id -> when they were last told to use the jail chat


def new_line(uid):
    j = jailed(uid) or {}
    verb = LINE_VERBS.get(j.get("crime"), "do crimes")
    _lines[uid] = f"I will not {verb} again #{random.randint(1000, 9999)}"
    return _lines[uid]


def tidy(text):
    return re.sub(r"[^a-z0-9#]+", " ", text.lower()).strip()


class LineBox(discord.ui.Modal):
    def __init__(self, cog, uid):
        j = jailed(uid)
        left = int(j["until"] - time.time()) // 60 + 1 if j else 0
        super().__init__(title=f"✍️ Write your line ({left} min left)"[:45])
        self.cog, self.uid = cog, uid
        self.line = new_line(uid)
        self.box = discord.ui.TextInput(label="Type this line exactly:", placeholder=self.line, max_length=100)
        self.add_item(self.box)

    async def on_submit(self, interaction):
        j = jailed(self.uid)
        if not j:
            return await interaction.response.send_message("🔓 You're already out!", ephemeral=True)
        if tidy(self.box.value) != tidy(self.line):
            return await interaction.response.send_message(
                f"❌ The guard rips it up. It had to say: **{self.line}**", view=MoreLines(self.cog, self.uid), ephemeral=True)
        j["until"] -= S("LINE_MINUTES", 3) * 60
        j["lines"] = j.get("lines", 0) + 1
        save()
        if j["until"] <= time.time():
            await interaction.response.send_message("🔓 That's enough lines. You're free! Go and sin no more.", ephemeral=True)
            from . import badges
            badges.unlock(self.uid, "bart")
            return await self.cog.release(j["guild"], self.uid, f"✍️ **{j['name']}** wrote **{j['lines']} lines** and got "
                                                                f"out of jail early. Their hand hurts. 🖐️")
        left = int(j["until"] - time.time()) // 60 + 1
        await interaction.response.send_message(f"✅ Line {j['lines']} accepted. **{left} min** to go.",
                                                view=MoreLines(self.cog, self.uid), ephemeral=True)


class MoreLines(discord.ui.View):
    def __init__(self, cog, uid):
        super().__init__(timeout=600)
        self.cog, self.uid = cog, uid

    @discord.ui.button(label="Next line", emoji="✍️", style=discord.ButtonStyle.blurple)
    async def more(self, interaction, button):
        if not jailed(self.uid):
            return await interaction.response.send_message("🔓 You're already out!", ephemeral=True)
        await interaction.response.send_modal(LineBox(self.cog, self.uid))


class JailPanel(discord.ui.View):
    def __init__(self, cog, who, mine):
        super().__init__(timeout=600)
        self.cog, self.who = cog, who
        if not mine:  # (a visitor can only pay the bail)
            self.remove_item(self.write)
            self.remove_item(self.escape)

    @discord.ui.button(label="Write a line", emoji="✍️", style=discord.ButtonStyle.blurple)
    async def write(self, interaction, button):
        if interaction.user.id != self.who.id:
            return await interaction.response.send_message("🙅 Not your cell.", ephemeral=True)
        await self.cog.lines(interaction)

    @discord.ui.button(label="Escape", emoji="🏃", style=discord.ButtonStyle.red)
    async def escape(self, interaction, button):
        cog = interaction.client.get_cog("EscapeGame")
        if cog:
            await cog.start(interaction)

    @discord.ui.button(label="Pay bail", emoji="💰", style=discord.ButtonStyle.green)
    async def pay(self, interaction, button):
        await self.cog.bail(interaction, self.who)

    @discord.ui.button(label="Release (Sheriff / King)", emoji="🔓", style=discord.ButtonStyle.secondary)
    async def let_out(self, interaction, button):
        from .release import free
        await free(interaction.client, interaction, self.who)


class BailPicker(discord.ui.View):
    def __init__(self, cog, rows):
        super().__init__(timeout=300)
        self.cog = cog
        pick = discord.ui.Select(placeholder="🔓 Pay someone's bail...", options=[
            discord.SelectOption(label=f"{j['name']} · bail {j['bail']:,}"[:100], value=uid) for uid, j in rows[:25]])
        pick.callback = self.picked
        self.add_item(pick)
        self.pick = pick

    async def picked(self, interaction):
        member = interaction.guild.get_member(int(self.pick.values[0]))
        if not member:
            return await interaction.response.send_message("🤷 They left.", ephemeral=True)
        await self.cog.bail(interaction, member)


class TipButton(discord.ui.View):
    def __init__(self, cog, thief):
        super().__init__(timeout=1800)
        self.cog, self.thief = cog, thief

    @discord.ui.button(label="Tip the Sheriff", emoji="📨", style=discord.ButtonStyle.secondary)
    async def send_tip(self, interaction, button):
        await self.cog.tip(interaction, self.thief)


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

    # ---------- the jail role and the County Jail voice channel ----------
    async def set_jail_role(self, guild, member, on):
        name = S("JAIL_ROLE", "🔒 In Jail")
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

    async def county(self, guild, prisoner=None):
        """The King's chosen jail channel (/king jail), or 🔒 County Jail (made on the spot)."""
        chosen = guild.get_channel(data()["county"].get(str(guild.id), 0))
        if isinstance(chosen, discord.VoiceChannel):
            return chosen
        cell = discord.utils.get(guild.voice_channels, name=JAIL_NAME)
        try:
            if cell is None:
                cell = await guild.create_voice_channel(JAIL_NAME, reason="Somebody got arrested", overwrites={
                    guild.default_role: discord.PermissionOverwrite(connect=False),
                    guild.me: discord.PermissionOverwrite(connect=True, move_members=True, view_channel=True)})
                data().setdefault("made_cells", []).append(cell.id)
                save()
            if prisoner:
                await cell.set_permissions(prisoner, connect=True, view_channel=True)
        except discord.HTTPException:
            return None
        return cell

    async def tidy_cell(self, guild):
        cell = discord.utils.get(guild.voice_channels, name=JAIL_NAME)
        if cell and cell.id == data()["county"].get(str(guild.id)):
            return  # (the King picked this channel: never delete it)
        if cell and getattr(cell, "created_at", None) and cell.id not in data().setdefault("made_cells", []):
            return  # (not one Gester made itself)
        if cell and not cell.members and not any(j["guild"] == guild.id for j in data()["jail"].values()):
            try:
                await cell.delete(reason="The jail is empty")
            except discord.HTTPException:
                pass

    async def lock_up(self, member):
        if not (member.voice and member.voice.channel):
            return False
        cell = await self.county(member.guild, member)
        if cell and member.voice.channel != cell:
            try:
                await member.move_to(cell, reason="In jail")
                return cell
            except discord.HTTPException as e:
                print(f"⚠️ couldn't move {member} to jail: {e}")
                j = jailed(member.id) or {}
                ch = member.guild.get_channel(j.get("channel") or 0)
                if time.time() - _yelled.get(-member.guild.id, 0) > 600:
                    _yelled[-member.guild.id] = time.time()
                    from .kingdom import report
                    if await report(member.guild, f"⚠️ I couldn't move **{member.display_name}** into **{cell.name}**. "
                                                  f"Give my role **Move Members**, and **View Channel + Connect** in {cell.name}."):
                        return False
                    if not ch:
                        return False
                    try:
                        await ch.send(f"⚠️ I couldn't move **{member.display_name}** into **{cell.name}**. Give my role "
                                      f"**Move Members**, and **View Channel + Connect** in {cell.name}.")
                    except discord.HTTPException:
                        pass
                return False
        return cell

    def jail_chat(self, guild):
        return guild.get_channel(data()["jailchat"].get(str(guild.id), 0))

    @commands.Cog.listener()
    async def on_message(self, message):
        """Prisoners can only talk in the jail chat (if the King picked one with /king jail chat:)."""
        if message.author.bot or not message.guild or not S("JAIL_CHAT_ONLY", True) or not jailed(message.author.id):
            return
        from .kingdom import is_on
        if not is_on(message.guild.id, "jailchat") or not is_on(message.guild.id, "sheriff"):
            return
        cell = self.jail_chat(message.guild)
        if not cell or message.channel.id == cell.id:
            return
        try:
            await message.delete()
        except discord.HTTPException:
            return  # (no Manage Messages)
        if time.time() - _yelled.get(message.author.id, 0) > 60:
            _yelled[message.author.id] = time.time()
            try:
                await message.channel.send(random.choice([
                    f"🔒 {message.author.mention} tried to yell through the bars. Prisoners talk in {cell.mention}.",
                    f"👮 Back in your cell, {message.author.mention}. You can talk in {cell.mention}.",
                    f"🥄 {message.author.mention} slipped a note under the door. The guard ate it. Use {cell.mention}."]),
                    delete_after=15)
            except discord.HTTPException:
                pass

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        j = jailed(member.id)
        if not j or j["guild"] != member.guild.id or after.channel is None:
            return
        cell = await self.county(member.guild, member)
        if cell and after.channel != cell:
            await asyncio.sleep(1)
            if await self.lock_up(member):
                channel = member.guild.get_channel(j.get("channel") or 0)
                if channel:
                    try:
                        await channel.send(random.choice([f"🔒 **{member.display_name}** tried to break out. Back in the cell.",
                                                          f"👮 Nice try, **{member.display_name}**. The bars are real.",
                                                          f"🥄 **{member.display_name}** was digging with a spoon. Back inside."]),
                                           allowed_mentions=discord.AllowedMentions.none())
                    except discord.HTTPException:
                        pass

    async def release(self, guild_id, uid, text):
        j = data()["jail"].pop(str(uid), None)
        _lines.pop(int(uid), None)
        save()
        guild = self.bot.get_guild(guild_id)
        if not guild:
            return
        member = await self.member(guild, uid)
        if member:
            await self.set_jail_role(guild, member, False)
            home = guild.get_channel((j or {}).get("from") or 0)
            if member.voice and member.voice.channel and isinstance(home, discord.VoiceChannel) and home != member.voice.channel:
                try:
                    await member.move_to(home, reason="Out of jail")
                except discord.HTTPException:
                    pass
        channel = guild.get_channel((j or {}).get("channel") or 0)
        if channel and text:
            try:
                await channel.send(text, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                pass
        await self.tidy_cell(guild)

    @tasks.loop(minutes=1)
    async def ticker(self):
        now = time.time()
        for uid, j in list(data()["jail"].items()):
            guild = self.bot.get_guild(j["guild"])
            member = guild.get_member(int(uid)) if guild else None
            if member and j["until"] > now and member.voice and member.voice.channel:
                await self.lock_up(member)  # (catches anyone the voice event missed)
            if j["until"] <= now:
                await self.release(j["guild"], uid, f"🔓 **{j['name']}** served their time and walks out of jail. "
                                                    "Behave this time. 👀")

    @ticker.before_loop
    async def before(self):
        await self.bot.wait_until_ready()

    # ---------- 👮 sheriff ----------
    def problem(self, cop, suspect, guild, now=None):
        """Why this arrest can't happen (or None). Used by /arrest and by dragging someone into the jail."""
        now = now or time.time()
        if not is_sheriff(cop):
            return "🙅 Only the 👮 Sheriff can arrest people. The King hands out the badge with `/king assign`."
        if suspect.bot or suspect.id == cop.id:
            return "🤨 Pick a real suspect."
        if suspect.id == guild.owner_id or suspect.id in S("KING_IDS", []):
            return "👑 You can't arrest the King. The King IS the law."
        if jailed(suspect.id):
            return f"🔒 {suspect.display_name} is already in jail."
        from .kidnap import held
        if held(suspect.id):
            return f"📦 {suspect.display_name} is tied up in a trunk somewhere. Rescue them first (`/hostages`), then arrest them."
        wait = int(data()["last_arrest"].get(str(cop.id), 0) + S("ARREST_COOLDOWN_MINUTES", 10) * 60 - now)
        if wait > 0:
            return f"📝 Still doing paperwork from the last arrest. {wait // 60 + 1} min."
        return None

    @app_commands.command(name="arrest", description="👮 (Sheriff) Throw a criminal in jail")
    @app_commands.guild_only()
    async def arrest(self, interaction: discord.Interaction, suspect: discord.Member):
        why = self.problem(interaction.user, suspect, interaction.guild)
        if why:
            return await oops(interaction, why)
        first = [True]

        async def say(content=None, **kwargs):
            if first[0]:
                first[0] = False
                return await interaction.response.send_message(content=content, **kwargs)
            return await interaction.followup.send(content=content, **kwargs)
        await self.book(interaction.guild, interaction.user, suspect, interaction.channel_id, say)

    async def book(self, guild, cop, suspect, channel_id, say):
        """Does the arrest (checks already passed). say(...) posts a message. Returns True if they went to jail."""
        now = time.time()
        data()["last_arrest"][str(cop.id)] = now
        crimes = record(suspect.id)

        if not crimes:  # innocent!
            sorry = min(S("FALSE_ARREST_PAY", 200), bank.balance(cop.id))
            bank.take(cop.id, sorry)
            bank.add(suspect.id, sorry)
            save()
            await say(random.choice([
                f"🤦 {cop.mention} slapped the cuffs on {suspect.mention}... who did **nothing wrong**. "
                f"The Sheriff pays **{coins(sorry)}** in apology money.",
                f"🚨 FALSE ARREST! {suspect.mention} was just minding their business. "
                f"{cop.mention} pays them **{coins(sorry)}** and a sincere 'my bad'.",
            ]), allowed_mentions=discord.AllowedMentions(users=[suspect]))
            return False
        hunch = not any(c["known"] for c in crimes)
        from .events import active
        wave = 2 if active("crimewave") else 1  # (🚨 Crime Wave: double fines)
        fine = min(S("JAIL_FINE_MAX", 1000) * wave, bank.balance(suspect.id) * S("JAIL_FINE_PCT", 10) * wave // 100)
        bank.take(suspect.id, fine)
        cut = fine * S("SHERIFF_CUT", 25) // 100
        spy_id = data()["tips"].pop(str(suspect.id), None)
        spy_cut = fine * S("SPY_CUT", 10) // 100 if spy_id else 0
        bank.add(cop.id, cut)
        if spy_cut:
            bank.add(spy_id, spy_cut)
        bank.treasury_add(fine - cut - spy_cut)
        minutes = S("JAIL_MINUTES", 30)
        from_vc = suspect.voice.channel.id if suspect.voice and suspect.voice.channel else None
        data()["jail"][str(suspect.id)] = {"until": now + minutes * 60, "guild": guild.id, "name": suspect.display_name,
                                           "channel": channel_id, "bail": max(S("BAIL_MIN", 200), fine * 2),
                                           "crime": crimes[-1]["what"], "from": from_vc, "lines": 0}
        data()["crimes"].pop(str(suspect.id), None)  # (their record is paid for)
        save()
        await self.set_jail_role(guild, suspect, True)
        from . import badges
        badges.count(cop.id, "arrests")
        badges.count(suspect.id, "jailed")
        lines = -(-minutes // S("LINE_MINUTES", 3))
        embed = discord.Embed(title="🚨 ARRESTED!", color=RED,
                              description=f"👮 {cop.mention} cuffs {suspect.mention}!"
                                          + (" *(on a hunch... and they were right!)*" if hunch else "") + "\n\n"
                                          f"**Charges:** {charges(crimes)}\n**Sentence:** {minutes} minutes in jail 🔒\n"
                                          f"**Fine:** {coins(fine)} (👮 {coins(cut)} to the Sheriff"
                                          + (f" · 🕵️ {coins(spy_cut)} to a mystery informant" if spy_cut else "")
                                          + " · 🏦 the rest to the treasury)\n\n"
                                          f"**Ways out:** wait · `/jail` → ✍️ write ~{lines} lines · 🏃 escape · 🔓 bail "
                                          f"({coins(data()['jail'][str(suspect.id)]['bail'])})")
        await say(content=suspect.mention, embed=embed)
        chat = self.jail_chat(guild)
        if chat:
            try:
                await chat.send(f"🔒 **Welcome to County Jail, {suspect.mention}!** You'll be talking in here for a while.\n"
                                f"Ways out: wait <t:{int(now + minutes * 60)}:R> · `/jail` → ✍️ lines · 🏃 escape · 🔓 bail\n"
                                f"-# Visitors welcome. Feeding the prisoners is not.")
            except discord.HTTPException:
                pass
        cell = await self.lock_up(suspect)
        if cell:
            await say(f"🚔 {suspect.display_name} has been thrown into **{cell.name}**.",
                      allowed_mentions=discord.AllowedMentions.none())

        # arresting the kidnapper frees their hostage
        from . import kidnap
        for vid, rec in list(kidnap.data()["held"].items()):
            if rec["kidnapper"] == suspect.id:
                cog = self.bot.get_cog("Kidnap")
                if cog:
                    await cog.release(guild, vid, f"🕊️ **{rec.get('name', 'The hostage')} is FREE!** The Sheriff busted "
                                                  f"the kidnapper. No ransom needed. 👮")
        return True

    async def jail_for(self, guild, member, minutes, crime, channel_id):
        """Straight to jail, no fine (events like a failed Bank Heist)."""
        from_vc = member.voice.channel.id if getattr(member, "voice", None) and member.voice.channel else None
        data()["jail"][str(member.id)] = {"until": time.time() + minutes * 60, "guild": guild.id, "name": member.display_name,
                                          "channel": channel_id, "bail": S("BAIL_MIN", 200), "crime": crime,
                                          "from": from_vc, "lines": 0}
        save()
        await self.set_jail_role(guild, member, True)
        await self.lock_up(member)

    # ---------- 🔒 jail ----------
    async def lines(self, interaction: discord.Interaction):
        if not jailed(interaction.user.id):
            return await oops(interaction, "😇 You're not in jail. (Yet.)")
        await interaction.response.send_modal(LineBox(self, interaction.user.id))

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

    @app_commands.command(name="jail", description="🔒 The jail: write lines, escape, pay bail (or see who's inside)")
    @app_commands.describe(user="Someone's cell (to pay their bail)")
    @app_commands.guild_only()
    async def jail(self, interaction: discord.Interaction, user: discord.Member = None):
        me = interaction.user
        who = user or me
        j = jailed(who.id)
        if j:
            left = int(j["until"] - time.time()) // 60 + 1
            mine = who.id == me.id
            e = discord.Embed(title=f"🔒 {'Your cell' if mine else who.display_name + chr(39) + 's cell'}", color=RED,
                              description=f"⏳ out <t:{int(j['until'])}:R> ({left} min)\n"
                                          f"✍️ every line you write = {S('LINE_MINUTES', 3)} min off · 🏃 one escape try every "
                                          f"{S('ESCAPE_COOLDOWN_MINUTES', 15)} min\n🔓 bail: **{coins(j['bail'])}**"
                                          + (f" · lines written: {j['lines']}" if j.get("lines") else ""))
            return await interaction.response.send_message(embed=e, view=JailPanel(self, who, mine), ephemeral=mine)
        rows = [(uid, j) for uid, j in data()["jail"].items() if j["until"] > time.time() and j["guild"] == interaction.guild_id]
        if not rows:
            return await interaction.response.send_message("🔓 The jail is empty. 🕸️" if not user else
                                                           f"😇 {user.display_name} isn't in jail.")
        lines = [f"🔒 **{j['name']}**: out <t:{int(j['until'])}:R> · bail {coins(j['bail'])}" for uid, j in rows]
        await interaction.response.send_message(embed=discord.Embed(title="🔒 County Jail", color=RED, description="\n".join(lines)),
                                                view=BailPicker(self, rows))

    @app_commands.command(name="wanted", description="📜 Recent crimes and known suspects")
    @app_commands.guild_only()
    async def wanted(self, interaction: discord.Interaction):
        guild = interaction.guild
        known, unsolved = [], []
        for uid in list(data()["crimes"]):
            crimes = record(uid)
            member = guild.get_member(int(uid))
            if not crimes or jailed(uid) or not member:
                continue
            seen = [c for c in crimes if c["known"]]
            if seen:
                known.append((seen[-1]["t"], f"🤠 **{member.display_name}**: {charges(seen)} · <t:{int(seen[-1]['t'])}:R>"))
            for c in crimes:
                if not c["known"]:
                    victim = guild.get_member(c["victim"] or 0)
                    unsolved.append((c["t"], f"❓ {CRIME_NAMES.get(c['what'], c['what'])}"
                                             + (f" against **{victim.display_name}**" if victim else "")
                                             + f" · <t:{int(c['t'])}:R>"))
        embed = discord.Embed(title="📜 WANTED", color=GOLD)
        embed.add_field(name="🤠 Known suspects", inline=False,
                        value="\n".join(t for _, t in sorted(known, reverse=True)[:12]) or "Nobody. Too quiet... 🌵")
        if unsolved:
            embed.add_field(name="🕵️ Unsolved crimes (suspect unknown)", inline=False,
                            value="\n".join(t for _, t in sorted(unsolved, reverse=True)[:12]))
        sheriffs = [m.display_name for m in guild.members if is_sheriff(m)]
        embed.set_footer(text=f"Sheriff: {', '.join(sheriffs) or 'nobody yet (/king assign)'} · "
                              f"records fade after {S('CRIME_MEMORY_HOURS', 24)}h")
        await interaction.response.send_message(embed=embed)

    # ---------- 🕵️ spy ----------
    @app_commands.command(name="spy", description="🕵️ (Spy) Find out who did the latest crime against someone")
    @app_commands.describe(victim="Who got robbed")
    @app_commands.guild_only()
    async def spy(self, interaction: discord.Interaction, victim: discord.Member):
        await self.investigate(interaction, victim)

    async def investigate(self, interaction: discord.Interaction, victim: discord.Member):
        spy, now = interaction.user, time.time()
        if not is_spy(spy):
            return await oops(interaction, "🙅 You're not a spy. (Or are you? No. You're not.)")
        latest = None
        for uid in list(data()["crimes"]):
            for c in record(uid):
                if c.get("victim") == victim.id and (latest is None or c["t"] > latest[1]["t"]):
                    latest = (int(uid), c)
        if not latest:
            return await oops(interaction, f"🕵️ No crimes against {victim.display_name} lately.")
        wait = int(data()["last_spy"].get(str(spy.id), 0) + S("SPY_COOLDOWN_MINUTES", 10) * 60 - now)
        if wait > 0:
            return await oops(interaction, f"🕶️ Your cover needs to cool off. {wait // 60 + 1} min.")
        data()["last_spy"][str(spy.id)] = now
        save()
        if random.random() > S("SPY_CHANCE", 0.7):
            return await oops(interaction, random.choice(["🕵️ The trail went cold. Footprints... then nothing.",
                                                          "🕵️ Your informant ghosted you. Try again later.",
                                                          "🕵️ You followed the wrong person for an hour. It was a mailman."]))
        thief_id, c = latest
        from .items import take_item
        if take_item(thief_id, "disguise") or take_item(thief_id, "invis"):  # (the thief bought a disguise: wasted trip)
            return await oops(interaction, "🕵️ You followed a suspect for an hour... it was someone in a really good "
                                           "🕶️ disguise. The trail went cold.")
        thief = interaction.guild.get_member(thief_id)
        name = thief.display_name if thief else "someone who left"
        data()["intel"].setdefault(str(spy.id), {})[str(thief_id)] = now
        save()
        text = (f"🕵️ **It was {name}.** ({CRIME_NAMES.get(c['what'], c['what'])} against {victim.display_name}, "
                f"<t:{int(c['t'])}:R>)\n-# Only you know. Tip the Sheriff, sell it to {victim.display_name}... or blackmail {name}. 🤫")
        view = TipButton(self, thief) if thief else None
        await interaction.response.send_message(text, ephemeral=True, **({"view": view} if view else {}))

    async def tip(self, interaction: discord.Interaction, suspect: discord.Member):
        spy = interaction.user
        if not is_spy(spy):
            return await oops(interaction, "🙅 Only the Spy sends tips. Or snitches. Same thing.")
        if str(suspect.id) not in data()["intel"].get(str(spy.id), {}):
            return await oops(interaction, f"🕵️ You haven't found anything on {suspect.display_name}. `/spy` on their victim first.")
        crimes = record(suspect.id)
        hidden = [c for c in crimes if not c["known"]]
        if not hidden:
            return await oops(interaction, f"🕵️ Everyone already knows about {suspect.display_name}. (Or their record expired.)")
        for c in crimes:
            c["known"] = True
        data()["crimes"][str(suspect.id)] = crimes
        data()["tips"][str(suspect.id)] = spy.id
        data()["intel"][str(spy.id)].pop(str(suspect.id), None)
        save()
        await interaction.response.send_message("🕵️ Tip sent. Nobody saw you. 🤫", ephemeral=True)
        await interaction.channel.send(f"📨 **An anonymous tip arrives...** {suspect.mention} is behind the "
                                       f"{charges(hidden)}! 👮 Sheriff, it's on `/wanted`.",
                                       allowed_mentions=discord.AllowedMentions(users=[suspect]))


async def setup(bot):
    await bot.add_cog(Sheriff(bot))
