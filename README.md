# ER:LC Management Bot (Node.js)

A multi-Discord-server ER:LC management bot built with Node.js and discord.js v14. It has no web dashboard.

## Included

- `/configure` is restricted in code to the actual Discord server owner (`guild.ownerId`), not merely members with Administrator.
- Each Discord guild has its own encrypted ER:LC server key, logs, permissions, rank map, account links and case records.
- `:promote RobloxUsername Reason` uses the individual-promotion role list.
- `:promote all [3x...20x] Reason` uses a separate mass-promotion role list.
- `:demote RobloxUsername Reason` uses the demotion role list.
- `/link roblox_username` links the caller to their Roblox username for role synchronization.
- `:infraction issue RobloxUsername Warn|Strike|Kick|Ban|Temp Ban [7d] Reason`
- Warn and Strike are recorded in the case log. Kick and Ban are sent through the ER:LC command API. Temp Ban issues `:ban`, then sends `:unban` when the duration expires (default 24 hours; optional `7d`, `12h`, `30m` duration is accepted).
- `/erlc status` and `/erlc players`.
- Separate promotion, demotion, infraction and ban log channels.

## Important limitation: promotion is a Discord rank workflow

The ER:LC API exposes remote server commands and read-only server/player/staff data. It does not provide a documented endpoint to promote a Roblox account's private-server permission level. This bot's `:promote` / `:demote` commands therefore change the linked member's **Discord rank role** using the configured rank map. They do not change their ER:LC in-game server permission level. Actual ER:LC permissions are managed with ER:LC's own in-game commands such as `:helper`, `:mod`, `:admin` (where authorized). Do not assume the bot's Discord rank mapping changes those.

## Requirements

- Node.js 20 or newer
- A Discord application/bot with `bot` and `applications.commands` scopes
- Bot permissions: View Channels, Send Messages, Embed Links, Manage Roles, Read Message History
- Enable **Message Content Intent** and **Server Members Intent** in the Discord Developer Portal.
- The bot's highest role must be above all rank roles it needs to assign.
- The ER:LC private server owner must have purchased/enabled the API pack and authorized the app for remote commands, if ER:LC requires authorization for that server key.

## Installation

1. Extract the ZIP.
2. Copy `.env.example` to `.env`.
3. Put your bot token and application ID in `.env`. Never upload `.env` to GitHub or share the token.
4. Generate a 32-byte encryption key:
   ```bash
   node -e "console.log(require('crypto').randomBytes(32).toString('base64'))"
   ```
   Put the result in `MASTER_KEY`. Keep it safe. If you lose it, encrypted ER:LC keys cannot be decrypted.
5. Install dependencies:
   ```bash
   npm install
   ```
6. Invite the bot with `bot` and `applications.commands` scopes and the permissions listed above.
7. In Discord Developer Portal → Bot, enable Message Content Intent and Server Members Intent.
8. Optional: set `GUILD_ID` in `.env` to register commands instantly in one test server. Leave blank for global commands.
9. Register slash commands:
   ```bash
   npm run deploy
   ```
10. Start:
    ```bash
    npm start
    ```

## First-time Discord setup

Only the Discord server owner can run these:

1. `/configure api-key key:<your ER:LC private server key>`
2. `/configure logs` and set the channels you want.
3. `/configure permissions command:Individual promotion role:@Promotion Officer`
4. Add separate permission entries for Mass promotion, Demotion, Warnings and strikes, and Kick/ban/temp ban. Multiple roles can be added to each permission category by running the command more than once.
5. Add each promotion rank in order, e.g. `/configure rank-add name:Junior Staff role:@Junior Staff position:1`, then position 2, 3, etc.
6. Each staff member runs `/link roblox_username:<their exact Roblox username>`.

## Prefix command examples

```text
:promote SomeRobloxUser Excellent activity and leadership
:promote all Consistent staff performance
:promote all 3x Completed training and evaluations
:demote SomeRobloxUser Repeated inactivity
:infraction issue SomeRobloxUser Warn Spamming in staff chat
:infraction issue SomeRobloxUser Strike Repeated rule violations
:infraction issue SomeRobloxUser Kick Disruptive behavior
:infraction issue SomeRobloxUser Ban Serious rule violation
:infraction issue SomeRobloxUser Temp Ban 7d Repeated severe violations
```

The `all` operation only processes linked Discord members who currently hold one of the configured rank roles. It skips people who would move beyond the highest rank. A 20x request is capped at 20 steps.

## Data and security

- `data/guilds.json` is created on first run and contains configuration, account links and case records. Back it up securely.
- API keys are encrypted at rest with AES-256-GCM using `MASTER_KEY`.
- `.env` and `data/` should not be committed to a public repository.
- This is an initial implementation. Test it in a private test Discord server before using it with a live community.
- ER:LC API rate limits and command authorization apply. Avoid repeatedly issuing commands.
