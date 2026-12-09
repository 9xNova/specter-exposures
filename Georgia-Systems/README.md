# Georgia Systems

Georgia Systems is a unified Python Discord bot combining the existing Miami Systems community-management features with the ER:LC Management Bot integration.

## Included systems

- Staff promotions, demotions, infractions, and case records
- Ticket panels, ticket controls, transcripts, and inactivity handling
- Applications and application review
- Weekly message quotas
- Server dashboards and custom dashboard panels
- Session announcements
- Appeals, partnerships, reports, polls, moderation, and security tools
- ER:LC private-server API integration

## ER:LC commands

### Slash commands
- `/configure api-key` — connect this Discord server to an ER:LC private server (server owner only)
- `/configure logs` — select the ER:LC promotion, demotion, infraction, or ban log channel
- `/configure permissions` — allow a Discord role to use an ER:LC management command
- `/configure rank-add` and `/configure rank-remove` — map staff ranks to Discord roles
- `/configure tempban-hours` — set the default temporary-ban duration
- `/link` and `/unlink` — link or remove a member's Roblox username
- `/erlc status` — view server name, player count, capacity, and join code
- `/erlc players` — view current ER:LC players and teams

### Prefix commands
- `:promote RobloxUsername Reason`
- `:promote all [3x] Reason`
- `:demote RobloxUsername Reason`
- `:infraction issue RobloxUsername Warn|Strike|Kick|Ban|Temp Ban [7d] Reason`

Promotions and demotions update the mapped Discord rank roles. They do not directly change in-game ER:LC staff permissions. Kick, ban, and temporary-ban actions are sent to the ER:LC API. Warnings and strikes are recorded by the bot; they are not sent as API commands. Temporary bans are automatically unbanned after their configured duration, provided the API remains reachable.

## Installation

1. Install Python 3.10 or newer.
2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Copy `.env.example` to `.env`.
4. Add your Discord bot token to `DISCORD_TOKEN`.
5. Generate a base64-encoded 32-byte key using:

   ```bash
   python -c "import secrets,base64; print(base64.b64encode(secrets.token_bytes(32)).decode())"
   ```

   Put the result in `MASTER_KEY`. Keep this key private and back it up securely. If it is lost, previously encrypted ER:LC API keys cannot be decrypted.

6. Enable the **Server Members Intent** and **Message Content Intent** in the Discord Developer Portal. Invite the bot with the permissions required by the features you enable.
7. Start the bot:

   ```bash
   python bot.py
   ```

The bot syncs its slash commands to the Discord servers it is in when it starts. Keep `.env`, `MASTER_KEY`, and runtime JSON files private. Do not commit them to GitHub.

## Notes

- Each Discord server has its own ER:LC API key, rank mappings, linked Roblox usernames, permissions, and log-channel settings.
- ER:LC API keys are encrypted in the server configuration using AES-GCM.
- The existing community-management data files are generated at runtime as needed.
