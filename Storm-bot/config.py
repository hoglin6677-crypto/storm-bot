"""
Storm's settings and the whole Zone Wars HQ server layout.

Want to change a channel name, add a channel or add a role?
Edit the lists below, then run /setup again. Setup skips anything that
already exists, so running it twice never makes duplicates.
"""

SERVER_NAME = "Zone Wars HQ"
TAG = "ZWHQ"

# Embed colours
COLOR = 0x8A2BE2        # storm purple
COLOR_GOOD = 0x2ECC71
COLOR_BAD = 0xE74C3C
COLOR_WARN = 0xF1C40F

# ---------------------------------------------------------------- roles
# Staff ladder, lowest first. Used by /promote and /demote.
STAFF_LADDER = [
    ("trial_staff", "Trial Staff", 0x95A5A6),
    ("jr_helper", "Jr Helper", 0x3498DB),
    ("mod", "Mod", 0x2ECC71),
    ("sr_mod", "Sr Mod", 0x1ABC9C),
    ("assistant_manager", "Assistant Manager", 0xE67E22),
    ("manager", "Manager", 0xE74C3C),
    ("owner", "Owner", 0x8A2BE2),
]
STAFF_KEYS = [k for k, _, _ in STAFF_LADDER]

# Who may use what (lowest staff rank needed)
NEED = {
    "warn": "jr_helper",
    "timeout": "jr_helper",
    "purge": "mod",
    "kick": "mod",
    "ban": "sr_mod",
    "promote": "assistant_manager",
    "scrim": "jr_helper",
    "tickets": "trial_staff",
    "partner": "mod",
    "setup": "owner",
}

SPECIAL_ROLES = [
    ("hof", "HOF", 0xF1C40F),
    ("creator", "Creator", 0xFF0050),
    ("tag_wearer", "Tag Wearer", 0x9B59B6),
    ("partner_role", "Partner", 0x00B894),
]

LEVEL_ROLES = [  # (level, key, name, colour)
    (50, "lvl50", "Level 50", 0xFF6B6B),
    (25, "lvl25", "Level 25", 0xFFA94D),
    (10, "lvl10", "Level 10", 0xFFD43B),
    (5, "lvl5", "Level 5", 0x69DB7C),
]

VERIFIED = ("verified", "Verified", 0x99AAB5)

# Self-role groups. pick_one = True means picking one removes the others.
SELF_ROLES = {
    "region": {
        "title": "🌍 Region",
        "pick_one": True,
        "roles": [("NA-East", "🇺🇸"), ("NA-West", "🌴"), ("EU", "🇪🇺"),
                  ("Other Region", "🌐")],
    },
    "platform": {
        "title": "🎮 Platform",
        "pick_one": False,
        "roles": [("PC", "🖥️"), ("Console", "🎮"), ("Mobile", "📱")],
    },
    "rank": {
        "title": "🏆 Ranked",
        "pick_one": True,
        "roles": [("Bronze", "🟫"), ("Silver", "⬜"), ("Gold", "🟨"),
                  ("Platinum", "🔷"), ("Diamond", "💎"), ("Elite", "⚔️"),
                  ("Champion", "🔥"), ("Unreal", "👑")],
    },
    "pings": {
        "title": "🔔 Pings",
        "pick_one": False,
        "roles": [("Announcement Ping", "🔔"), ("Event Ping", "🔴"),
                  ("Scrim Ping", "⚔️"), ("Tournament Ping", "🏆"),
                  ("Item Shop Ping", "🛒"), ("LFG Ping", "🎮")],
    },
}

# ------------------------------------------------------------- channels
# Channel kinds -> who can see / talk (handled in cogs/setup.py):
#   verify   : only people WITHOUT Verified see it
#   info     : everyone can read, nobody but staff can talk (unverified too)
#   read     : verified members read only
#   public   : verified members read + talk
#   forum    : verified members, forum channel
#   voice    : verified members, voice
#   boost    : boosters + staff only
#   staff    : staff only
#   mgmt     : Assistant Manager and up only
#   ticketcat: empty category for tickets (staff only)

def ch(emoji, name):
    """Channel name in the  emoji・name  style."""
    return f"{emoji}・{name}"


LAYOUT = [
    {"key": "cat_dropin", "name": "@.001 drop in", "channels": [
        ("verification", ch("✅", "verification"), "verify"),
        ("rules", ch("📜", "rules-info"), "info"),
        ("tutorial", ch("📖", "tutorial"), "read"),
        ("topics", ch("‼️", "topics"), "read"),
        ("tag", ch("🏷️", "zwhq-tag"), "read"),
    ]},
    {"key": "cat_bus", "name": "@.002 the bus", "channels": [
        ("announcement", ch("🔔", "announcement"), "read"),
        ("events", ch("🔴", "events"), "read"),
        ("rewards", ch("🎁", "rewards"), "read"),
        ("creators", ch("🎥", "creators"), "read"),
        ("pings", ch("📣", "pings"), "read"),
        ("item_shop", ch("🛒", "item-shop"), "read"),
        ("patch_notes", ch("📰", "patch-notes"), "read"),
    ]},
    {"key": "cat_lobby", "name": "@.003 the lobby", "channels": [
        ("general", ch("💬", "general"), "public"),
        ("clips", ch("🎬", "clips"), "public"),
        ("counting", ch("🔢", "counting"), "public"),
        ("level_ups", ch("🎉", "level-ups"), "read"),
    ]},
    {"key": "cat_ready", "name": "@.004 ready up", "channels": [
        ("lfg_duos", ch("🎮", "lfg-duos"), "public"),
        ("lfg_trios", ch("🎮", "lfg-trios"), "public"),
        ("lfg_squads", ch("🎮", "lfg-squads"), "public"),
        ("lfg_tournaments", ch("🏆", "lfg-tournaments"), "public"),
        ("map_codes", ch("🗺️", "map-codes"), "public"),
    ]},
    {"key": "cat_arena", "name": "@.005 arena", "channels": [
        ("tournament_schedule", ch("📅", "tournament-schedule"), "read"),
        ("scrims", ch("⚔️", "scrims"), "read"),
        ("results", ch("📊", "results"), "read"),
        ("leaderboard", ch("🥇", "leaderboard"), "read"),
        ("vod_review", ch("🎞️", "vod-review"), "forum"),
    ]},
    {"key": "cat_loot", "name": "@.006 loot pool", "channels": [
        ("vouches", ch("⭐", "vouches"), "read"),
        ("self_promo", ch("📣", "self-promo"), "public"),
    ]},
    {"key": "cat_supply", "name": "@.007 supply drop", "channels": [
        ("boosters", ch("💎", "boosters"), "read"),
        ("booster_perks", ch("✨", "booster-perks"), "read"),
        ("booster_giveaways", ch("🎁", "booster-giveaways"), "boost"),
        ("booster_chat", ch("💬", "booster-chat"), "boost"),
    ]},
    {"key": "cat_party", "name": "@.008 party chat", "channels": [
        ("create_vc", "➕ Create VC", "voice"),
        ("vc_duo", "Duo 1", "voice"),
        ("vc_trio", "Trio 1", "voice"),
        ("vc_squad", "Squad 1", "voice"),
    ]},
    {"key": "cat_med", "name": "@.009 med kits", "channels": [
        ("support", ch("🎟️", "support"), "read"),
        ("faq", ch("❓", "faq"), "forum"),
    ]},
    {"key": "cat_allies", "name": "@.010 allies", "channels": [
        ("partners", ch("🤝", "partners"), "read"),
        ("our_ad", ch("📢", "our-ad"), "read"),
    ]},
    {"key": "cat_briefing", "name": "@.011 hq briefing", "channels": [
        ("staff_announcements", ch("📢", "staff-announcements"), "staff"),
        ("staff_promotions", ch("🎉", "staff-promotions"), "staff"),
        ("staff_demotions", ch("🔻", "staff-demotions"), "staff"),
        ("punish_guide", ch("📖", "punish-guide"), "staff"),
        ("staff_board", ch("📋", "staff-board"), "staff"),
        ("trial_staff_ch", ch("🧪", "trial-staff"), "staff"),
    ]},
    {"key": "cat_comms", "name": "@.012 hq comms", "channels": [
        ("staff_chat", ch("💬", "staff-chat"), "staff"),
        ("staff_cmds", ch("⌨️", "staff-cmds"), "staff"),
        ("loa", ch("🏖️", "loa"), "staff"),
    ]},
    {"key": "cat_replay", "name": "@.013 replay files", "channels": [
        ("staff_actions", ch("📝", "staff-actions"), "mgmt"),
        ("rank_logs", ch("🔑", "rank-logs"), "mgmt"),
        ("transcripts", ch("🗂️", "transcripts"), "staff"),
        ("mod_updates", ch("🔒", "mod-updates"), "staff"),
        ("insights", ch("📈", "insights"), "mgmt"),
    ]},
    {"key": "cat_t_allies", "name": "@.014 ally requests", "kind": "ticketcat", "channels": []},
    {"key": "cat_t_reboot", "name": "@.015 reboot van", "kind": "ticketcat", "channels": []},
    {"key": "cat_t_side", "name": "@.016 side quests", "kind": "ticketcat", "channels": []},
]

# --------------------------------------------------------------- tickets
# key: (label, emoji, ticket category key, description)
TICKET_TYPES = {
    "support": ("Support", "🩹", "cat_t_reboot", "Need help with the server"),
    "report": ("Report a member", "🚨", "cat_t_reboot", "Report someone breaking rules"),
    "partner": ("Partner request", "🤝", "cat_t_allies", "Partner your server with us"),
    "creator": ("Content creator", "🎥", "cat_t_side", "Apply for the Creator role"),
    "role": ("Role request", "🏷️", "cat_t_side", "Ask for a role"),
    "staff_app": ("Staff application", "🛡️", "cat_t_side", "Apply to join the staff team"),
}

# --------------------------------------------------------------- partners
# Minimum members a server needs to partner, and which ping it gets.
PARTNER_TIERS = [  # (min members, ping text)
    (1000, "@everyone"),
    (500, "@here"),
    (100, None),  # no ping
]

# ---------------------------------------------------------------- levels
XP_PER_MESSAGE = (15, 25)   # random range
XP_COOLDOWN = 60            # seconds between XP gains


def xp_to_next(level: int) -> int:
    """XP needed to go from this level to the next one."""
    return 5 * level * level + 50 * level + 100


# --------------------------------------------------------------- scrims
# Points by placement (1st, 2nd, ...). Anyone below gets PLACE_POINTS_REST.
PLACE_POINTS = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1]
PLACE_POINTS_REST = 0
POINTS_PER_KILL = 1

# --------------------------------------------------------------- automod
SPAM_MESSAGES = 6      # this many messages...
SPAM_SECONDS = 5       # ...within this many seconds = spam
MAX_MENTIONS = 5
BLOCK_INVITES = True   # delete other servers' invite links (staff are allowed)

# --------------------------------------------------------------- item shop
ITEM_SHOP_URL = "https://fortnite-api.com/v2/shop"
ITEM_SHOP_HOUR_UTC = 0  # Fortnite shop resets at 00:00 UTC

PUNISH_GUIDE = """**📖 Punishment Guide**
Follow this so every member gets the same treatment.

**Spam / flooding** → warn → 10m timeout → 1h timeout
**Bad language at members** → warn → 1h timeout → 1d timeout
**Advertising other servers** → warn → 1d timeout → kick
**NSFW / gore** → instant ban
**Scams / fake links** → instant ban
**Threats / doxxing** → instant ban
**Cheating / selling accounts** → ban
**Raiding / alt accounts** → ban

3 warns = 1 day timeout. 5 warns = kick. Always add a reason.
Not sure? Ask in staff-chat before acting.
"""
