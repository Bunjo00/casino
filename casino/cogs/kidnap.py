"""🦹 The Kidnapper: the King hires one (/king assign → Kidnapper). They can /kidnap people for ransom.

- The victim gets 20 seconds to RUN, FIGHT BACK, or freeze.
- Kidnapped = a funny hostage role, no gambling/daily/give ("no Wi-Fi in the trunk"), and if they're in voice
  they get dragged to the hideout channel (the King picks it with /king hideout, or Gester makes 🚐 The Van)
  and dragged back every time they try to leave.
- Anyone can pay the ransom (the treasury takes a laundering cut) or try a heroic rescue: /hostages.
- Nobody pays in time? They get dropped off at a gas station.

Settings: the KIDNAP_ / RANSOM_ / RESCUE_ lines in settings.py.
"""
import asyncio
import random
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .. import config
from ..bank import bank
from ..ui import GOLD, GREEN, RED, coins, oops

S = lambda name, default: getattr(config, name, default)  # noqa: E731
HOUR = 3600
VAN_NAME = "🚐 The Van"

_warned_perms = {}  # guild id -> when the King was last told about missing permissions
_muffled = {}  # user id -> when they were last told to use the van chat
HOSTAGE_ROLES_DEFAULT = ["📦 In The Trunk", "🧸 Hostage", "🪢 Tied To A Chair", "🙊 Duct-Taped"]
PROOF_OF_LIFE = [
    "📸 {v} is fine. They've been given a juice box.",
    "📸 {v} has started teaching {k} how to play Valorant.",
    "📸 Stockholm syndrome levels: {pct}%.",
    "📸 {v} asked for snacks. {k} said no. {v} is now crying.",
    "📸 {v} and {k} are watching a movie together. It's getting weird.",
    "📸 {v} is still alive. {k} wants everyone to know the van has great AC.",
    "📸 {k} tried to read {v} a bedtime story. {v} critiqued the plot.",
    "📸 {v} has been blindfolded but is somehow still winning at rock paper scissors.",
]


def hostage_role_names():
    return S("HOSTAGE_ROLES", HOSTAGE_ROLES_DEFAULT)


def kidnapper_role_name():
    return S("KIDNAPPER_ROLE", "🦹 Kidnapper")


def data():
    k = bank.data.setdefault("kidnap", {})
    for key in ("held", "cooldown", "protected", "rescue_last", "hideout"):
        k.setdefault(key, {})
    return k


def save():
    bank.dirty = True


def held(uid):
    """The kidnapping record if this person is being held right now."""
    return data()["held"].get(str(uid))


def held_message(uid):
    """For other commands: a reason they can't play (kidnapped or in jail), or None."""
    from .sheriff import jail_message
    if jail_message(uid):
        return jail_message(uid)
    h = held(uid)
    if not h:
        return None
    return random.choice(["📦 You're tied up in a trunk. There's no Wi-Fi in here.",
                          "🪢 Your hands are tied. Literally. Someone pay your ransom (`/hostages`).",
                          "🙊 Mmmph mmph! (you're kidnapped, ask a friend to pay your ransom (`/hostages`))"])


def is_kidnapper(member):
    return any(r.name == kidnapper_role_name() for r in getattr(member, "roles", []))


def ransom_for(balance):
    raw = balance * S("RANSOM_RATE", 10) // 100
    return max(S("RANSOM_MIN", 200), min(S("RANSOM_MAX", 3000), raw))


def ransom_note(victim_name, amount):
    def letters(text):
        bubble = {c: chr(0x1F150 + ord(c) - 65) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}
        return " ".join("".join(bubble.get(ch, ch) for ch in word) for word in text.upper().split())
    return (f"✂️ {letters('WE HAVE')} **{victim_name.upper()}**\n"
            f"💰 {letters('PAY')} **{coins(amount)}** {letters('OR ELSE')}\n"
            f"-# `/hostages` to pay the ransom or play hero 🦸 · "
            f"they go free in {S('KIDNAP_HOURS', 2)}h if nobody pays")


class Van(discord.ui.View):
    """The victim's 20 seconds to react."""

    def __init__(self, cog, kidnapper, victim, channel):
        super().__init__(timeout=20)
        self.cog, self.kidnapper, self.victim, self.channel = cog, kidnapper, victim, channel
        self.done = False
        self.message = None

    async def interaction_check(self, interaction):
        if interaction.user.id != self.victim.id:
            await oops(interaction, "🍿 Not your kidnapping. Watch from a safe distance.")
            return False
        return True

    async def finish(self, interaction, text, color):
        embed = discord.Embed(title="🚐 Kidnapping", description=text, color=color)
        if interaction:
            await interaction.response.edit_message(content=None, embed=embed, view=None)
        elif self.message:
            await self.message.edit(content=None, embed=embed, view=None)

    async def resolve(self, choice, interaction=None):
        if self.done:
            return
        self.done = True
        self.stop()
        k, v = self.kidnapper.mention, self.victim.mention
        if choice == "run" and random.random() < S("KIDNAP_RUN_CHANCE", 0.40):
            return await self.finish(interaction, random.choice([
                f"🏃💨 {v} outran the van! {k} is now just a person who rented a van for no reason.",
                f"🏃 {v} escaped through a hedge. {k} got stuck in it.",
                f"🦘 {v} hopped a fence like a kangaroo. {k} gave up and went home."]), GREEN)
        if choice == "fight" and random.random() < S("KIDNAP_FIGHT_CHANCE", 0.25):
            fine = min(S("KIDNAP_FIGHT_FINE", 300), bank.balance(self.kidnapper.id))
            bank.take(self.kidnapper.id, fine)
            bank.add(self.victim.id, fine)
            save()
            return await self.finish(interaction, random.choice([
                f"🥊 {v} UPPERCUT {k}! The kidnapper pays **{coins(fine)}** in medical bills.",
                f"🍳 {v} hit {k} with a frying pan. {k} pays **{coins(fine)}** for the bruise."]), GOLD)
        fail = {"run": f"🏃 {v} tried to run... and tripped over their own shoelaces.",
                "fight": f"🥊 {v} threw a punch and missed by a mile.",
                "freeze": f"😶 {v} just stood there. Frozen. Like a deer in headlights."}[choice]
        text = await self.cog.take(self.kidnapper, self.victim, self.channel)
        await self.finish(interaction, fail + "\n\n" + text, RED)

    @discord.ui.button(label="RUN!", emoji="🏃", style=discord.ButtonStyle.green)
    async def run(self, interaction, button):
        await self.resolve("run", interaction)

    @discord.ui.button(label="Fight back", emoji="🥊", style=discord.ButtonStyle.red)
    async def fight(self, interaction, button):
        await self.resolve("fight", interaction)

    async def on_timeout(self):
        await self.resolve("freeze")


class Kidnap(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.ticker.start()

    async def cog_unload(self):
        self.ticker.cancel()

    # ---------- the hideout (voice) ----------
    async def hideout(self, guild, kidnapper=None, victim=None):
        """The King's chosen hideout channel, or 🚐 The Van (made on the spot)."""
        chosen = guild.get_channel(data()["hideout"].get(str(guild.id), 0))
        if isinstance(chosen, discord.VoiceChannel):
            return chosen
        van = discord.utils.get(guild.voice_channels, name=VAN_NAME)
        try:
            if van is None:
                van = await guild.create_voice_channel(VAN_NAME, reason="Somebody got kidnapped", overwrites={
                    guild.default_role: discord.PermissionOverwrite(connect=False),
                    guild.me: discord.PermissionOverwrite(connect=True, move_members=True, view_channel=True)})
                data().setdefault("made_vans", []).append(van.id)
                save()
            for m in (kidnapper, victim):
                if m:
                    await van.set_permissions(m, connect=True, view_channel=True)
        except discord.HTTPException:
            return None
        return van

    async def drag(self, member, channel, line=None):
        try:
            await member.move_to(channel, reason="Kidnapped")
            if line:
                await self.announce(member.guild.id, line)
            return True
        except discord.HTTPException as e:
            print(f"⚠️ couldn't drag {member} into {channel}: {e}")
            if time.time() - _warned_perms.get(member.guild.id, 0) > 600:  # (tell the King once in a while)
                _warned_perms[member.guild.id] = time.time()
                from .kingdom import report
                text = (f"⚠️ I couldn't drag **{member.display_name}** into **{channel.name}**. Give my role "
                        f"**Move Members**, and **View Channel + Connect** in {channel.name}.")
                if await report(member.guild, text):
                    return False
                await self.announce(member.guild.id, f"⚠️ I couldn't drag **{member.display_name}** into **{channel.name}**. "
                                                     f"Give my role **Move Members**, and **View Channel + Connect** in "
                                                     f"{channel.name}.")
            return False

    async def tidy_van(self, guild):
        van = discord.utils.get(guild.voice_channels, name=VAN_NAME)
        if van and (van.id == data()["hideout"].get(str(guild.id)) or van.id not in data().get("made_vans", [])):
            return  # (never delete a channel the King made or picked)
        if van and not van.members and not any(h["guild"] == guild.id for h in data()["held"].values()):
            try:
                await van.delete(reason="Nobody's kidnapped anymore")
            except discord.HTTPException:
                pass

    def van_chat(self, guild):
        from .kingdom import area_channel
        return area_channel(guild, "hideout")

    @commands.Cog.listener()
    async def on_message(self, message):
        """Hostages can only talk in the van chat (if the King picked one with /king here area:🚐 Kidnap hideout)."""
        if message.author.bot or not message.guild or not held(message.author.id):
            return
        from .kingdom import is_on
        cell = self.van_chat(message.guild)
        if not cell or message.channel.id == cell.id or not is_on(message.guild.id, "jailchat") \
                or not is_on(message.guild.id, "kidnap"):
            return
        try:
            await message.delete()
        except discord.HTTPException:
            return
        if time.time() - _muffled.get(message.author.id, 0) > 60:
            _muffled[message.author.id] = time.time()
            try:
                await message.channel.send(random.choice([
                    f"📦 *Mmmph mmph!* {message.author.mention} is yelling from the trunk. Hostages talk in {cell.mention}.",
                    f"🪢 {message.author.mention} wriggled a hand free to type... the kidnapper noticed. Use {cell.mention}.",
                    f"🙊 Duct tape says no, {message.author.mention}. You can talk in {cell.mention}."]), delete_after=15)
            except discord.HTTPException:
                pass

    async def announce(self, guild_id, text, held_rec=None):
        guild = self.bot.get_guild(guild_id)
        chat = self.van_chat(guild) if guild else None
        if chat and text:  # (everything kidnap-related also goes to the van chat)
            try:
                await chat.send(text, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                pass
            if (held_rec or {}).get("channel") == chat.id:
                return
        channel = self.bot.get_channel((held_rec or {}).get("channel", 0))
        if channel is None:
            guild = self.bot.get_guild(guild_id)
            ids = sorted(bank.channels(guild_id)) if guild else []
            channel = guild.get_channel(ids[0]) if ids else None
        if channel:
            try:
                await channel.send(text, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                pass

    # ---------- taking and releasing ----------
    async def take(self, kidnapper, victim, channel):
        """The kidnapping succeeded. Returns the text to show."""
        guild = victim.guild
        amount = ransom_for(bank.balance(victim.id))
        name = random.choice(hostage_role_names())
        role = discord.utils.get(guild.roles, name=name)
        try:
            if role is None:
                role = await guild.create_role(name=name, colour=discord.Colour(0x95A5A6), hoist=True, reason="Kidnapped")
            await victim.add_roles(role, reason=f"Kidnapped by {kidnapper}")
        except discord.HTTPException:
            role = None
        from_channel = victim.voice.channel.id if victim.voice and victim.voice.channel else None
        data()["held"][str(victim.id)] = {"guild": guild.id, "kidnapper": kidnapper.id, "ransom": amount,
                                          "since": time.time(), "until": time.time() + S("KIDNAP_HOURS", 2) * HOUR,
                                          "from": from_channel, "channel": channel.id, "proof": time.time(),
                                          "name": victim.display_name, "kname": kidnapper.display_name}
        save()
        from .sheriff import log_crime
        log_crime(kidnapper.id, "kidnap", victim.id)
        from . import badges
        badges.unlock(victim.id, "hostage")
        text = f"📦 **{victim.mention} has been KIDNAPPED by {kidnapper.mention}!**" + (f" New role: **{role.name}**" if role else "")
        if from_channel:
            spot = await self.hideout(guild, kidnapper, victim)
            if spot and await self.drag(victim, spot):
                text += f"\n🚐 They've been thrown into **{spot.name}**. Say hi, {victim.display_name}."
        chat = self.van_chat(guild)
        if chat and chat.id != channel.id:
            try:
                await chat.send(f"📦 **{victim.mention} has been thrown in the van!** You'll be talking in here for a while.\n"
                                f"💰 Ransom: {coins(amount)} · anyone can pay it with `/hostages` · or hope for a hero 🦸 "
                                f"or the 👮 Sheriff.")
            except discord.HTTPException:
                pass
        return text + "\n\n" + ransom_note(victim.display_name, amount)

    async def release(self, guild, uid, text):
        rec = data()["held"].pop(str(uid), None)
        if not rec:
            return
        data()["protected"][str(uid)] = time.time()
        save()
        member = guild.get_member(int(uid))
        if member is None:
            try:
                member = await guild.fetch_member(int(uid))
            except discord.HTTPException:
                member = None
        if member:
            shame = [r for r in member.roles if r.name in hostage_role_names()]
            try:
                if shame:
                    await member.remove_roles(*shame, reason="Released")
                home = guild.get_channel(rec.get("from") or 0)
                if member.voice and member.voice.channel and isinstance(home, discord.VoiceChannel) and home != member.voice.channel:
                    await member.move_to(home, reason="Released")
            except discord.HTTPException:
                pass
        await self.announce(guild.id, text, rec)
        await self.tidy_van(guild)

    # ---------- keeping hostages in the hideout ----------
    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        rec = held(member.id)
        if not rec or rec["guild"] != member.guild.id or after.channel is None:
            return
        from .sheriff import jailed
        if jailed(member.id):
            return  # (jail wins: never fight the jail over who gets them)
        spot = await self.hideout(member.guild, None, member)
        if spot and after.channel != spot:
            await asyncio.sleep(1)
            await self.drag(member, spot, random.choice([f"🚐 Nice try, **{member.display_name}**. Back in the van.",
                                                         f"🪢 **{member.display_name}** tried to escape. The rope says no.",
                                                         f"📦 **{member.display_name}** has been returned to the trunk."]))

    @tasks.loop(minutes=1)
    async def ticker(self):
        now = time.time()
        for uid, rec in list(data()["held"].items()):
            guild = self.bot.get_guild(rec["guild"])
            if guild is None:
                continue
            member = guild.get_member(int(uid))
            from .sheriff import jailed
            if member and member.voice and member.voice.channel and now <= rec["until"] and not jailed(member.id):
                spot = await self.hideout(guild, None, member)  # (catches anyone the voice event missed)
                if spot and member.voice.channel != spot:
                    await self.drag(member, spot)
            if now > rec["until"]:
                await self.release(guild, uid, random.choice([
                    f"⛽ {rec['kname']} got bored and dropped **{rec['name']}** off at a gas station. Nobody paid. Ouch. 💔",
                    f"🚪 Nobody paid for **{rec['name']}**, so {rec['kname']} just let them go. Awkward.",
                    f"🐾 {rec['kname']} released **{rec['name']}** after 2 hours. The ransom was too expensive for their friends apparently."]))
            elif now - rec.get("proof", 0) > S("PROOF_OF_LIFE_MINUTES", 30) * 60:
                rec["proof"] = now
                save()
                line = random.choice(PROOF_OF_LIFE).format(v=f"**{rec['name']}**", k=rec["kname"],
                                                           pct=min(99, int((now - rec["since"]) / 72)))
                await self.announce(guild.id, line + f"\n-# Ransom: {coins(rec['ransom'])} · `/hostages` to pay", rec)

    @ticker.before_loop
    async def before(self):
        await self.bot.wait_until_ready()

    # ---------- commands ----------
    def problem(self, me, victim, guild, now=None):
        """Why this kidnapping can't happen (or None). Used by /kidnap and by dragging someone into the hideout."""
        now = now or time.time()
        if not is_kidnapper(me):
            return "🙅 Only the 🦹 Kidnapper can do that. The King hands out the job with `/king assign`."
        if held_message(me.id):
            return held_message(me.id)
        if victim.bot or victim.id == me.id:
            return "🤨 Pick a real victim."
        if victim.id == guild.owner_id or victim.id in S("KING_IDS", []):
            return "👑 You can't kidnap the King. The royal guards laugh at you."
        if any(r.name == S("TAX_COLLECTOR_ROLE", "🧾 Tax Collector") for r in victim.roles):
            return "🧾 The Tax Collector is untouchable. You two are basically coworkers."
        if held(victim.id):
            return f"📦 {victim.display_name} is already kidnapped."
        from .sheriff import jailed
        if jailed(victim.id):
            return f"🔒 {victim.display_name} is in jail. The van can't fit through the bars."
        from .items import shield_message
        if shield_message(victim):
            return shield_message(victim)
        if any(r["kidnapper"] == me.id for r in data()["held"].values()):
            return "🚐 You already have a hostage. One at a time, the van is small."
        if bank.balance(victim.id) < S("KIDNAP_MIN_BALANCE", 500):
            return f"🥺 {victim.display_name} is too broke to ransom. Nobody would pay."
        safe = int(data()["protected"].get(str(victim.id), 0) + S("KIDNAP_PROTECT_HOURS", 12) * HOUR - now)
        if safe > 0:
            return f"🛡️ {victim.display_name} was just released. Leave them alone for {safe // HOUR + 1}h."
        wait = int(data()["cooldown"].get(str(me.id), 0) + S("KIDNAP_COOLDOWN_HOURS", 6) * HOUR - now)
        if wait > 0:
            return f"🚓 The cops are watching. Lay low for {wait // HOUR}h {wait % HOUR // 60 + 1}m."
        if bank.balance(me.id) < S("KIDNAP_VAN_COST", 200):
            return f"💸 Renting the van costs {coins(S('KIDNAP_VAN_COST', 200))}."
        return None

    @app_commands.command(name="kidnap", description="🦹 (Kidnapper) Throw someone in the van and demand a ransom")
    @app_commands.guild_only()
    async def kidnap(self, interaction: discord.Interaction, victim: discord.Member):
        me, guild, now = interaction.user, interaction.guild, time.time()
        why = self.problem(me, victim, guild, now)
        if why:
            return await oops(interaction, why)
        from .items import take_item
        cost = S("KIDNAP_VAN_COST", 200)
        if not bank.take(me.id, cost):
            return await oops(interaction, f"💸 Renting the van costs {coins(cost)}.")
        data()["cooldown"][str(me.id)] = now
        save()
        if take_item(victim.id, "smoke"):  # 🧨 smoke bomb: instant escape
            return await interaction.response.send_message(
                f"🚐 A white van pulls up next to {victim.mention}... 💨 **SMOKE BOMB!** By the time the smoke clears, "
                f"{victim.display_name} is gone. {me.mention} paid {coins(cost)} for the van for nothing. 🤡")
        view = Van(self, me, victim, interaction.channel)
        embed = discord.Embed(title="🚐 A suspicious white van pulls up...", color=RED,
                              description=f"{me.mention} jumps out next to {victim.mention}!\n\n"
                                          f"🏃 **RUN!** ({int(S('KIDNAP_RUN_CHANCE', 0.40) * 100)}% escape) · "
                                          f"🥊 **Fight back** ({int(S('KIDNAP_FIGHT_CHANCE', 0.25) * 100)}% win)\n"
                                          f"-# 20 seconds... or you freeze.")
        await interaction.response.send_message(content=victim.mention, embed=embed, view=view)
        view.message = await interaction.original_response()

    async def unkidnap(self, interaction: discord.Interaction, hostage: discord.Member):
        rec = held(hostage.id)
        if not rec:
            return await oops(interaction, f"😇 {hostage.display_name} isn't kidnapped.")
        user, guild = interaction.user, interaction.guild
        king = user.id == guild.owner_id or user.id in S("KING_IDS", [])
        if not king and user.id != rec["kidnapper"]:
            return await oops(interaction, "🙅 Only the King or their kidnapper can do that. Everyone else: pay the ransom or try a rescue.")
        await interaction.response.send_message("🕊️ Untying the ropes...", ephemeral=True)
        await self.release(guild, hostage.id, f"👑 **The King has freed {hostage.display_name}!** The kidnapper flees in shame. 🏃"
                           if king else f"🕊️ **{rec['kname']}** got bored and let **{hostage.display_name}** go. No ransom. 🤷")

    async def ransom(self, interaction: discord.Interaction, victim: discord.Member):
        rec = held(victim.id)
        if not rec:
            return await oops(interaction, f"😇 {victim.display_name} isn't kidnapped.")
        payer = interaction.user
        if payer.id == rec["kidnapper"]:
            return await oops(interaction, "🤨 Paying yourself? That's just... a gift.")
        amount = rec["ransom"]
        if not bank.take(payer.id, amount):
            return await oops(interaction, f"💸 The ransom is {coins(amount)}. You have {coins(bank.balance(payer.id))}. "
                                           "Get some friends to chip in... one at a time. 😬")
        cut = amount * S("RANSOM_TREASURY_CUT", 20) // 100
        bank.add(rec["kidnapper"], amount - cut)
        bank.treasury_add(cut)
        from .sheriff import log_crime
        log_crime(rec["kidnapper"], "ransom", victim.id)
        await interaction.response.send_message(f"💰 {payer.mention} paid **{coins(amount)}**...",
                                                allowed_mentions=discord.AllowedMentions.none())
        who = "themselves" if payer.id == victim.id else victim.display_name
        await self.release(interaction.guild, victim.id,
                           f"🕊️ **{victim.display_name} is FREE!** {payer.display_name} paid the ransom for {who}.\n"
                           f"-# 🦹 {coins(amount - cut)} to the kidnapper · 🏦 {coins(cut)} laundering fee to the Royal Treasury")

    async def rescue(self, interaction: discord.Interaction, victim: discord.Member):
        rec = held(victim.id)
        hero, now = interaction.user, time.time()
        if not rec:
            return await oops(interaction, f"😇 {victim.display_name} isn't kidnapped.")
        if hero.id in (rec["kidnapper"], victim.id):
            return await oops(interaction, "🤨 Nice try.")
        wait = int(data()["rescue_last"].get(str(hero.id), 0) + S("RESCUE_COOLDOWN_MINUTES", 60) * 60 - now)
        if wait > 0:
            return await oops(interaction, f"🩹 You're still bruised from last time. Try again in {wait // 60 + 1} min.")
        data()["rescue_last"][str(hero.id)] = now
        save()
        await interaction.response.send_message(f"🦸 {hero.mention} kicks down the door to save {victim.mention}...",
                                                allowed_mentions=discord.AllowedMentions.none())
        await asyncio.sleep(2.5)
        from .sheriff import is_sheriff
        if random.random() < (S("SHERIFF_RESCUE_CHANCE", 0.8) if is_sheriff(hero) else S("RESCUE_CHANCE", 0.25)):
            bounty = min(S("RESCUE_BOUNTY", 500), bank.balance(rec["kidnapper"]))
            bank.take(rec["kidnapper"], bounty)
            bank.add(hero.id, bounty)
            from . import badges
            badges.unlock(hero.id, "hero")
            await self.release(interaction.guild, victim.id,
                               f"🦸 **HERO!** {hero.display_name} rescued **{victim.display_name}**! "
                               f"{rec['kname']} pays a **{coins(bounty)}** bounty to the hero. 🏆")
        else:
            loss = min(S("RESCUE_FAIL_COST", 100), bank.balance(hero.id))
            bank.take(hero.id, loss)
            bank.add(rec["kidnapper"], loss)
            save()
            await interaction.followup.send(random.choice([
                f"🤕 {hero.mention} tripped over the duct tape. {rec['kname']} picks up the **{coins(loss)}** they dropped.",
                f"🚪 {hero.mention} kicked the wrong door. That was a closet. Lost **{coins(loss)}**.",
                f"🪤 {hero.mention} stepped on a LEGO and limped away. **-{coins(loss)}**."]),
                allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="hostages", description="📦 Who's kidnapped: pay a ransom, try a rescue, or escape")
    @app_commands.guild_only()
    async def hostages(self, interaction: discord.Interaction):
        rows = [(uid, r) for uid, r in data()["held"].items() if r["guild"] == interaction.guild_id]
        if not rows:
            return await interaction.response.send_message("😇 Nobody's kidnapped. Suspiciously peaceful.")
        lines = [f"📦 <@{uid}> held by <@{r['kidnapper']}> · ransom **{coins(r['ransom'])}** · free <t:{int(r['until'])}:R>"
                 for uid, r in rows]
        mine = held(interaction.user.id)
        e = discord.Embed(title="📦 Hostages", description="\n".join(lines), color=RED)
        e.set_footer(text="Pick a hostage below: 💰 ransom · 🦸 rescue" + (" · you can try to 🏃 escape" if mine else ""))
        await interaction.response.send_message(embed=e, view=HostagePanel(self, rows, bool(mine)),
                                                allowed_mentions=discord.AllowedMentions.none())


class HostagePanel(discord.ui.View):
    def __init__(self, cog, rows, kidnapped):
        super().__init__(timeout=600)
        self.cog = cog
        pick = discord.ui.Select(placeholder="📦 Pick a hostage...", options=[
            discord.SelectOption(label=f"{r.get('name', uid)} · ransom {r['ransom']:,}"[:100], value=uid) for uid, r in rows[:25]])
        pick.callback = self.picked
        self.add_item(pick)
        self.pick = pick
        if not kidnapped:
            self.remove_item(self.escape)

    async def picked(self, interaction):
        member = interaction.guild.get_member(int(self.pick.values[0]))
        if not member or not held(member.id):
            return await interaction.response.send_message("😇 They're already free.", ephemeral=True)
        rec = held(member.id)
        await interaction.response.send_message(f"📦 **{member.display_name}** · ransom **{coins(rec['ransom'])}**. What now?",
                                                view=HostageActions(self.cog, member), ephemeral=True)

    @discord.ui.button(label="Escape", emoji="🏃", style=discord.ButtonStyle.red, row=1)
    async def escape(self, interaction, button):
        cog = interaction.client.get_cog("EscapeGame")
        if cog:
            await cog.start(interaction)


class HostageActions(discord.ui.View):
    def __init__(self, cog, member):
        super().__init__(timeout=300)
        self.cog, self.member = cog, member

    @discord.ui.button(label="Pay ransom", emoji="💰", style=discord.ButtonStyle.green)
    async def pay(self, interaction, button):
        await self.cog.ransom(interaction, self.member)

    @discord.ui.button(label="Rescue", emoji="🦸", style=discord.ButtonStyle.blurple)
    async def save(self, interaction, button):
        await self.cog.rescue(interaction, self.member)

    @discord.ui.button(label="Release (King / kidnapper)", emoji="🔓", style=discord.ButtonStyle.secondary)
    async def let_go(self, interaction, button):
        from .release import free
        await free(interaction.client, interaction, self.member)


async def setup(bot):
    await bot.add_cog(Kidnap(bot))
