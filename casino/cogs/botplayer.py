"""🤖 Bot players: lets Gremlin (or another of your bots) play the casino with his own wallet.

Bots can't use slash commands or click buttons, so they @mention the casino instead:
    @Gester play coinflip 50 heads     @Gester play slots 25      @Gester play spin 40 red
    @Gester play blackjack 100         @Gester hit / stand / double
    @Gester balance                    @Gester daily
    @Gester give @someone 50           @Gester loan 300      (bank loan, paid back automatically from winnings)
Only bots named in BOT_PLAYERS (settings.py) can do this, and never with more than BOT_MAX_BET.
Same games, same odds, same result messages as everyone else.
"""
import re

import discord
from discord.ext import commands

from .. import config
from ..bank import bank
from ..ui import coins
from . import arcade, blackjack
from .kidnap import held_message

SPIN_BETS = ("red", "black", "odd", "even", "low", "high", "green")


def allowed(user):
    if not user.bot or not config.BOT_PLAYERS:
        return False
    names = {str(n).lower() for n in config.BOT_PLAYERS}
    return str(user.id) in names or user.name.lower() in names or user.display_name.lower() in names


class _Response:
    def __init__(self, fake):
        self.fake, self.done = fake, False

    def is_done(self):
        return self.done

    async def send_message(self, content=None, **kwargs):
        self.done = True
        kwargs.pop("ephemeral", None)
        if kwargs.get("view", 0) is None:
            kwargs.pop("view")
        self.fake.sent = await self.fake.source.reply(content, mention_author=False, **kwargs)
        return self.fake.sent

    async def edit_message(self, **kwargs):
        self.done = True
        target = self.fake.message or self.fake.sent
        await target.edit(**kwargs)

    async def defer(self, *a, **k):
        self.done = True


class _Followup:
    def __init__(self, fake):
        self.fake = fake

    async def send(self, content=None, **kwargs):
        kwargs.pop("ephemeral", None)
        return await self.fake.source.reply(content, mention_author=False, **kwargs)


class BotInteraction:
    """Looks enough like a slash-command interaction for the games to run from a message."""

    def __init__(self, message, game_message=None):
        self.source = message
        self.user = message.author
        self.guild = message.guild
        self.channel = message.channel
        self.channel_id = message.channel.id
        self.guild_id = message.guild.id
        self.message = game_message  # (the game message the "button" is on)
        self.sent = None
        self.response = _Response(self)
        self.followup = _Followup(self)

    async def original_response(self):
        return self.sent


def capped(bet_text):
    try:
        bet = int(float(str(bet_text).lower().replace("k", "e3").replace(",", "")))
    except ValueError:
        return None
    return max(config.MIN_BET, min(bet, config.BOT_MAX_BET or bet))


class BotPlayer(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, message):
        if not message.guild or not allowed(message.author) or self.bot.user not in message.mentions:
            return
        text = re.sub(r"<@!?\d+>", " ", message.content).lower()
        words = re.findall(r"[a-z0-9]+", text)
        if not words:
            return
        fake = BotInteraction(message)
        say = fake.response.send_message
        uid = message.author.id
        allowed_channels = bank.channels(message.guild.id)
        in_casino = not allowed_channels or message.channel.id in allowed_channels or \
            getattr(message.channel, "parent_id", None) in allowed_channels

        try:
            await self.handle(message, words, fake, say, uid, in_casino, allowed_channels)
        finally:
            if "loan" not in words:  # (not right after borrowing)
                await self.auto_repay(message, uid)

    async def auto_repay(self, message, uid):
        """A bot with a bank loan pays it back as soon as it has spare coins."""
        from . import loans
        l = loans.loans()["bank"].get(str(uid))
        spare = bank.balance(uid) - config.BOT_KEEP
        if not l or spare <= 0:
            return
        paying = min(l["owed"], spare)
        bank.take(uid, paying)
        bank.treasury_add(paying)
        l["owed"] -= paying
        if l["owed"] <= 0:
            loans.loans()["bank"].pop(str(uid))
            loans.save()
            await message.channel.send(f"🎉 {message.author.display_name} paid off their bank loan! Debt-free. 🕊️")
            from . import badges
            badges.unlock(uid, "debtfree")
            cog = self.bot.get_cog("Loans")
            if cog:
                await cog.clear_debt_role(uid)
        else:
            loans.save()
            await message.channel.send(f"🏦 {message.author.display_name} paid {coins(paying)} back to the bank. "
                                       f"Still owes {coins(l['owed'])}.")

    async def handle(self, message, words, fake, say, uid, in_casino, allowed_channels):
        # 🗳️ icebreakers: the bot replies to the poll/question with "@Gester vote a" or "@Gester answer ..."
        body = re.sub(r"<@!?\d+>", " ", message.content).strip().lower()
        m = re.match(r"^(vote|answer)\b\s*(a|b)?\b", body)
        if m and message.reference and message.reference.message_id:
            from . import icebreaker
            try:
                target = await message.channel.fetch_message(message.reference.message_id)
            except discord.HTTPException:
                return None
            got = await icebreaker.bot_join(message.author, target, m.group(2) if m.group(1) == "vote" else None)
            if got is None:
                return None
            try:
                await message.add_reaction("✅")
            except discord.HTTPException:
                pass
            return None
        if "balance" in words or "wallet" in words:
            return await say(f"👛 {message.author.display_name} has {coins(bank.balance(uid))}")
        if words[0] == "give" or "give" in words[:3]:
            people = [m for m in message.mentions if m.id != self.bot.user.id and m.id != uid]
            numbers = [int(w) for w in words if w.isdigit()]
            if not people or not numbers:
                return await say("🤨 `give @someone 50`")
            to, amount = people[0], min(numbers[0], config.BOT_MAX_GIFT)
            if held_message(uid):
                return await say(held_message(uid))
            if amount < 1 or not bank.take(uid, amount):
                return await say(f"💸 {message.author.display_name} only has {coins(bank.balance(uid))}.")
            bank.add(to.id, amount)
            from . import badges
            badges.count(uid, "given", amount)
            return await say(f"🤝 {message.author.mention} gave {coins(amount)} to {to.mention}!")
        if words[0] == "loan" or "loan" in words[:3]:
            from . import loans
            cog = self.bot.get_cog("Loans")
            numbers = [int(w) for w in words if w.isdigit()]
            if not cog:
                return await say("🏦 The bank is closed.")
            if "pay" in words:
                return await cog.pay.callback(cog, fake, numbers[0] if numbers else None)
            if "status" in words:
                return await cog.status.callback(cog, fake, None)
            return await cog.take.callback(cog, fake, min(numbers[0] if numbers else 300, config.BOT_MAX_LOAN))
        if "daily" in words:
            if held_message(uid):
                return await say(held_message(uid))
            left, amount, streak = bank.claim(uid, "daily")
            if left:
                h, m = divmod(left // 60, 60)
                return await say(f"⏰ Come back in **{h}h {m}m**, {message.author.display_name}.")
            return await say(f"🎁 {message.author.display_name} claimed {coins(amount)}! Balance: {coins(bank.balance(uid))}")

        # blackjack moves
        for move in ("hit", "stand", "double"):
            if move in words and "play" not in words:
                table = blackjack.ACTIVE.get(uid)
                if not table or table.finished or not table.message:
                    return await say("🤨 You don't have a blackjack hand going.")
                button = getattr(table, move)
                if button.disabled:
                    return await say("🚫 You can't double now.")
                return await button.callback(BotInteraction(message, table.message))

        if "play" not in words:
            return
        if not in_casino:
            return await say("🎰 The casino is over in " + ", ".join(f"<#{c}>" for c in sorted(allowed_channels)))
        rest = words[words.index("play") + 1:]
        game = rest[0] if rest else ""
        numbers = [w for w in rest[1:] if w.isdigit()]
        bet = capped(numbers[0] if numbers else config.MIN_BET)
        if game in ("coinflip", "coin", "flip"):
            side = "tails" if "tails" in rest else "heads"
            await arcade.coinflip_start_for(side)(fake, str(bet))
        elif game in ("slots", "slot"):
            await arcade.slots_start(fake, str(bet))
        elif game in ("spin", "roulette", "wheel"):
            choice = next((w for w in rest if w in SPIN_BETS), None)
            number = int(numbers[1]) if len(numbers) > 1 and 0 <= int(numbers[1]) <= 36 else None
            if not choice and number is None:
                choice = "red"
            await arcade.wheel_start_for(choice or "number", number)(fake, str(bet))
        elif game in ("blackjack", "bj", "21"):
            await blackjack.start(fake, str(bet))
        else:
            await say("🤷 I can do: coinflip, slots, spin, blackjack")
        return None


async def setup(bot):
    await bot.add_cog(BotPlayer(bot))
