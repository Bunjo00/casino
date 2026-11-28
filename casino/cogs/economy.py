"""💰 Wallet, daily/weekly, giving, leaderboards, profile, the role shop, the games menu and admin tools."""
import random

import discord
from discord import app_commands
from discord.ext import commands

from .. import config
from .items import ITEMS, price as item_price
from ..bank import bank
from .kidnap import held_message
from ..ui import GOLD, GREEN, PURPLE, coins, oops

GAMES = """**🎰 Casino**
`/blackjack` 🃏 beat the dealer · `/slots` 🎰 spin the machine · `/spin` 🎡 roulette wheel
`/coinflip` 🪙 heads or tails · `/duel` ⚔️ 1v1 a friend · `/highlow` 🃏 higher or lower streak
`/crash` 📈 cash out before it explodes · `/mines` 💣 gems or bombs · `/scratch` 🎟️ scratch cards
**🪓 Guillotine**
`/roulette` 50/50 trial, survive for coins · `/execute` (mods) · `/pardon` (mods) · `/graveyard`
**🎲 Role Roller**
`/reroll` random role name + color · `/ratings` best & worst names · `/cooldown` (admins)
**🧊 Icebreakers**
`/question` random question, would you rather or this or that · `/icebreaker setup` (admins)
**🏦 Loans**
`/loan take` borrow from the bank · `/loan pay` · `/loan status` · `/lend` lend to a friend · `/repay` · `/forgive`
**👑 Kingdom**
`/treasury` the royal vault · `/tax` & `/taxday` (Tax Collector only) · `/king` (the King only)
`/kidnap` (Kidnapper only) · `/ransom` · `/rescue` · `/hostages`
**🎉 Party**
`/truthordare` · `/wouldyourather` · `/rob` 🦹 steal coins · `/steal` 🦹 steal a role (might backfire)
**💰 Money**
`/balance` · `/daily` · `/weekly` · `/give` · `/leaderboard` · `/profile` · `/shop` · `/buy` · `/locked` 🔒
-# Bets: type a number, `5k`, `half` or `all`"""


def shop_role(guild, item):
    return discord.utils.get(guild.roles, name=item["name"])


class Economy(commands.Cog):
    @app_commands.command(name="games", description="🎮 Everything you can play")
    async def games(self, interaction: discord.Interaction):
        embed = discord.Embed(title="🎮 The Casino", description=GAMES, color=PURPLE)
        embed.set_footer(text=f"Your balance: {bank.balance(interaction.user.id):,} coins")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="balance", description="💰 Check your coins")
    @app_commands.describe(user="Check someone else's wallet")
    async def balance(self, interaction: discord.Interaction, user: discord.Member = None):
        user = user or interaction.user
        rank = bank.rank(user.id)
        embed = discord.Embed(title=f"💰 {user.display_name}'s wallet", description=f"## {coins(bank.balance(user.id))}", color=GOLD)
        if rank:
            embed.set_footer(text=f"#{rank} richest")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="daily", description="🎁 Free coins every day (bigger with a streak)")
    async def daily(self, interaction: discord.Interaction):
        if held_message(interaction.user.id):
            return await oops(interaction, held_message(interaction.user.id))
        left, amount, streak = bank.claim(interaction.user.id, "daily")
        if left:
            h, m = divmod(left // 60, 60)
            return await oops(interaction, f"⏰ Come back in **{h}h {m}m**. Your streak: 🔥 {streak}")
        bonus = f"\n🔥 **{streak}-day streak!**" + (" (max bonus)" if streak >= 7 else " Come back tomorrow for more.") if streak > 1 else \
            "\n🔥 Claim every day to build a streak bonus!"
        await interaction.response.send_message(
            f"🎁 You claimed {coins(amount)}! Balance: {coins(bank.balance(interaction.user.id))}{bonus}")

    @app_commands.command(name="weekly", description="📦 A big pile of free coins every week")
    async def weekly(self, interaction: discord.Interaction):
        if held_message(interaction.user.id):
            return await oops(interaction, held_message(interaction.user.id))
        left, amount, _ = bank.claim(interaction.user.id, "weekly")
        if left:
            d, rest = divmod(left, 86400)
            return await oops(interaction, f"⏰ Next weekly in **{d}d {rest // 3600}h**.")
        await interaction.response.send_message(f"📦 Weekly crate opened: {coins(amount)}! Balance: {coins(bank.balance(interaction.user.id))}")

    @app_commands.command(name="give", description="🤝 Give coins to someone")
    async def give(self, interaction: discord.Interaction, user: discord.Member, amount: app_commands.Range[int, 1]):
        from .botplayer import allowed as bot_player
        if (user.bot and not bot_player(user)) or user.id == interaction.user.id:
            return await oops(interaction, "🤨 You can't give coins to that user.")
        if held_message(interaction.user.id):
            return await oops(interaction, held_message(interaction.user.id))
        if not bank.take(interaction.user.id, amount):
            return await oops(interaction, "💸 You don't have that many coins.")
        bank.add(user.id, amount)
        from . import badges
        badges.count(interaction.user.id, "given", amount)
        badges.check_balance(user.id)
        await interaction.response.send_message(f"🤝 {interaction.user.mention} gave {coins(amount)} to {user.mention}!")

    @app_commands.command(name="leaderboard", description="🏆 The top players")
    @app_commands.describe(by="What to rank by")
    @app_commands.choices(by=[app_commands.Choice(name="💰 Richest", value="balance"),
                              app_commands.Choice(name="🏅 Most wins", value="wins"),
                              app_commands.Choice(name="💥 Biggest single win", value="biggest"),
                              app_commands.Choice(name="📈 Total won", value="won")])
    async def leaderboard(self, interaction: discord.Interaction, by: app_commands.Choice[str] = None):
        key = by.value if by else "balance"
        rows = [r for r in bank.top(key) if r[1].get(key, 0) > 0]
        if not rows:
            return await interaction.response.send_message("Nobody's on the board yet! `/games` to start.")
        medals = ["🥇", "🥈", "🥉"]
        show = (lambda v: coins(v)) if key != "wins" else (lambda v: f"{v:,} wins")
        lines = [f"{medals[i] if i < 3 else f'`#{i + 1}`'} <@{uid}>: {show(u[key])}" for i, (uid, u) in enumerate(rows)]
        title = {"balance": "💰 Richest players", "wins": "🏅 Most wins", "biggest": "💥 Biggest wins", "won": "📈 Total won"}[key]
        await interaction.response.send_message(embed=discord.Embed(title=title, description="\n".join(lines), color=GOLD),
                                                allowed_mentions=discord.AllowedMentions.none())

    @app_commands.command(name="profile", description="🪪 Your casino stats")
    @app_commands.describe(user="See someone else's profile")
    async def profile(self, interaction: discord.Interaction, user: discord.Member = None):
        user = user or interaction.user
        u = bank.user(user.id)
        grave = bank.data["graveyard"].get(str(interaction.guild_id), {}).get(str(user.id), {})
        winrate = f"{u['wins'] / u['games'] * 100:.0f}%" if u["games"] else "-"
        net = u["won"] - u["lost"]
        roles = [item["name"] for item in config.SHOP if any(r.name == item["name"] for r in getattr(user, "roles", []))]
        embed = discord.Embed(title=f"🪪 {user.display_name}", color=user.color if user.color.value else PURPLE)
        embed.set_thumbnail(url=user.display_avatar.url)
        embed.add_field(name="💰 Balance", value=f"{coins(u['balance'])}\n#{bank.rank(user.id) or '?'} richest")
        embed.add_field(name="🎮 Games", value=f"{u['games']:,} played\n{u['wins']:,} won ({winrate})")
        embed.add_field(name="📈 Profit", value=f"{'+' if net >= 0 else ''}{net:,}\nbest win {u['biggest']:,}")
        embed.add_field(name="🔥 Daily streak", value=str(u["streak"]))
        loans = bank.data.get("loans", {})
        owes = loans.get("bank", {}).get(str(user.id), {}).get("owed", 0) + sum(
            l["owed"] for l in loans.get("friends", []) if l["borrower"] == user.id)
        if owes:
            embed.add_field(name="🧾 Debt", value=coins(owes))
        embed.add_field(name="🪓 Guillotine", value=f"☠️ {grave.get('deaths', 0)} · 🍀 {grave.get('survivals', 0)}")
        from .badges import summary
        embed.add_field(name="🏅 Badges", value=summary(user.id, own=False) + " · `/badges`", inline=False)
        embed.add_field(name="🎖️ Roles", value="\n".join(roles) or "none yet, `/shop`", inline=False)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="shop", description="🛒 Items and special roles you can buy")
    async def shop(self, interaction: discord.Interaction):
        from .items import ITEMS, label, price
        owned = {r.name for r in getattr(interaction.user, "roles", [])}
        embed = discord.Embed(title="🛒 The Shop", color=PURPLE,
                              description=f"Your balance: {coins(bank.balance(interaction.user.id))} · buy with `/buy`")
        embed.add_field(name="🎒 Items", inline=False, value="\n".join(
            f"{label(k)} · **{coins(price(k))}**\n-# {ITEMS[k][3]}" for k in ITEMS))
        if config.SHOP:
            embed.add_field(name="🎖️ Roles", inline=False, value="\n".join(
                f"{item['name']} · " + ("✅ owned" if item["name"] in owned else f"**{coins(item['price'])}**")
                for item in config.SHOP))
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="buy", description="🛍️ Buy an item or a special role")
    @app_commands.describe(thing="What you want")
    @app_commands.choices(thing=[app_commands.Choice(name=f"{v[0]} {v[1]} · {item_price(k):,} coins", value=f"item:{k}")
                                 for k, v in ITEMS.items()] +
                          [app_commands.Choice(name=f"{item['name']} · {item['price']:,} coins", value=f"role:{i}")
                           for i, item in enumerate(config.SHOP[:19])])
    async def buy(self, interaction: discord.Interaction, thing: app_commands.Choice[str]):
        if interaction.guild is None:
            return await oops(interaction, "Use this in a server!")
        kind, _, key = thing.value.partition(":")
        if kind == "item":
            from .items import buy_item
            return await buy_item(interaction, key)
        item, member, guild = config.SHOP[int(key)], interaction.user, interaction.guild
        existing = shop_role(guild, item)
        if existing and existing in member.roles:
            return await oops(interaction, "😎 You already own that role!")
        if bank.balance(member.id) < item["price"]:
            need = item["price"] - bank.balance(member.id)
            return await oops(interaction, f"💸 You need {coins(need)} more for **{item['name']}**. Hit the tables!")
        if existing and existing >= guild.me.top_role:
            return await oops(interaction, "⚠️ That role is above mine. An admin needs to drag my role **above** the shop roles.")
        try:
            if existing is None:
                existing = await guild.create_role(name=item["name"], colour=discord.Colour(item["color"]), hoist=True,
                                                   reason="Casino shop role")
            await member.add_roles(existing, reason="Bought in the casino shop")
        except discord.Forbidden:
            return await oops(interaction, "⚠️ I can't give roles. An admin needs to give me **Manage Roles** and drag my role "
                                           "**above** the shop roles.")
        bank.take(member.id, item["price"])
        await interaction.response.send_message(f"🎉 {member.mention} bought **{item['name']}**! Left: {coins(bank.balance(member.id))}")

    # ---------- admin ----------
    casino = app_commands.Group(name="casino", description="⚙️ Casino settings (admins)",
                                default_permissions=discord.Permissions(manage_guild=True), guild_only=True)

    @casino.command(name="channel", description="Choose where games can be played")
    @app_commands.describe(action="add = games work here too · remove · list · everywhere")
    @app_commands.choices(action=[app_commands.Choice(name=n, value=n) for n in ("add", "remove", "list", "everywhere")])
    async def channel(self, interaction: discord.Interaction, action: app_commands.Choice[str],
                      channel: discord.TextChannel = None):
        gid, act = interaction.guild_id, action.value
        target = channel or interaction.channel
        if act == "add":
            bank.set_channel(gid, target.id, True)
        elif act == "remove":
            bank.set_channel(gid, target.id, False)
        elif act == "everywhere":
            bank.data["channels"][str(gid)] = []
            bank.dirty = True
        now = bank.channels(gid)
        where = ", ".join(f"<#{c}>" for c in sorted(now)) if now else "**every channel**"
        await interaction.response.send_message(f"🎰 Games now work in: {where}", ephemeral=True)

    @casino.command(name="coins", description="Give or take someone's coins (use a minus number to take)")
    async def admin_coins(self, interaction: discord.Interaction, user: discord.Member, amount: int):
        bank.add(user.id, max(amount, -bank.balance(user.id)))
        await interaction.response.send_message(
            f"🏦 {'Added' if amount >= 0 else 'Took'} {coins(abs(amount))} {'to' if amount >= 0 else 'from'} {user.mention}. "
            f"New balance: {coins(bank.balance(user.id))}", allowed_mentions=discord.AllowedMentions.none())


    @casino.command(name="setcoins", description="Set someone's coins to an exact amount (0 = wipe them)")
    async def admin_setcoins(self, interaction: discord.Interaction, user: discord.Member, amount: app_commands.Range[int, 0]):
        old = bank.balance(user.id)
        bank.add(user.id, amount - old)
        await interaction.response.send_message(
            f"🏦 {user.mention}'s coins: {coins(old)} → **{coins(amount)}**", allowed_mentions=discord.AllowedMentions.none())


    @casino.command(name="giveall", description="👑 Royal handout: give coins to everyone (or only the broke ones)")
    @app_commands.describe(amount="Coins each person gets", who="Everyone, or only people who are broke",
                           message="Your royal words (optional)",
                           from_treasury="Pay it from the Royal Treasury (otherwise the King prints new coins)")
    @app_commands.choices(who=[app_commands.Choice(name="👥 Everyone", value="all"),
                               app_commands.Choice(name="🥺 Only the broke (under 500)", value="broke")])
    async def admin_giveall(self, interaction: discord.Interaction, amount: app_commands.Range[int, 1, 1_000_000],
                            who: app_commands.Choice[str] = None, message: str = None, from_treasury: bool = False):
        broke_only = who is not None and who.value == "broke"
        members = [m for m in interaction.guild.members if not m.bot]
        ids = {m.id for m in members} or {int(u) for u in bank.data["users"]}  # (no member list? use known players)
        lucky = [uid for uid in ids if not broke_only or bank.balance(uid) < 500]
        if not lucky:
            return await oops(interaction, "👑 Nobody is broke, Your Majesty. The peasants are thriving.")
        if from_treasury and not bank.treasury_take(amount * len(lucky)):
            return await oops(interaction, f"🏦 The treasury only has {coins(bank.treasury())}, that handout costs "
                                           f"{coins(amount * len(lucky))}. Tax harder, or leave `from_treasury` off.")
        for uid in lucky:
            bank.add(uid, amount)
        king = interaction.user.mention
        lines = ([f"🥺 {king} looked upon the broke peasants and felt... pity. **{len(lucky)}** of them get **{coins(amount)}** each.",
                  f"🍞 {king} tossed some bread to the poor. **{len(lucky)}** broke souls receive **{coins(amount)}**.",
                  f"👑 {king} saw the beggars outside the castle. **{coins(amount)}** each for **{len(lucky)}** of them. Don't waste it."]
                 if broke_only else
                 [f"👑 By royal decree, {king} throws **{coins(amount)}** to every peasant in the kingdom! (**{len(lucky)}** people)",
                  f"🏰 The royal treasury opens! {king} blesses **{len(lucky)}** subjects with **{coins(amount)}** each.",
                  f"🪙 {king} is feeling generous today. Everyone gets **{coins(amount)}**. Bow, peasants. 🙇"])
        embed = discord.Embed(title="📜 A Royal Decree", description=random.choice(lines), color=GOLD)
        if message:
            embed.add_field(name="The King speaks:", value=f"*\"{message[:500]}\"*", inline=False)
        embed.set_footer(text="Long live the King 👑")
        await interaction.response.send_message(embed=embed, allowed_mentions=discord.AllowedMentions.none())


async def setup(bot):
    await bot.add_cog(Economy())
