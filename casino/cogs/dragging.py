"""🖱️ Drag-to-act: the Kidnapper drags someone into the hideout = a kidnapping; the Sheriff drags someone into the
jail = an arrest. Same rules and cooldowns as /kidnap and /arrest (no run/fight scene for drags).

Discord doesn't say who dragged someone, so Gester checks the audit log (needs "View Audit Log").
A drag that isn't allowed (wrong person, cooldown, shield...) gets undone: the victim is moved back.
Switch: DRAG_TO_ACT in settings.py.
"""
import asyncio
import time
from datetime import datetime, timezone

import discord
from discord.ext import commands

from .. import config
from ..bank import bank

S = lambda name, default: getattr(config, name, default)  # noqa: E731


async def who_dragged(guild, channel):
    """The person who just moved someone into this channel (from the audit log), or None."""
    await asyncio.sleep(1.5)  # (the audit log is a moment behind)
    try:
        async for entry in guild.audit_logs(limit=6, action=discord.AuditLogAction.member_move):
            age = (datetime.now(timezone.utc) - entry.created_at).total_seconds()
            if getattr(entry.extra, "channel", None) and entry.extra.channel.id == channel.id and age < 120:
                return entry.user
    except discord.HTTPException:
        from .kingdom import report
        await report(guild, "⚠️ I can't read the audit log, so drag-to-kidnap/arrest doesn't work. Give me **View Audit Log**.")
    return None


class Dragging(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self._recent = {}  # victim id -> time handled (one drag = one action)

    def news_channel(self, guild, area):
        from .kingdom import area_channel
        ch = area_channel(guild, area)
        if ch:
            return ch
        ids = sorted(bank.channels(guild.id))
        return guild.get_channel(ids[0]) if ids else None

    async def undo(self, member, back_to, text, guild, area):
        try:
            await member.move_to(back_to, reason="That drag wasn't allowed")
        except discord.HTTPException:
            pass
        ch = self.news_channel(guild, area)
        if ch and text:
            try:
                await ch.send(text, allowed_mentions=discord.AllowedMentions.none(), delete_after=60)
            except discord.HTTPException:
                pass

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        if not S("DRAG_TO_ACT", True) or member.bot or not before.channel or not after.channel \
                or before.channel == after.channel:
            return
        if time.time() - self._recent.get(member.id, 0) < 10:
            return
        guild = member.guild
        kidnap, sheriff = self.bot.get_cog("Kidnap"), self.bot.get_cog("Sheriff")
        from .kidnap import data as kidnap_data, held
        from .sheriff import data as sheriff_data, jailed
        hideout = guild.get_channel(kidnap_data()["hideout"].get(str(guild.id), 0))
        cell = guild.get_channel(sheriff_data()["county"].get(str(guild.id), 0))
        if after.channel not in (hideout, cell) or held(member.id) or jailed(member.id):
            return  # (not a drag into the hideout / jail, or they're already locked up and Gester is moving them)
        mover = await who_dragged(guild, after.channel)
        if mover is None or mover.id == guild.me.id or mover.id == member.id:
            return  # (walked in by themselves, or it was Gester)
        mover = guild.get_member(mover.id) or mover
        self._recent[member.id] = time.time()
        from .kingdom import is_on

        if after.channel == hideout and kidnap and is_on(guild.id, "kidnap"):
            why = kidnap.problem(mover, member, guild)
            if why:
                return await self.undo(member, before.channel, f"🚐 {mover.display_name} tried to drag {member.display_name} "
                                                               f"into the van... {why}", guild, "hideout")
            from .items import take_item
            cost = S("KIDNAP_VAN_COST", 200)
            bank.take(mover.id, cost)
            kidnap_data()["cooldown"][str(mover.id)] = time.time()
            bank.dirty = True
            ch = self.news_channel(guild, "hideout") or after.channel  # (voice channels have a text chat too)
            if take_item(member.id, "smoke"):
                return await self.undo(member, before.channel, f"🚐 {mover.display_name} grabbed {member.display_name}... "
                                                               f"💨 **SMOKE BOMB!** They're gone. The van rental is wasted. 🤡",
                                       guild, "hideout")
            text = await kidnap.take(mover, member, ch)
            rec = kidnap_data()["held"].get(str(member.id))
            if rec:
                rec["from"] = before.channel.id  # (when they're freed: back where they were)
                bank.dirty = True
            if ch and text:
                await ch.send(f"🚐 **{mover.mention} dragged {member.mention} into {after.channel.name}!**\n{text}",
                              allowed_mentions=discord.AllowedMentions(users=[member]))
            return

        if after.channel == cell and sheriff and is_on(guild.id, "sheriff"):
            why = sheriff.problem(mover, member, guild)
            if why:
                return await self.undo(member, before.channel, f"👮 {mover.display_name} tried to drag {member.display_name} "
                                                               f"into jail... {why}", guild, "jail")
            ch = self.news_channel(guild, "jail") or after.channel

            async def say(content=None, **kwargs):
                if ch:
                    return await ch.send(content=content, **kwargs)
            went = await sheriff.book(guild, mover, member, ch.id if ch else None, say)
            if went:
                rec = sheriff_data()["jail"].get(str(member.id))
                if rec:
                    rec["from"] = before.channel.id  # (out of jail = back where they were)
                    bank.dirty = True
            else:  # innocent: let them out again
                try:
                    await member.move_to(before.channel, reason="False arrest")
                except discord.HTTPException:
                    pass


async def setup(bot):
    await bot.add_cog(Dragging(bot))
