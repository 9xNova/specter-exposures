# Specter Exposures Discord Bot

A simple Discord.js v14 bot with three public slash commands:

- `/furry` — mentions the configured user and says they are a furry.
- `/cool` — mentions the configured user and says they are cool.
- `/creator` — mentions the configured user and identifies them as the creator of Specter Exposures.

All three commands are available to everyone. Replies are public, and the configured user is pinged.

## Requirements

- Node.js 18.17.0 or newer
- A Discord application and bot created in the Discord Developer Portal

## Setup

1. Rename `.env.example` to `.env`.
2. Put your bot token in `DISCORD_TOKEN`.
3. Put your Discord application's Application ID in `CLIENT_ID`.
4. In the project folder, run:

   ```bash
   npm install
   npm start
   ```

5. Invite the bot using the OAuth2 URL Generator with the `bot` and `applications.commands` scopes. Give it permission to view channels and send messages.

The bot registers global slash commands when it starts. Global command updates can take a little while to appear in Discord.

**Keep your bot token private. Never upload `.env` to GitHub or share it with anyone.**
