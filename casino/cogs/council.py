"""🏛️ The Royal Council and 🧹 the 2-week inactivity rule.

COUNCIL
- /king council add|remove|list @person: the council (role COUNCIL_ROLE). The King (and admins) always count as council.
- Someone new joins → a vote in the council channel (/king here area:🏛️ Council): ✅ Keep / ❌ Remove.
  Anonymous (only the totals show). Closes when every council member voted, or after COUNCIL_VOTE_HOURS.
  Majority wins; a tie goes the King's way (no King vote = keep). Remove = a polite DM, then a kick.

INACTIVITY
- Activity = any message, being in voice, or using Gester. Joining the server counts as activity too.
- First start: Gester reads the last INACTIVE_DAYS days of chat (and who's in voice now) to see who's been around.
  Everyone already inactive goes on ONE list in the council channel: the King clicks "Remove them" (or "Not now"),
  because Discord keeps no record of past voice activity (a voice-only person could look inactive).
- After that, automatic: a friendly warning DM at INACTIVE_WARN_DAYS, kicked at INACTIVE_DAYS (2+ days after the warning).
- Never removed: the King, admins, the council, royal jobs, bots, INACTIVE_SAFE_ROLES, and anyone on /king safe.
"""
import asyncio
import time
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands
from discord.ext import commands, tasks

from .. import config
from ..bank import bank
from ..ui import GOLD, GREEN, RED, oops

S = lambda name, default: getattr(config, name, default)  # noqa: E731
DAY = 86400


def data():
    d = bank.data.setdefault("council", {})
    for key in ("votes", "activity", "warned", "safe", "scanned", "sweeps"):
        d.setdefault(key, {})
    return d


def council_role(guild):
    return discord.utils.get(guild.roles, name=S("COUNCIL_ROLE", "🏛️ Royal Council"))


def is_king(member):
    return member.id == member.guild.owner_id or member.id in S("KING_IDS", [])


def on_council(member):
    perms = getattr(member, "guild_permissions", None)
    return is_king(member) or bool(perms and perms.administrator) or \
        any(r.name == S("COUNCIL_ROLE", "🏛️ Royal Council") for r in getattr(member, "roles", []))


def council_members(guild):
    return [m for m in guild.members if not m.bot and on_council(m)]


def council_channel(guild):
    from .kingdom import area_channel
    return area_channel(guild, "council")


def feature_on(guild_id, key):
    from .kingdom import is_on
    return is_on(guild_id, key)


# ---------- activity ----------
def seen(guild_id, uid, when=None):
    acts = data()["activity"].setdefault(str(guild_id), {})
    when = when or time.time()
    if when - acts.get(str(uid), 0) > 3600:  # (once an hour is plenty: saves the SD card from constant writing)
        acts[str(uid)] = when
        data()["warned"].get(str(guild_id), {}).pop(str(uid), None)
        bank.dirty = True


def last_active(member):
    joined = member.joined_at.timestamp() if member.joined_at else 0
    return max(joined, data()["activity"].get(str(member.guild.id), {}).get(str(member.id), 0))


def exempt(member):
    if member.bot or on_council(member):
        return True
    from .kingdom import JOBS, job_role_name
    safe_roles = set(S("INACTIVE_SAFE_ROLES", [])) | {job_role_name(j) for j in JOBS}
    if any(r.name in safe_roles for r in member.roles):
        return True
    return str(member.id) in data()["safe"].get(str(member.guild.id), [])


def days_quiet(member):
    return (time.time() - last_active(member)) / DAY


# ---------- the join vote ----------
def vote_embed(v, closed=None):
    keep = sum(1 for x in v["votes"].values() if x == "keep")
    remove = sum(1 for x in v["votes"].values() if x == "remove")
    color = GREEN if closed == "keep" else RED if closed == "remove" else GOLD
    applied = bool(v.get("answers"))
    e = discord.Embed(title=f"📝 {v['name']} wants to join" if applied else f"🆕 {v['name']} joined the server", color=color,
                      description=f"<@{v['member']}> · account made <t:{v['created']}:R>\n\n"
                                  f"**{'Let them in?' if applied else 'Keep them?'}**\n✅ {keep}   ❌ {remove}   *(votes are anonymous)*")
    for q, a in (v.get("answers") or [])[:5]:
        e.add_field(name=q[:250], value=(a or "-")[:1000], inline=False)
    if closed:
        e.add_field(name="Result", value={"keep": "✅ **Let in.** Welcome!" if applied else "✅ **Kept.** Welcome!",
                                          "remove": "❌ **Removed** by the council.",
                                          "left": "🚪 They left before the vote ended."}[closed]
                    + ("\n-# 👑 decided by the King" if v.get("king") else ""))
    else:
        e.set_footer(text=f"Closes when everyone voted, or in {S('COUNCIL_VOTE_HOURS', 24)}h · a tie goes the King's way · "
                          "👑 buttons: the King decides right away")
    return e


class CouncilVote(discord.ui.View):
    """Works after restarts too: the vote is looked up by the message it's on."""

    def __init__(self):
        super().__init__(timeout=None)

    async def cast(self, interaction, choice):
        v = data()["votes"].get(str(interaction.message.id))
        if not v or v.get("closed"):
            return await interaction.response.send_message("🗳️ This vote is closed.", ephemeral=True)
        if not on_council(interaction.user):
            return await interaction.response.send_message("🏛️ Only the Royal Council votes here.", ephemeral=True)
        v["votes"][str(interaction.user.id)] = choice
        bank.dirty = True
        await interaction.response.edit_message(embed=vote_embed(v))
        await interaction.followup.send(f"🤫 Your vote: **{'✅ keep' if choice == 'keep' else '❌ remove'}**. "
                                        "Nobody else can see it. Click again to change it.", ephemeral=True)
        cog = interaction.client.get_cog("Council")
        if cog and len(v["votes"]) >= len(council_members(interaction.guild)):
            await cog.close_vote(interaction.message.id)

    @discord.ui.button(label="Keep", emoji="✅", style=discord.ButtonStyle.green, custom_id="council:keep")
    async def keep(self, interaction, button):
        await self.cast(interaction, "keep")

    @discord.ui.button(label="Remove", emoji="❌", style=discord.ButtonStyle.red, custom_id="council:remove")
    async def remove(self, interaction, button):
        await self.cast(interaction, "remove")

    async def king_decides(self, interaction, result):
        if not is_king(interaction.user):
            return await interaction.response.send_message("👑 Only the King can overrule the council.", ephemeral=True)
        v = data()["votes"].get(str(interaction.message.id))
        if not v or v.get("closed"):
            return await interaction.response.send_message("🗳️ This vote is already closed.", ephemeral=True)
        await interaction.response.send_message(f"👑 Done: **{'accepted' if result == 'keep' else 'rejected'}**.", ephemeral=True)
        cog = interaction.client.get_cog("Council")
        if cog:
            await cog.close_vote(interaction.message.id, king=result)

    @discord.ui.button(label="Accept", emoji="👑", style=discord.ButtonStyle.secondary, custom_id="council:king_keep", row=1)
    async def king_keep(self, interaction, button):
        await self.king_decides(interaction, "keep")

    @discord.ui.button(label="Reject", emoji="👑", style=discord.ButtonStyle.secondary, custom_id="council:king_remove", row=1)
    async def king_remove(self, interaction, button):
        await self.king_decides(interaction, "remove")


class Sweep(discord.ui.View):
    """The first big list of inactive people: the King decides."""

    def __init__(self):
        super().__init__(timeout=None)

    async def interaction_check(self, interaction):
        if not is_king(interaction.user):
            await interaction.response.send_message("👑 Only the King decides this one.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Remove them", emoji="🧹", style=discord.ButtonStyle.red, custom_id="council:sweep")
    async def sweep(self, interaction, button):
        ids = data()["sweeps"].pop(str(interaction.message.id), None)
        if ids is None:
            return await interaction.response.send_message("🧹 Already done.", ephemeral=True)
        await interaction.response.edit_message(content="🧹 Removing...", view=None)
        removed = []
        for uid in ids:
            member = interaction.guild.get_member(int(uid))
            if member and not exempt(member) and days_quiet(member) >= S("INACTIVE_DAYS", 14):
                if await kick_quiet(member):
                    removed.append(member.display_name)
        bank.dirty = True
        await interaction.message.edit(content=f"🧹 Removed **{len(removed)}** inactive people: "
                                               f"{', '.join(removed) or 'nobody'}", embed=None)

    @discord.ui.button(label="Not now", style=discord.ButtonStyle.secondary, custom_id="council:spare")
    async def spare(self, interaction, button):
        ids = data()["sweeps"].pop(str(interaction.message.id), None) or []
        for uid in ids:
            seen(interaction.guild_id, uid)  # (a fresh 2 weeks for everyone on the list)
        await interaction.response.edit_message(
            content=f"🕊️ Spared **{len(ids)}** people. Their 2 weeks start again today.", embed=None, view=None)


async def kick_quiet(member):
    try:
        await member.send(f"👋 Hey {member.display_name}, you've been inactive in **{member.guild.name}** for "
                          f"{S('INACTIVE_DAYS', 14)} days, so you've been removed. No hard feelings, you're welcome "
                          f"back anytime with a new invite! 💛")
    except discord.HTTPException:
        pass
    try:
        await member.kick(reason=f"Inactive for {S('INACTIVE_DAYS', 14)}+ days")
        data()["warned"].get(str(member.guild.id), {}).pop(str(member.id), None)
        return True
    except discord.HTTPException:
        from .kingdom import report
        await report(member.guild, f"⚠️ I couldn't remove **{member.display_name}** (inactive): give me **Kick Members** "
                                   "and put my role above theirs.")
        return False


class Council(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.bot.add_view(CouncilVote())
        self.bot.add_view(Sweep())
        self.ticker.start()
        self.janitor.start()

    async def cog_unload(self):
        self.ticker.cancel()
        self.janitor.cancel()

    # ---------- activity tracking ----------
    @commands.Cog.listener()
    async def on_message(self, message):
        if message.guild and not message.author.bot:
            seen(message.guild.id, message.author.id)

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        if after.channel and not member.bot:
            seen(member.guild.id, member.id)

    @commands.Cog.listener()
    async def on_interaction(self, interaction):
        if interaction.guild and not interaction.user.bot:
            seen(interaction.guild.id, interaction.user.id)

    # ---------- new members ----------
    @commands.Cog.listener()
    async def on_member_join(self, member):
        if member.bot or not S("COUNCIL_VOTES", True) or not feature_on(member.guild.id, "council"):
            return
        from .apply import gate_on
        if gate_on(member.guild):
            return  # (with the application gate on, the vote happens when they apply, not when they join)
        channel = council_channel(member.guild)
        if not channel:
            return
        v = {"member": member.id, "name": member.display_name, "guild": member.guild.id,
             "created": int(member.created_at.timestamp()), "until": time.time() + S("COUNCIL_VOTE_HOURS", 24) * 3600,
             "votes": {}, "channel": channel.id}
        try:
            role = council_role(member.guild)
            msg = await channel.send(content=role.mention if role else None, embed=vote_embed(v), view=CouncilVote(),
                                     allowed_mentions=discord.AllowedMentions(roles=True))
        except discord.HTTPException:
            return
        data()["votes"][str(msg.id)] = v
        bank.dirty = True

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        for mid, v in list(data()["votes"].items()):
            if v["member"] == member.id and not v.get("closed"):
                await self.close_vote(int(mid), left=True)

    async def close_vote(self, message_id, left=False, king=None):
        v = data()["votes"].get(str(message_id))
        if not v or v.get("closed"):
            return
        guild = self.bot.get_guild(v["guild"])
        keep = sum(1 for x in v["votes"].values() if x == "keep")
        remove = sum(1 for x in v["votes"].values() if x == "remove")
        if left:
            result = "left"
        elif king:
            result = king  # (👑 the King overruled the vote)
            v["king"] = True
        elif keep != remove:
            result = "keep" if keep > remove else "remove"
        else:  # tie (or nobody voted): the King's vote decides, else they stay
            king_vote = v["votes"].get(str(guild.owner_id)) if guild else None
            result = king_vote or "keep"
        v["closed"] = result
        bank.dirty = True
        channel = guild.get_channel(v["channel"]) if guild else None
        if channel:
            try:
                msg = await channel.fetch_message(int(message_id))
                await msg.edit(embed=vote_embed(v, result), view=None)
            except discord.HTTPException:
                pass
        if result == "keep" and guild and v.get("answers"):
            from .apply import let_in
            await let_in(guild, v["member"], self.bot)
        if result == "remove" and guild:
            member = guild.get_member(v["member"])
            if member:
                try:
                    await member.send(f"👋 Thanks for stopping by **{guild.name}**, but the {'King' if v.get('king') else 'council'} decided it's not "
                                      "the right fit this time. Take care! 💛")
                except discord.HTTPException:
                    pass
                try:
                    await member.kick(reason="Royal Council vote")
                except discord.HTTPException:
                    from .kingdom import report
                    text = (f"🔒 **{member.display_name}** was rejected. I can't kick people, so they stay locked in #apply "
                            f"(they can't see or do anything). Remove them yourself if you like." if v.get("answers") else
                            f"⚠️ I couldn't remove **{member.display_name}**: give me **Kick Members** and put my role above theirs.")
                    if not await report(guild, text) and channel:
                        await channel.send(text)

    @tasks.loop(minutes=5)
    async def ticker(self):
        now = time.time()
        for mid, v in list(data()["votes"].items()):
            if not v.get("closed") and now >= v["until"]:
                await self.close_vote(int(mid))
            elif v.get("closed") and now - v["until"] > 30 * DAY:
                data()["votes"].pop(mid)  # (forget old votes)

    @ticker.before_loop
    async def before_ticker(self):
        await self.bot.wait_until_ready()

    # ---------- 🧹 inactivity ----------
    async def first_scan(self, guild):
        """Reads the last INACTIVE_DAYS days of chat once, so the rule counts from before today."""
        since = datetime.now(timezone.utc) - timedelta(days=S("INACTIVE_DAYS", 14))
        blind = []
        places = list(guild.text_channels) + list(guild.voice_channels) + list(getattr(guild, "threads", []))
        for forum in getattr(guild, "forums", []):
            places += list(forum.threads)
        for ch in places:
            perms = ch.permissions_for(guild.me)
            if not (perms.view_channel and perms.read_message_history):
                if not isinstance(ch, discord.Thread):
                    blind.append(ch.name)
                continue
            try:
                async for msg in ch.history(after=since, limit=S("INACTIVE_SCAN_LIMIT", 3000), oldest_first=False):
                    if not msg.author.bot:
                        seen(guild.id, msg.author.id, msg.created_at.timestamp())
            except discord.HTTPException:
                blind.append(ch.name)
                continue
            await asyncio.sleep(0.3)
        # people who used Gester lately (daily, games...) were around too
        for uid, u in bank.data.get("users", {}).items():
            for key in ("last_daily", "last_weekly", "last_rob"):
                if u.get(key) and time.time() - u[key] < S("INACTIVE_DAYS", 14) * DAY:
                    seen(guild.id, uid, u[key])
        for vc in guild.voice_channels:
            for m in vc.members:
                seen(guild.id, m.id)
        data()["scanned"][str(guild.id)] = time.time()
        bank.dirty = True
        quiet = [m for m in guild.members if not exempt(m) and days_quiet(m) >= S("INACTIVE_DAYS", 14)]
        channel = council_channel(guild)
        if quiet and channel:
            names = "\n".join(f"• {m.display_name}" for m in quiet[:40])
            if blind:
                names += (f"\n\n⚠️ **I can't read {len(blind)} channel(s):** " + ", ".join(f"#{n}" for n in blind[:15])
                          + "\nAnyone who chats there looks inactive to me. Give my role **View Channel + Read Message "
                            "History** there, then `/king inactive rescan:True`.")
            e = discord.Embed(title=f"🧹 {len(quiet)} {'person hasn' if len(quiet) == 1 else 'people haven'}'t chatted in {S('INACTIVE_DAYS', 14)} days",
                              color=GOLD, description=names + (f"\n...and {len(quiet) - 40} more" if len(quiet) > 40 else "")
                              + "\n\n-# From the last 2 weeks of chat + who's in voice right now. Discord doesn't keep a "
                                "record of past voice chats, so if someone here only hangs out in voice, `/king safe @them` "
                                "first. Then click.")
            if S("INACTIVE_AUTO_KICK", False):
                msg = await channel.send(embed=e, view=Sweep())
                data()["sweeps"][str(msg.id)] = [str(m.id) for m in quiet]
            else:
                e.description = e.description.replace("Then click.", "Remove anyone you choose yourself (right-click → Kick).")
                await channel.send(embed=e)
                data()["digest"] = {str(guild.id): time.time()}
            bank.dirty = True
        return quiet

    @tasks.loop(hours=1)
    async def janitor(self):
        if not S("INACTIVE_RULE", True):
            return
        for guild in self.bot.guilds:
            if not feature_on(guild.id, "inactive"):
                continue
            if str(guild.id) not in data()["scanned"]:
                if council_channel(guild):  # (waits for the council channel: the first list goes there)
                    await self.first_scan(guild)
                continue
            if not S("INACTIVE_AUTO_KICK", False):
                await self.digest(guild)  # (list only: the King decides)
                continue
            pending = {u for ids in data()["sweeps"].values() for u in ids}
            warned = data()["warned"].setdefault(str(guild.id), {})
            for m in guild.members:
                if exempt(m) or str(m.id) in pending:
                    continue
                quiet = days_quiet(m)
                if quiet >= S("INACTIVE_DAYS", 14) and time.time() - warned.get(str(m.id), time.time()) >= 2 * DAY:
                    if await kick_quiet(m):
                        ch = council_channel(guild)
                        if ch:
                            await ch.send(f"🧹 Removed **{m.display_name}** (inactive {int(quiet)} days).")
                elif quiet >= S("INACTIVE_WARN_DAYS", 10) and str(m.id) not in warned:
                    warned[str(m.id)] = time.time()
                    bank.dirty = True
                    left = max(2, int(S("INACTIVE_DAYS", 14) - quiet))
                    try:
                        await m.send(f"👋 Hey {m.display_name}! We miss you in **{guild.name}** 🥺 You haven't been "
                                     f"around in {int(quiet)} days. Say hi in any channel or hop in voice, otherwise "
                                     f"you'll be removed in about {left} days.")
                    except discord.HTTPException:
                        pass

    async def digest(self, guild):
        """Once a day: the list of people quiet for INACTIVE_DAYS+, in the council channel. Nobody gets kicked or DM'd."""
        last = data().setdefault("digest", {})
        if time.time() - last.get(str(guild.id), 0) < S("INACTIVE_LIST_EVERY_HOURS", 24) * 3600:
            return
        channel = council_channel(guild)
        if not channel:
            return
        last[str(guild.id)] = time.time()
        bank.dirty = True
        quiet = sorted(((days_quiet(m), m) for m in guild.members if not exempt(m)), key=lambda x: -x[0])
        quiet = [(d, m) for d, m in quiet if d >= S("INACTIVE_DAYS", 14)]
        if not quiet:
            return
        lines = [f"• **{m.display_name}**: {'never seen' if d > 60 else f'{int(d)} days'}" for d, m in quiet[:40]]
        try:
            await channel.send(embed=discord.Embed(
                title=f"🧹 Inactive for {S('INACTIVE_DAYS', 14)}+ days ({len(quiet)})", color=GOLD,
                description="\n".join(lines) + (f"\n...and {len(quiet) - 40} more" if len(quiet) > 40 else "")
                + "\n\n-# Nobody gets removed automatically: right-click → Kick anyone you choose. "
                  "Protect someone from this list: `/king safe`."), allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException:
            pass

    @janitor.before_loop
    async def before_janitor(self):
        await self.bot.wait_until_ready()
        await asyncio.sleep(30)


async def setup(bot):
    await bot.add_cog(Council(bot))
