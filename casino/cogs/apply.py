"""📝 Gester's own application gate (instead of Discord's "Apply to Join").

New people only see #apply. They press 📝 Apply and answer APPLY_QUESTIONS. The council gets a card in the council
channel with the answers and votes anonymously (the King can 👑 Accept / 👑 Reject right away).
  ✅ let in  -> they get the CITIZEN_ROLE (the whole server unlocks) + a welcome
  ❌ rejected -> a polite DM and a kick (no Kick Members permission? they just stay locked in #apply)
Until then both bots ignore them.

The King: /king apply setup (does everything) · /king apply status · /king apply undo (back to normal).
If Gester was offline when someone joined, it tells the council once it's back.
"""
import asyncio
import time

import discord
from discord.ext import commands, tasks

from .. import config
from ..bank import bank
from ..ui import GOLD, GREEN

S = lambda name, default: getattr(config, name, default)  # noqa: E731
DEFAULT_QUESTIONS = ["How old are you?", "Who invited you (or how did you find us)?", "Why do you want to join?",
                     "Tell us something fun about you"]


def data():
    d = bank.data.setdefault("apply", {})
    d.setdefault("guilds", {})   # guild id -> {"on": bool, "channel": id, "message": id}
    d.setdefault("told", {})     # "guild:user" -> time the council was told about a non-applicant
    return d


def gconf(guild_id):
    return data()["guilds"].setdefault(str(guild_id), {})


def citizen_role(guild):
    return discord.utils.get(guild.roles, name=S("CITIZEN_ROLE", "🏰 Citizen"))


def gate_on(guild):
    from .kingdom import is_on
    return bool(guild and S("APPLY", True) and gconf(guild.id).get("on") and is_on(guild.id, "apply")
                and citizen_role(guild))


def approved(member):
    """True if this person is allowed in (or the gate is off)."""
    guild = getattr(member, "guild", None)
    if not guild or not gate_on(guild) or getattr(member, "bot", False):
        return True
    if member.id == guild.owner_id or getattr(getattr(member, "guild_permissions", None), "administrator", False):
        return True
    return any(r.name == S("CITIZEN_ROLE", "🏰 Citizen") for r in getattr(member, "roles", []))


def pending(guild_id, uid):
    from .council import data as council_data
    return next((v for v in council_data()["votes"].values()
                 if v.get("answers") and v["member"] == uid and v["guild"] == guild_id and not v.get("closed")), None)


async def let_in(guild, uid, bot=None):
    """Approved: the Citizen role, a DM and a welcome (the icebreaker's welcome if it's on)."""
    member = guild.get_member(int(uid))
    role = citizen_role(guild)
    if not member or not role:
        return
    try:
        await member.add_roles(role, reason="Approved by the Royal Council")
    except discord.HTTPException:
        from .kingdom import report
        await report(guild, f"⚠️ I couldn't give **{member.display_name}** the {role.name} role: put my role above it.")
        return
    try:
        await member.send(f"🎉 Welcome to **{guild.name}**! The council said yes, the whole server is open to you now. 🏰")
    except discord.HTTPException:
        pass
    ice = bot.get_cog("Icebreaker") if bot else None
    from .icebreaker import state as ice_state
    if ice and (ice_state()["guilds"].get(str(guild.id)) or {}).get("on"):
        return await ice.welcome(member)  # (the usual welcome + an icebreaker question)
    channel = guild.system_channel or next(
        (guild.get_channel(c) for c in sorted(bank.channels(guild.id)) if guild.get_channel(c)), None)
    if channel:
        try:
            await channel.send(f"🎉 Everyone welcome {member.mention}! The Royal Council let them in. 🏰")
        except discord.HTTPException:
            pass


class ApplyForm(discord.ui.Modal):
    def __init__(self):
        super().__init__(title="📝 Apply to join")
        self.qs = (S("APPLY_QUESTIONS", DEFAULT_QUESTIONS) or DEFAULT_QUESTIONS)[:5]
        self.boxes = []
        for q in self.qs:
            box = discord.ui.TextInput(label=q[:45], style=discord.TextStyle.paragraph if len(q) > 25 else discord.TextStyle.short,
                                       max_length=300, required=True)
            self.boxes.append(box)
            self.add_item(box)

    async def on_submit(self, interaction):
        guild, user = interaction.guild, interaction.user
        if approved(user):
            return await interaction.response.send_message("😄 You're already in!", ephemeral=True)
        if pending(guild.id, user.id):
            return await interaction.response.send_message("⏳ You already applied. The council is voting!", ephemeral=True)
        from .council import CouncilVote, council_channel, council_role, data as council_data, vote_embed
        channel = council_channel(guild)
        if not channel:
            return await interaction.response.send_message("😵 The council channel isn't set up yet. Ask the King!",
                                                           ephemeral=True)
        v = {"member": user.id, "name": user.display_name, "guild": guild.id, "created": int(user.created_at.timestamp()),
             "until": time.time() + S("COUNCIL_VOTE_HOURS", 24) * 3600, "votes": {}, "channel": channel.id,
             "answers": [(q, b.value) for q, b in zip(self.qs, self.boxes)]}
        role = council_role(guild)
        msg = await channel.send(content=role.mention if role else None, embed=vote_embed(v), view=CouncilVote(),
                                 allowed_mentions=discord.AllowedMentions(roles=True))
        council_data()["votes"][str(msg.id)] = v
        bank.dirty = True
        await interaction.response.send_message(
            "✅ **Sent!** The Royal Council is voting on it now. You'll get a DM when they decide (usually within a day).",
            ephemeral=True)


class ApplyButton(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Apply", emoji="📝", style=discord.ButtonStyle.green, custom_id="apply:start")
    async def start(self, interaction, button):
        if approved(interaction.user):
            return await interaction.response.send_message("😄 You're already in!", ephemeral=True)
        if pending(interaction.guild_id, interaction.user.id):
            return await interaction.response.send_message("⏳ You already applied. The council is voting!", ephemeral=True)
        await interaction.response.send_modal(ApplyForm())


def apply_embed(guild):
    return discord.Embed(title=f"📝 Welcome to {guild.name}!", color=GOLD,
                         description="To get in, press **📝 Apply** and answer a few quick questions. "
                                     "The Royal Council will vote, and you'll get a DM with the answer.\n\n"
                                     "-# Button not working? The bot might be restarting: try again in a few minutes.")


async def setup_gate(guild, by):
    """Makes the 🏰 Citizen role, gives it to everyone already here, hides the server from newcomers, makes #apply.
    Returns a report."""
    lines = []
    role = citizen_role(guild)
    if role is None:
        role = await guild.create_role(name=S("CITIZEN_ROLE", "🏰 Citizen"), reason=f"Application gate ({by})")
        lines.append(f"✅ made the **{role.name}** role")
    # everyone already here keeps access (bots too, or they'd go blind)
    given = 0
    for m in list(guild.members):
        if role not in m.roles:
            try:
                await m.add_roles(role, reason="Already a member")
                given += 1
                await asyncio.sleep(0.4)
            except discord.HTTPException:
                pass
    lines.append(f"✅ gave **{role.name}** to {given} people already here")
    # the server: Citizens see it, @everyone doesn't
    everyone = guild.default_role
    try:
        perms = role.permissions
        perms.update(view_channel=True)
        await role.edit(permissions=perms, reason="Citizens see the server")
        perms = everyone.permissions
        gconf(guild.id)["everyone_could_view"] = perms.view_channel
        perms.update(view_channel=False)
        await everyone.edit(permissions=perms, reason="Newcomers only see #apply")
        lines.append("✅ newcomers can't see the server anymore (only #apply)")
    except discord.HTTPException:
        lines.append("❌ couldn't change role permissions: give me **Manage Roles** and put my role at the top")
    # #apply
    name = S("APPLY_CHANNEL_NAME", "📝apply")
    channel = guild.get_channel(gconf(guild.id).get("channel", 0))
    overwrites = {everyone: discord.PermissionOverwrite(view_channel=True, send_messages=False, use_application_commands=False,
                                                        add_reactions=False, read_message_history=True),
                  role: discord.PermissionOverwrite(view_channel=False),
                  guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True)}
    try:
        if channel is None:
            channel = await guild.create_text_channel(name, overwrites=overwrites, position=0, reason="Application gate")
            lines.append(f"✅ made {channel.mention}")
        else:
            await channel.edit(overwrites=overwrites)
        msg = await channel.send(embed=apply_embed(guild), view=ApplyButton())
        try:
            await msg.pin()
        except discord.HTTPException:
            pass
        gconf(guild.id).update(channel=channel.id, message=msg.id, on=True)
    except discord.HTTPException:
        lines.append("❌ couldn't make #apply: give me **Manage Channels**")
    bank.dirty = True
    # channels that still show to everyone (they allow @everyone on purpose)
    leaks = [c.mention for c in guild.channels if c != channel and c.overwrites_for(everyone).view_channel is True]
    if leaks:
        lines.append("⚠️ these channels still let **@everyone** see them, so newcomers can too: " + ", ".join(leaks[:20])
                     + "\n-# fix: open each one → Permissions → @everyone → View Channel: ⬜ (neutral) or ❌")
    from .council import council_channel
    if not council_channel(guild):
        lines.append("⚠️ no council channel yet: go to it and type `/king here area:🏛️ Council`")
    lines.append("\n**Last step (only you can do it):** Server Settings → **Join Settings** → **Invite Only**, and make an invite link.")
    return "\n".join(lines)


async def undo_gate(guild):
    """Back to normal: everyone sees the server again (the Citizen role and #apply stay, harmless)."""
    gconf(guild.id)["on"] = False
    bank.dirty = True
    everyone = guild.default_role
    try:
        perms = everyone.permissions
        perms.update(view_channel=True)
        await everyone.edit(permissions=perms, reason="Application gate off")
        return ("✅ The gate is off: everyone sees the server again. (The 🏰 Citizen role and #apply are still there: "
                "delete them if you like.)\n**Don't forget:** switch Join Settings back to what you had.")
    except discord.HTTPException:
        return "❌ I couldn't change @everyone: give me **Manage Roles**."


class Apply(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        self.bot.add_view(ApplyButton())
        self.catch_up.start()

    async def cog_unload(self):
        self.catch_up.cancel()

    @commands.Cog.listener()
    async def on_member_join(self, member):
        if member.bot and gate_on(member.guild):  # (bots get in by themselves)
            role = citizen_role(member.guild)
            try:
                await member.add_roles(role, reason="Bots don't apply")
            except discord.HTTPException:
                pass

    @tasks.loop(minutes=20)
    async def catch_up(self):
        """Someone's in #apply but never applied (e.g. joined while Gester was off): tell the council once."""
        for guild in self.bot.guilds:
            if not gate_on(guild):
                continue
            from .council import council_channel
            ch = council_channel(guild)
            for m in guild.members:
                key = f"{guild.id}:{m.id}"
                joined = m.joined_at.timestamp() if m.joined_at else 0
                if approved(m) or pending(guild.id, m.id) or key in data()["told"] or time.time() - joined < 3600:
                    continue
                data()["told"][key] = time.time()
                bank.dirty = True
                if ch:
                    try:
                        await ch.send(f"👀 **{m.display_name}** joined <t:{int(joined)}:R> but hasn't applied yet. "
                                      f"(Maybe I was offline.) The King can let them in by giving them the role, or wait.",
                                      allowed_mentions=discord.AllowedMentions.none())
                    except discord.HTTPException:
                        pass

    @catch_up.before_loop
    async def before(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(Apply(bot))
