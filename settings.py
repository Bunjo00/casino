# ================= CASINO SETTINGS =================
# Change these, save, then restart the bot.

# ---------- server ----------
GUILD_ID = None           # your server's ID (right-click server icon > Copy Server ID). Makes commands show up instantly
CASINO_CHANNELS = []      # channel IDs where games work, e.g. [123456789012345678]. Empty = everywhere
                          # (admins can also use /casino channel add in Discord)

# ---------- money ----------
STARTING_BALANCE = 1000   # coins a new player starts with
DAILY_AMOUNT = 200        # /daily
DAILY_STREAK_BONUS = 50   # extra per day of streak (up to 7 days in a row)
WEEKLY_AMOUNT = 1000      # the weekly crate (comes with /daily)
MIN_BET = 10
MAX_BET = None            # None = no limit
GAME_TIMEOUT = 60         # seconds before an untouched game ends by itself

# ---------- role shop (roles are created automatically) ----------
SHOP = [
    {"name": "🍀 Lucky Rookie",  "price": 1500,   "color": 0x2ECC71},
    {"name": "🎲 High Roller",   "price": 5000,   "color": 0x3498DB},
    {"name": "💎 Diamond Hands", "price": 15000,  "color": 0x9B59B6},
    {"name": "👑 Casino King",   "price": 50000,  "color": 0xF1C40F},
    {"name": "🪓 Guillotine Survivor", "price": 25000, "color": 0x992D22},
]

# ---------- guillotine ----------
GUILLOTINE_PUNISHMENT = "ban"   # "ban" (the original), "kick" or "timeout"
GUILLOTINE_TIMEOUT_MINUTES = 10 # only for "timeout"
GUILLOTINE_REWARD = 500         # coins for surviving
GUILLOTINE_SIDE_BET = 100       # what the crowd bets on "lives" / "dies" (pays double)

# ---------- other games ----------
SCRATCH_PRICE = 100       # one scratch card
ROB = True                # /rob on or off
ROB_CHANCE = 0.40         # chance a robbery works
ROB_COOLDOWN_MINUTES = 60
DARE_REWARD = 50          # coins for doing a dare

# ---------- icebreakers & question of the hour ----------
# Turn it on in Discord with:  /icebreaker setup #channel   (then /icebreaker now to test)
# The questions/roasts/welcome lines are text files in the prompts folder: edit them anytime, no restart needed.
ICE_EVERY_MINUTES = 60        # a new question this often
ICE_QUIET_HOURS = (2, 10)     # no questions from 2am to 10am (None = post all night)
ICE_UTC_OFFSET = 4            # your time zone for quiet hours (UAE = 4)
ICE_NO_ANSWER_MINUTES = 30    # roast the silence after this long with no answers
ICE_MAX_IGNORED = 3           # ignored this many times in a row = it naps until someone talks
ICE_ROAST = True              # crickets lines can call out people who chatted recently
ICE_FIRST_REWARD = 25         # coins for the first answer/vote
ICE_BOT_REWARD = 12           # Gremlin joining an icebreaker (once per question, never the "first" bonus)
ICE_WELCOME_REWARD = 100      # coins for a new member answering their welcome question
ICE_MIX = {"question": 3, "wyr": 2, "this_or_that": 2}   # how often each kind shows up (0 = never)

# ---------- loans ----------
LOAN_INTEREST = 10        # % extra you pay back to the bank
LOAN_DAYS = 3             # days to pay the bank back
LOAN_MAX_BASE = 1000      # everyone can borrow this much...
LOAN_PER_GAME = 20        # ...plus this much per game they've played
LOAN_MAX = 10000          # never more than this
LEND_MAX_INTEREST = 50    # highest % interest players can charge each other
DEBT_ROLES = ["🦈 Loan Shark Bait", "💸 Broke & Owing", "🤡 Financially Challenged",
              "🧾 Professional Debtor", "🪦 Credit Score: 0", "🐀 Owes The House"]  # funny roles for late payers
DEBT_ROLE_COLOR = 0x7F8C8D

# ---------- the kingdom: tax collector & royal treasury ----------
KING_IDS = []                 # extra people who count as King (the server owner always does)
TREASURY_START = 50000        # coins in the Royal Treasury at the start (bank loans come out of it)
TAX_RATE = 5                  # % /tax takes from someone
TAX_MAX = 1000                # never more than this per /tax
TAX_CUT = 10                  # % of every tax the Tax Collector keeps
TAX_MIN_BALANCE = 500         # people with less than this can't be taxed
TAX_TARGET_COOLDOWN_HOURS = 24  # each person can be taxed once per this many hours
TAX_COOLDOWN_MINUTES = 10     # the collector waits this long between /tax
TAXDAY_RATE = 2               # % everyone pays on /taxday
TAXDAY_DAYS = 7               # /taxday once per this many days
TAX_COLLECTOR_ROLE = "🧾 Tax Collector"

# ---------- the kidnapper (/kidnap) ----------
# The King hires one with /king kidnapper @user and picks the hideout voice channel with /king hideout #channel
KIDNAPPER_ROLE = "🦹 Kidnapper"
HOSTAGE_ROLES = ["📦 In The Trunk", "🧸 Hostage", "🪢 Tied To A Chair", "🙊 Duct-Taped"]  # funny roles for hostages
KIDNAP_VAN_COST = 200         # what a kidnapping attempt costs the kidnapper
KIDNAP_RUN_CHANCE = 0.40      # victim presses RUN: chance to escape
KIDNAP_FIGHT_CHANCE = 0.25    # victim presses Fight back: chance to win...
KIDNAP_FIGHT_FINE = 300       # ...and the kidnapper pays them this
KIDNAP_HOURS = 2              # nobody pays in this long = released at a gas station
KIDNAP_COOLDOWN_HOURS = 6     # kidnapper waits this long between kidnappings
KIDNAP_PROTECT_HOURS = 12     # someone just released is safe this long
KIDNAP_MIN_BALANCE = 500      # people poorer than this can't be kidnapped
RANSOM_RATE = 10              # ransom = this % of the victim's coins...
RANSOM_MIN = 200              # ...at least this...
RANSOM_MAX = 3000             # ...and at most this
RANSOM_TREASURY_CUT = 20      # % of every ransom the Royal Treasury takes ("laundering fee")
RESCUE_CHANCE = 0.25          # rescue success chance (/hostages)
RESCUE_BOUNTY = 500           # the kidnapper pays the hero this
RESCUE_FAIL_COST = 100        # a failed hero drops this (the kidnapper picks it up)
RESCUE_COOLDOWN_MINUTES = 60

# ---------- 👮 Sheriff (/king assign sheriff) ----------
SHERIFF_ROLE = "👮 Sheriff"
JAIL_ROLE = "🔒 In Jail"      # given while in jail (made automatically)
JAIL_MINUTES = 30             # jail time: no games, robbing, stealing, kidnapping, dailies
JAIL_FINE_PCT = 10            # fine = this % of the criminal's coins...
JAIL_FINE_MAX = 1000          # ...at most this
SHERIFF_CUT = 25              # % of the fine the Sheriff keeps (the rest goes to the treasury)
FALSE_ARREST_PAY = 200        # arresting someone with a clean record: the Sheriff pays them this
ARREST_COOLDOWN_MINUTES = 10
CRIME_MEMORY_HOURS = 24       # how long a crime stays on someone's record (/wanted)
BAIL_MIN = 200                # bail = 2x the fine, at least this
SHERIFF_RESCUE_CHANCE = 0.8   # the Sheriff's rescue success chance (everyone else: RESCUE_CHANCE)
LINE_MINUTES = 3              # /jail → write lines: every correct line takes this many minutes off
JAIL_CHAT_ONLY = True         # prisoners can only talk in the jail chat (/king jail chat:#channel). False = anywhere

# ---------- 🕵️ Spy + secret crimes (/king assign spy) ----------
SECRET_CRIMES = True          # robberies and role thefts are anonymous ("someone robbed you!")
SPY_ROLE = "🕵️ Spy"           # tip: rename it to something innocent like "🌿 Gardener" to keep the spy hidden
SPY_CHANCE = 0.7              # /spy success chance
SPY_COOLDOWN_MINUTES = 10
SPY_CUT = 10                  # % of the fine the Spy gets when their tip leads to an arrest
PROOF_OF_LIFE_MINUTES = 30    # funny hostage updates this often

# ---------- role stealing (/steal) ----------
STEAL_CHANCE = 0.35           # chance a heist works
STEAL_COST = 300              # coins to attempt (paid either way)
STEAL_FINE = 200              # extra fine paid to the victim if you get caught
STEAL_COOLDOWN_MINUTES = 180  # how long a thief waits between heists
STEAL_PROTECT_MINUTES = 60    # someone who just got robbed is safe for this long
STEAL_NEVER = []              # role names that can never be stolen, e.g. ["Member", "Verified"]
# (roles with admin/mod powers, bot roles, boost roles, reroll roles and debt roles can never be stolen anyway)

# ---------- role roller ----------
REROLL_SKIP_PRICE = 500   # coins to /reroll right away when you're on cooldown (0 = can't skip)

# ---------- bot players ----------
BOT_PLAYERS = ["Gremlin"]   # bots allowed to play with their own wallet (name or user ID). [] = no bots
BOT_MAX_BET = 500           # the most a bot can bet in one game
BOT_MAX_GIFT = 500          # the most a bot can give someone at once
BOT_MAX_LOAN = 1000         # the biggest bank loan a bot can take
BOT_KEEP = 300              # a bot with a bank loan pays it back with anything above this

# ---------- 💼 careers (/work) ----------
LEVEL_SHIFTS = 10             # shifts per promotion (+10% pay each level)
WORK_COOLDOWN_SCALE = 1.0     # 0.5 = everyone can work twice as often
WORK_EVENT_CHANCE = 0.15      # chance of a funny event (double pay, no pay...)
HACKER_CATCH_CHANCE = 0.20    # the hacker gets traced: no pay + a crime on their record
ROYAL_PAYDAY = True           # weekly salary from the treasury for royal jobs (posted in the court)
ROYAL_SALARIES = {"tax": 300, "sheriff": 400, "spy": 300, "treasurer": 300, "kidnapper": 0}

# ---------- 🛒 shop items + 🏅 achievements ----------
ITEM_PRICES = {}              # change prices, e.g. {"shield": 800, "lockpick": 250}
SHIELD_MINUTES = 60           # how long a 🛡️ Shield lasts
LOCKPICK_BONUS = 0.35         # 🔓 Lockpick adds this to the /steal chance
LUCKY_BONUS = 10              # 🍀 Lucky charm: +this % on your next win
ACHIEVEMENTS = True           # badges + rewards (announced in the shop channel: /king here)

# ---------- 🧙‍♀️ Witch (/king assign witch) ----------
WITCH_ROLE = "🧙‍♀️ Witch"
CURSE_MINUTES = 30            # how long a curse lasts (🐸 frog nickname, 💀 hex, 🧈 butterfingers)
CURSE_COOLDOWN_MINUTES = 60   # the witch waits this long between curses
BREW_HOURS = 2                # one potion every this many hours (🧪 luck, 👻 invisibility, 💚 antidote)

# ---------- 🏛️ Royal Council + 🧹 inactivity ----------
COUNCIL_ROLE = "🏛️ Royal Council"  # /king council add @person (the King and admins always count)
COUNCIL_VOTES = True          # every new member gets an anonymous Keep/Remove vote in the council channel
COUNCIL_VOTE_HOURS = 24       # the vote closes after this (or when everyone voted). Tie = the King's vote, else keep
INACTIVE_RULE = True          # track who's been quiet (no chat or voice) for INACTIVE_DAYS.
INACTIVE_DAYS = 14
INACTIVE_WARN_DAYS = 10       # friendly warning DM first
INACTIVE_SAFE_ROLES = []      # roles that are never removed, e.g. ["🌙 Night Owls"]
INACTIVE_SCAN_LIMIT = 3000    # first start: messages read per channel (last 2 weeks) to see who was active

# ---------- 🎲 reroll ----------
REROLL_COOLDOWN_HOURS = 24   # wait between /reroll (reset it anytime with /king reset what:🎲 /reroll)

# ---------- 🏃 escape (button under /jail and /hostages) ----------
ESCAPE_COOLDOWN_MINUTES = 15  # one try every this many minutes
ESCAPE_FAIL_MINUTES = 5       # caught escaping jail: this much extra jail time
ESCAPE_FAIL_RANSOM = 10       # caught escaping the van: the ransom goes up this %

# ---------- 🌟 Lucky Hour ----------
LUCKY_HOUR = True             # once a day, at a random time, every casino win pays extra for an hour
LUCKY_HOUR_BONUS = 25         # +this % on wins during the Lucky Hour
LUCKY_HOUR_RANGE = (14, 22)   # it starts somewhere between these hours (Pi's clock)

# ---------- 🖱️ drag-to-act ----------
DRAG_TO_ACT = True            # Kidnapper drags someone into the hideout = kidnap · Sheriff drags into the jail = arrest
                              # (needs the jail/hideout voice channels set: /king jail · /king hideout, and "View Audit Log")

# ---------- 💰 Royal Treasurer (/king assign treasurer) ----------
TREASURER_ROLE = "💰 Royal Treasurer"
TREASURER_DAILY_LIMIT = 2000  # most the Treasurer can pay out per day with /treasury pay: (the King has no limit)

# ---------- 🎉 random events (Gester's events.py) ----------
EVENTS = True                     # random events (only when people are around, never in ICE_QUIET_HOURS)
EVENT_EVERY_MINUTES = (90, 180)   # a new one every 1.5-3 hours
EVENT_NEEDS_ACTIVITY_MINUTES = 30 # only if someone used Gester in the last 30 min
EVENT_WEIGHTS = {"coinrain": 4, "heist": 2, "race": 3, "crate": 3, "boss": 2, "crimewave": 1, "fullmoon": 1, "gremlin": 2}
                                  # how often each one comes up (0 = never)
COINRAIN_PILE = (400, 1500)       # 🪙 coins falling
COINRAIN_SPOTS = 5                # how many people can grab
HEIST_LOOT_PCT = 8                # 🏦 % of the treasury up for grabs...
HEIST_MAX_LOOT = 6000             # ...at most this
HEIST_MIN_CREW = 2
HEIST_BASE_ODDS = 0.2             # + 0.1 per robber, up to 0.75
HEIST_JAIL_MINUTES = 15           # failed heist = the whole crew in jail
RACE_BET = 100                    # 🏇 one bet
RACE_HOUSE_BONUS = 50             # winners split the pot + this % extra
BOSS_HP_PER_PERSON = 1500         # 🐉 boss health (x people around)
BOSS_MINUTES = 60
BOSS_REWARD = 300                 # each fighter (+ 10% of their damage)
CRIME_WAVE_MINUTES = 30           # 🚨 rob/steal chance +CRIME_WAVE_BONUS, Sheriff fines x2
CRIME_WAVE_BONUS = 0.25
FULL_MOON_MINUTES = 60            # 🌕 Witch has no cooldown, a random curse every FULL_MOON_CURSE_EVERY min
FULL_MOON_CURSE_EVERY = 15
GREMLIN_CHALLENGE_BET = 100       # 🤖 Gremlin's coinflip challenge

# ---------- 📝 application gate (/king apply setup) ----------
APPLY = True                  # (the gate only works after /king apply setup)
CITIZEN_ROLE = "🏰 Citizen"   # approved people get this role (it's what lets them see the server)
APPLY_CHANNEL_NAME = "📝apply"
APPLY_QUESTIONS = [           # up to 5, max 45 characters each
    "How old are you?",
    "Who invited you (or how did you find us)?",
    "Why do you want to join?",
    "Tell us something fun about you",
]

# ---------- 🧹 inactivity: list only (no kicks) ----------
INACTIVE_AUTO_KICK = False    # False = Gester only LISTS quiet people in the council channel, you remove who you want
                              # True = warning DM + automatic kick (needs Kick Members)
INACTIVE_LIST_EVERY_HOURS = 24

# ---------- 🛠️ logs in Discord (/king here area:🛠️ Bot logs) ----------
LOG_EVERYTHING = False        # False = only warnings/errors go to the logs channel, True = every console line
