"""Reads settings.py and fills in anything missing."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

try:
    import settings as _s
except ImportError:
    _s = None
    print("⚠️ settings.py not found, using defaults")


def _get(name, default):
    return getattr(_s, name, default)


GUILD_ID = _get("GUILD_ID", None)
CASINO_CHANNELS = [int(c) for c in _get("CASINO_CHANNELS", [])]

STARTING_BALANCE = _get("STARTING_BALANCE", 1000)
DAILY_AMOUNT = _get("DAILY_AMOUNT", 200)
DAILY_STREAK_BONUS = _get("DAILY_STREAK_BONUS", 50)
WEEKLY_AMOUNT = _get("WEEKLY_AMOUNT", 1000)
MIN_BET = _get("MIN_BET", 10)
MAX_BET = _get("MAX_BET", None)
GAME_TIMEOUT = _get("GAME_TIMEOUT", 60)

SHOP = _get("SHOP", [
    {"name": "🍀 Lucky Rookie", "price": 1500, "color": 0x2ECC71},
    {"name": "🎲 High Roller", "price": 5000, "color": 0x3498DB},
    {"name": "💎 Diamond Hands", "price": 15000, "color": 0x9B59B6},
    {"name": "👑 Casino King", "price": 50000, "color": 0xF1C40F},
])

GUILLOTINE_PUNISHMENT = str(_get("GUILLOTINE_PUNISHMENT", "ban")).lower()
GUILLOTINE_TIMEOUT_MINUTES = _get("GUILLOTINE_TIMEOUT_MINUTES", 10)
GUILLOTINE_REWARD = _get("GUILLOTINE_REWARD", 500)
GUILLOTINE_SIDE_BET = _get("GUILLOTINE_SIDE_BET", 100)

SCRATCH_PRICE = _get("SCRATCH_PRICE", 100)
ROB = _get("ROB", True)
ROB_CHANCE = _get("ROB_CHANCE", 0.40)
ROB_COOLDOWN_MINUTES = _get("ROB_COOLDOWN_MINUTES", 60)
DARE_REWARD = _get("DARE_REWARD", 50)
REROLL_SKIP_PRICE = _get("REROLL_SKIP_PRICE", 500)

LOAN_INTEREST = _get("LOAN_INTEREST", 10)
LOAN_DAYS = _get("LOAN_DAYS", 3)
LOAN_MAX_BASE = _get("LOAN_MAX_BASE", 1000)
LOAN_PER_GAME = _get("LOAN_PER_GAME", 20)
LOAN_MAX = _get("LOAN_MAX", 10000)
LEND_MAX_INTEREST = _get("LEND_MAX_INTEREST", 50)
DEBT_ROLES = _get("DEBT_ROLES", ["🦈 Loan Shark Bait", "💸 Broke & Owing", "🤡 Financially Challenged",
                                 "🧾 Professional Debtor", "🪦 Credit Score: 0", "🐀 Owes The House"])
DEBT_ROLE_COLOR = _get("DEBT_ROLE_COLOR", 0x7F8C8D)

KING_IDS = [int(i) for i in _get("KING_IDS", [])]
TREASURY_START = _get("TREASURY_START", 50000)
SHERIFF_ROLE = _get("SHERIFF_ROLE", "👮 Sheriff")
JAIL_ROLE = _get("JAIL_ROLE", "🔒 In Jail")
JAIL_MINUTES = _get("JAIL_MINUTES", 30)
JAIL_FINE_PCT = _get("JAIL_FINE_PCT", 10)
JAIL_FINE_MAX = _get("JAIL_FINE_MAX", 1000)
SHERIFF_CUT = _get("SHERIFF_CUT", 25)
FALSE_ARREST_PAY = _get("FALSE_ARREST_PAY", 200)
ARREST_COOLDOWN_MINUTES = _get("ARREST_COOLDOWN_MINUTES", 10)
CRIME_MEMORY_HOURS = _get("CRIME_MEMORY_HOURS", 24)
BAIL_MIN = _get("BAIL_MIN", 200)
SHERIFF_RESCUE_CHANCE = _get("SHERIFF_RESCUE_CHANCE", 0.8)
LINE_MINUTES = _get("LINE_MINUTES", 3)
JAIL_CHAT_ONLY = _get("JAIL_CHAT_ONLY", True)
SECRET_CRIMES = _get("SECRET_CRIMES", True)
SPY_ROLE = _get("SPY_ROLE", "🕵️ Spy")
SPY_CHANCE = _get("SPY_CHANCE", 0.7)
SPY_COOLDOWN_MINUTES = _get("SPY_COOLDOWN_MINUTES", 10)
SPY_CUT = _get("SPY_CUT", 10)
WITCH_ROLE = _get("WITCH_ROLE", "🧙‍♀️ Witch")
CURSE_MINUTES = _get("CURSE_MINUTES", 30)
CURSE_COOLDOWN_MINUTES = _get("CURSE_COOLDOWN_MINUTES", 60)
BREW_HOURS = _get("BREW_HOURS", 2)
COUNCIL_ROLE = _get("COUNCIL_ROLE", "🏛️ Royal Council")
COUNCIL_VOTES = _get("COUNCIL_VOTES", True)
COUNCIL_VOTE_HOURS = _get("COUNCIL_VOTE_HOURS", 24)
INACTIVE_RULE = _get("INACTIVE_RULE", True)
INACTIVE_DAYS = _get("INACTIVE_DAYS", 14)
INACTIVE_WARN_DAYS = _get("INACTIVE_WARN_DAYS", 10)
INACTIVE_SAFE_ROLES = _get("INACTIVE_SAFE_ROLES", [])
INACTIVE_SCAN_LIMIT = _get("INACTIVE_SCAN_LIMIT", 3000)
ESCAPE_COOLDOWN_MINUTES = _get("ESCAPE_COOLDOWN_MINUTES", 15)
ESCAPE_FAIL_MINUTES = _get("ESCAPE_FAIL_MINUTES", 5)
ESCAPE_FAIL_RANSOM = _get("ESCAPE_FAIL_RANSOM", 10)
LUCKY_HOUR = _get("LUCKY_HOUR", True)
LUCKY_HOUR_BONUS = _get("LUCKY_HOUR_BONUS", 25)
LUCKY_HOUR_RANGE = _get("LUCKY_HOUR_RANGE", (14, 22))
DRAG_TO_ACT = _get("DRAG_TO_ACT", True)
EVENTS = _get("EVENTS", True)
EVENT_EVERY_MINUTES = _get("EVENT_EVERY_MINUTES", (90, 180))
EVENT_NEEDS_ACTIVITY_MINUTES = _get("EVENT_NEEDS_ACTIVITY_MINUTES", 30)
EVENT_WEIGHTS = _get("EVENT_WEIGHTS", {})
CRIME_WAVE_BONUS = _get("CRIME_WAVE_BONUS", 0.25)
ACHIEVEMENTS = _get("ACHIEVEMENTS", True)
ITEM_PRICES = _get("ITEM_PRICES", {})
SHIELD_MINUTES = _get("SHIELD_MINUTES", 60)
LOCKPICK_BONUS = _get("LOCKPICK_BONUS", 0.35)
LUCKY_BONUS = _get("LUCKY_BONUS", 10)
LEVEL_SHIFTS = _get("LEVEL_SHIFTS", 10)
WORK_COOLDOWN_SCALE = _get("WORK_COOLDOWN_SCALE", 1.0)
WORK_EVENT_CHANCE = _get("WORK_EVENT_CHANCE", 0.15)
HACKER_CATCH_CHANCE = _get("HACKER_CATCH_CHANCE", 0.20)
ROYAL_PAYDAY = _get("ROYAL_PAYDAY", True)
ROYAL_SALARIES = _get("ROYAL_SALARIES", {"tax": 300, "sheriff": 400, "spy": 300, "treasurer": 300, "kidnapper": 0})
ICE_BOT_REWARD = _get("ICE_BOT_REWARD", 12)
TREASURER_ROLE = _get("TREASURER_ROLE", "💰 Royal Treasurer")
TREASURER_DAILY_LIMIT = _get("TREASURER_DAILY_LIMIT", 2000)
BOT_PLAYERS = _get("BOT_PLAYERS", ["Gremlin"])
BOT_MAX_BET = _get("BOT_MAX_BET", 500)
BOT_MAX_GIFT = _get("BOT_MAX_GIFT", 500)
BOT_MAX_LOAN = _get("BOT_MAX_LOAN", 1000)
BOT_KEEP = _get("BOT_KEEP", 300)
TAX_RATE = _get("TAX_RATE", 5)
TAX_MAX = _get("TAX_MAX", 1000)
TAX_CUT = _get("TAX_CUT", 10)
TAX_MIN_BALANCE = _get("TAX_MIN_BALANCE", 500)
TAX_TARGET_COOLDOWN_HOURS = _get("TAX_TARGET_COOLDOWN_HOURS", 24)
TAX_COOLDOWN_MINUTES = _get("TAX_COOLDOWN_MINUTES", 10)
TAXDAY_RATE = _get("TAXDAY_RATE", 2)
TAXDAY_DAYS = _get("TAXDAY_DAYS", 7)
TAX_COLLECTOR_ROLE = _get("TAX_COLLECTOR_ROLE", "🧾 Tax Collector")

KIDNAPPER_ROLE = _get("KIDNAPPER_ROLE", "🦹 Kidnapper")
HOSTAGE_ROLES = _get("HOSTAGE_ROLES", ["📦 In The Trunk", "🧸 Hostage", "🪢 Tied To A Chair", "🙊 Duct-Taped"])
KIDNAP_VAN_COST = _get("KIDNAP_VAN_COST", 200)
KIDNAP_RUN_CHANCE = _get("KIDNAP_RUN_CHANCE", 0.40)
KIDNAP_FIGHT_CHANCE = _get("KIDNAP_FIGHT_CHANCE", 0.25)
KIDNAP_FIGHT_FINE = _get("KIDNAP_FIGHT_FINE", 300)
KIDNAP_HOURS = _get("KIDNAP_HOURS", 2)
KIDNAP_COOLDOWN_HOURS = _get("KIDNAP_COOLDOWN_HOURS", 6)
KIDNAP_PROTECT_HOURS = _get("KIDNAP_PROTECT_HOURS", 12)
KIDNAP_MIN_BALANCE = _get("KIDNAP_MIN_BALANCE", 500)
RANSOM_RATE = _get("RANSOM_RATE", 10)
RANSOM_MIN = _get("RANSOM_MIN", 200)
RANSOM_MAX = _get("RANSOM_MAX", 3000)
RANSOM_TREASURY_CUT = _get("RANSOM_TREASURY_CUT", 20)
RESCUE_CHANCE = _get("RESCUE_CHANCE", 0.25)
RESCUE_BOUNTY = _get("RESCUE_BOUNTY", 500)
RESCUE_FAIL_COST = _get("RESCUE_FAIL_COST", 100)
RESCUE_COOLDOWN_MINUTES = _get("RESCUE_COOLDOWN_MINUTES", 60)
PROOF_OF_LIFE_MINUTES = _get("PROOF_OF_LIFE_MINUTES", 30)

STEAL_CHANCE = _get("STEAL_CHANCE", 0.35)
STEAL_COST = _get("STEAL_COST", 300)
STEAL_FINE = _get("STEAL_FINE", 200)
STEAL_COOLDOWN_MINUTES = _get("STEAL_COOLDOWN_MINUTES", 180)
STEAL_PROTECT_MINUTES = _get("STEAL_PROTECT_MINUTES", 60)
STEAL_NEVER = _get("STEAL_NEVER", [])

# Where coins/loans/roles are saved. On Railway, attach a Volume and this uses it automatically,
# so nothing gets wiped when the bot updates.
DATA_DIR = os.getenv("DATA_DIR") or os.getenv("RAILWAY_VOLUME_MOUNT_PATH") or ROOT
os.makedirs(DATA_DIR, exist_ok=True)
DATA_FILE = os.path.join(DATA_DIR, "casino.json")
OLD_FILES = [os.path.join(ROOT, "data.json"), os.path.join(ROOT, "graveyard.json"), os.path.join(ROOT, "roles.json")]
PROMPTS_FOLDER = os.path.join(ROOT, "prompts")


# Anything else in settings.py (new modules' settings) is available too, without listing it above.
if _s is not None:
    for _name in dir(_s):
        if _name.isupper() and _name not in globals():
            globals()[_name] = getattr(_s, _name)
