"""❓ /help: one menu with a button per topic (only the person who opened it sees it)."""
import discord

from ..bank import bank
from ..ui import PURPLE, coins

PAGES = {
    "start": ("❓ Gester Help", "Pick a topic below 👇\n\n"
              "🎰 **Games** · 💰 **Money** · 💼 **Work** · 🛒 **Shop**\n"
              "🦹 **Crime & jail** · 🎭 **Royal jobs** · 🎉 **Fun** · 👑 **King**\n\n"
              "-# Bets: a number, `5k`, `half` or `all`"),
    "games": ("🎰 Games", "`/blackjack` 🃏 · `/slots` 🎰 · `/spin` 🎡 roulette · `/coinflip` 🪙\n"
              "`/highlow` 🔼 · `/crash` 📈 · `/mines` 💣 · `/scratch` 🎟️\n"
              "`/duel` ⚔️ bet against a friend · `/roulette` 🪓 the guillotine\n"
              "-# 🌟 Once a day there's a **Lucky Hour**: wins pay +25%"),
    "money": ("💰 Money", "`/balance` your coins · `/daily` free coins (+ the weekly crate)\n"
              "`/give` coins or an item to someone · `/leaderboard` · `/profile`\n\n"
              "🏦 `/loan take` borrow from the bank · `/loan pay` · `/loan status`\n"
              "`/loan lend` lend to a friend · `/loan forgive`"),
    "work": ("💼 Work", "`/work` work a shift (the first time you pick a job)\n"
             "⛏️ Miner · 🍳 Chef · 🎮 Streamer · 🚚 Courier · 💻 Hacker (risky!)\n"
             "Every 10 shifts = promotion (+10% pay)"),
    "shop": ("🛒 Shop & badges", "`/shop` buy items and roles from the menu\n"
             "`/inventory` your stuff (use items from there)\n"
             "`/badges` achievements · they also show on `/profile`"),
    "crime": ("🦹 Crime & jail", "`/rob` steal coins · `/steal` steal a role · *(anonymous if it works!)*\n"
              "`/kidnap` (Kidnapper) · `/hostages` ransom, rescue or escape\n"
              "`/wanted` recent crimes · `/jail` write lines, escape or pay bail\n"
              "`/release` let someone out (King, Sheriff, or the kidnapper)\n"
              "-# 🛡️ a Shield from `/shop` keeps robbers away"),
    "jobs": ("🎭 Royal jobs", "The King hands these out. See who has them: `/jobs`\n"
             "🧾 Tax Collector: `/tax` `/taxday`\n👮 Sheriff: `/arrest`\n🕵️ Spy (secret): `/spy`\n"
             "🧙‍♀️ Witch: `/curse` `/brew`\n🦹 Kidnapper: `/kidnap`\n💰 Treasurer: `/treasury` (details, pay grants)\n"
             "-# 👑 Royal payday every week · `/treasury`"),
    "fun": ("🎉 Fun", "`/question` icebreaker · `/truthordare` · `/wouldyourather`\n"
            "`/reroll` random role name + color · `/ratings` · `/graveyard`"),
    "king": ("👑 King", "`/king assign` / `fire` jobs · `/king council` · `/king here` set up channels\n"
             "`/king toggle` switch things off · `/king reset` cooldowns\n"
             "`/king jail` / `hideout` voice channels · `/king safe` · `/king inactive`\n"
             "`/king free` / `/release` anyone · `/king refund` · `/king immune` · `/locked`"),
}
BUTTONS = [("games", "🎰", "Games"), ("money", "💰", "Money"), ("work", "💼", "Work"), ("shop", "🛒", "Shop"),
           ("crime", "🦹", "Crime"), ("jobs", "🎭", "Jobs"), ("fun", "🎉", "Fun"), ("king", "👑", "King")]


def page(key, user):
    title, text = PAGES[key]
    e = discord.Embed(title=title, description=text, color=PURPLE)
    e.set_footer(text=f"Your balance: {bank.balance(user.id):,} coins")
    return e


class HelpMenu(discord.ui.View):
    def __init__(self, user):
        super().__init__(timeout=300)
        for key, emoji, label in BUTTONS:
            b = discord.ui.Button(label=label, emoji=emoji, style=discord.ButtonStyle.secondary)
            b.callback = self.show(key, user)
            self.add_item(b)

    def show(self, key, user):
        async def callback(interaction):
            await interaction.response.edit_message(embed=page(key, user), view=self)
        return callback
