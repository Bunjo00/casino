"""💰 Wallet, daily/weekly, giving, leaderboards, profile, the shop, /help and admin tools."""
import random

import discord
from discord import app_commands
from discord.ext import commands

from .. import config
from .items import ALL as ALL_ITEMS, ITEMS, price as item_price
from ..bank import bank
from .kidnap import held_message
from ..ui import GOLD, GREEN, PURPLE, coins, oops




class ShopMenu(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=300)
        self.cog = cog
        options = [discord.SelectOption(label=f"{v[1]} · {item_price(k):,} coins", emoji=v[0], value=f"item:{k}",
                                        description=v[3][:100]) for k, v in ITEMS.items()]
        options += [discord.SelectOption(label=f"{item['name']} · {item['price']:,} coins"[:100], value=f"role:{i}")
                    for i, item in enumerate(config.SHOP[:25 - len(options)])]
        pick = discord.ui.Select(placeholder="🛍️ Buy something...", options=options)
        pick.callback = self.bought
        self.add_item(pick)
        self.pick = pick

    async def bought(self, interaction):
        await self.cog.buy(interaction, self.pick.values[0])


def shop_role(guild, item):
    return discord.utils.get(guild.roles, name=item["name"])


class Economy(commands.Cog):
    @app_commands.command(name="help", description="❓ Everything Gester can do, in one menu")
    async def help(self, interaction: discord.Interaction):
        from .helpmenu import HelpMenu, page
        await interaction.response.send_message(embed=page("start", interaction.user), view=HelpMenu(interaction.user),
                                                ephemeral=True)

    @app_commands.command(name="balance", description="💰 Check your coins")
    @app_commands.describe(user="Check someone else's wallet")
    async def balance(self, interaction: discord.Interaction, user: discord.Member = None):
        user = user or interaction.user
        rank = bank.rank(user.id)
        embed = discord.Embed(title=f"💰 {user.display_name}'s wallet", description=f"## {coins(bank.balance(user.id))}", color=GOLD)
        if rank:
            embed.set_footer(text=f"#{rank} richest")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="daily", description="🎁 Free coins (daily + the weekly crate when it's ready)")
    async def daily(self, interaction: discord.Interaction):
        uid = interaction.user.id
        if held_message(uid):
            return await oops(interaction, held_message(uid))
        left, amount, streak = bank.claim(uid, "daily")
        wleft, wamount, _ = bank.claim(uid, "weekly")
        if left and wleft:
            h, m = divmod(left // 60, 60)
            d, rest = divmod(wleft, 86400)
            return await oops(interaction, f"⏰ Daily in **{h}h {m}m** (streak 🔥 {streak}) · 📦 weekly crate in **{d}d {rest // 3600}h**")
        lines = []
        if not left:
            lines.append(f"🎁 Daily: **{coins(amount)}**" + (f" · 🔥 {streak}-day streak!" if streak > 1 else ""))
        else:
            h, m = divmod(left // 60, 60)
            lines.append(f"⏰ Daily already claimed (back in {h}h {m}m)")
        if not wleft:
            lines.append(f"📦 Weekly crate: **{coins(wamount)}**!")
        from . import badges
        badges.check_balance(uid)
        await interaction.response.send_message("\n".join(lines) + f"\n-# Balance: {coins(bank.balance(uid))}")

    @app_commands.command(name="give", description="🤝 Give coins or an item to someone")
    @app_commands.describe(user="Who gets it", coins_="How many coins", item="Or an item from your bag")
    @app_commands.rename(coins_="coins")
    @app_commands.choices(item=[app_commands.Choice(name=f"{v[0]} {v[1]}", value=k) for k, v in ALL_ITEMS.items()])
    async def give(self, interaction: discord.Interaction, user: discord.Member,
                   coins_: app_commands.Range[int, 1] = None, item: app_commands.Choice[str] = None):
        from .botplayer import allowed as bot_player
        uid = interaction.user.id
        if (user.bot and not bot_player(user)) or user.id == uid:
            return await oops(interaction, "🤨 You can't give that to them.")
        if held_message(uid):
            return await oops(interaction, held_message(uid))
        if not coins_ and not item:
            return await oops(interaction, "🤨 Give what? Fill in `coins` or `item`.")
        lines = []
        if item:
            from .items import give_item, label, take_item
            if not take_item(uid, item.value):
                return await oops(interaction, f"🎒 You don't have a {label(item.value)}.")
            give_item(user.id, item.value)
            lines.append(f"a **{label(item.value)}**")
        if coins_:
            if not bank.take(uid, coins_):
                if item:  # (give the item back)
                    from .items import give_item, take_item
                    take_item(user.id, item.value)
                    give_item(uid, item.value)
                return await oops(interaction, "💸 You don't have that many coins.")
            bank.add(user.id, coins_)
            from . import badges
            badges.count(uid, "given", coins_)
            badges.check_balance(user.id)
            lines.append(coins(coins_))
        await interaction.response.send_message(f"🤝 {interaction.user.mention} gave {' and '.join(lines)} to {user.mention}!")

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
            return await interaction.response.send_message("Nobody's on the board yet! `/help` to start.")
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

    @app_commands.command(name="shop", description="🛒 Items and special roles (buy from the menu)")
    async def shop(self, interaction: discord.Interaction):
        from .items import ITEMS, label, price
        owned = {r.name for r in getattr(interaction.user, "roles", [])}
        embed = discord.Embed(title="🛒 The Shop", color=PURPLE,
                              description=f"Your balance: {coins(bank.balance(interaction.user.id))} · pick something below 👇")
        embed.add_field(name="🎒 Items", inline=False, value="\n".join(
            f"{label(k)} · **{coins(price(k))}**\n-# {ITEMS[k][3]}" for k in ITEMS))
        if config.SHOP:
            embed.add_field(name="🎖️ Roles", inline=False, value="\n".join(
                f"{item['name']} · " + ("✅ owned" if item["name"] in owned else f"**{coins(item['price'])}**")
                for item in config.SHOP))
        await interaction.response.send_message(embed=embed, view=ShopMenu(self))

    async def buy(self, interaction, value):
        """value = "item:shield" or "role:3" (from the /shop dropdown)."""
        if interaction.guild is None:
            return await oops(interaction, "Use this in a server!")
        if held_message(interaction.user.id):
            return await oops(interaction, held_message(interaction.user.id))
        kind, _, key = value.partition(":")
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
