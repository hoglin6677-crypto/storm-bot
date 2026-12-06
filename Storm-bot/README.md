# ⚡ Storm — Zone Wars HQ bot

## 1. Make the bot (Discord Developer Portal)
1. Go to https://discord.com/developers/applications → **New Application** → name it **Storm**.
2. **Bot** tab → **Reset Token** → copy the token (keep it secret!).
3. Same page, turn ON: **Server Members Intent** and **Message Content Intent**.
4. **OAuth2 → URL Generator** → tick `bot` and `applications.commands` →
   permission **Administrator** → open the link and add Storm to your server.

## 2. Fill in the .env file
Rename `.env.example` to `.env` and fill it in:
```
TOKEN=your token
GUILD_ID=your server ID
OWNER_IDS=your Discord user ID
```
(Get IDs: User Settings → Advanced → Developer Mode ON, then right-click → Copy ID.)

## 3. Put it on bot-hosting.net
1. Create a **Python** server in the dashboard.
2. **Files** → upload everything from this folder (keep the `cogs` folder as a folder).
   You can upload the zip and use **Unarchive**.
3. **Startup** tab → set the start/main file to **main.py**.
   If there's a requirements setting, set it to **requirements.txt**.
4. **Console** → **Start**. You should see `Storm is online`.

## 4. Build the server
1. In Discord run **/setup dry_run:True** to preview, then **/setup** for real.
2. Server Settings → Roles → drag the **Storm** role to the **very top**.
3. Run **/panels** to post verification, self-roles, tickets, rules and guides.
4. Run **/ourad** to set your server ad (with your invite link).

## Commands
| Who | Commands |
|---|---|
| Everyone | /help /lfg /rank /levels /leaderboard /points /vouch /vouches /stafflist /tournament list /vc lock·unlock·rename·limit·kick /ticket close |
| Trial Staff+ | /staffboard /ticket add /loa |
| Jr Helper+ | /warn /warnings /timeout /untimeout /scrim start·code·result·end /tournament add·remove |
| Mod+ | /kick /purge /delwarn /partner /ourad |
| Sr Mod+ | /ban /unban |
| Assistant Manager+ | /promote /demote /insights /resetpoints |
| Owner | /setup /panels /itemshop |

## Changing things
Everything (channel names, roles, partner requirements, points, auto-mod limits, the
punishment guide) is in **config.py**. Edit it, restart the bot, run /setup again —
it only adds what's missing.

Data is saved in `storm.db`. Don't delete it or you lose levels, warns and points.
