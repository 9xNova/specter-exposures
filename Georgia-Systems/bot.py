import os
import json
import asyncio
import re
import io
import base64
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta

import discord
from discord import app_commands
from discord.ext import commands, tasks
from dotenv import load_dotenv


# ==================================================
# GEORGIA SYSTEMS 2.0 - CONFIGURATION
# ==================================================

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
VERSION = "2.0"

CASE_FILE = "cases.json"
SERVER_CONFIG_FILE = "server_config.json"
WEEKLY_QUOTA_FILE = "weekly_quota.json"
SECURITY_FILE = "security_suspensions.json"

WEEKLY_QUOTA = 100
APPLICATION_DATA_FILE = "application_data.json"
application_sessions = {}


def load_application_data():
    data = read_json(APPLICATION_DATA_FILE, {"submissions": {}})
    if not isinstance(data, dict):
        data = {"submissions": {}}
    data.setdefault("submissions", {})
    return data


def save_application_data(data):
    write_json(APPLICATION_DATA_FILE, data)


PUNISHMENT_DURATIONS = {
    "1h": timedelta(hours=1),
    "6h": timedelta(hours=6),
    "12h": timedelta(hours=12),
    "1d": timedelta(days=1),
    "3d": timedelta(days=3),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
}

# Only Suspension requires a duration.
TEMPORARY_PUNISHMENTS = {"Suspension"}

PUNISHMENT_NAMES = [
    "Strike 1",
    "Strike 2",
    "Strike 3",
    "Suspension",
    "Termination",
]


# ==================================================
# DEFAULT SERVER CONFIGURATION
# ==================================================

DEFAULT_CONFIG = {
    "promotion_ladder": [],
    "promotion_permissions": [],
    "infraction_permissions": [],
    "void_permissions": [],
    "appeal_accept_permissions": [],
    "partnership_approval_permissions": [],

    "bot_bypass_roles": [],
    "role_bypass_roles": [],

    "discord_suspended_role": None,
    "security_log_channel": None,

    "promotion_log_channel": None,
    "infraction_log_channel": None,
    "partnership_review_channel": None,
    "partnership_announcement_channel": None,
    "appeal_approval_channel": None,

    "weekly_quota_role": None,
    "weekly_quota_amount": 100,

    # ERLC session announcement configuration
    "session_announcement_channel": None,
    "session_ping_role": None,
    "session_start_message": "A session has started! Join us in-game.",
    "session_start_banner_url": "",
    "session_end_message": "The session has ended. Thank you to everyone who attended!",
    "session_end_banner_url": "",

    # Nexora-style dashboard configuration (stored per server)
    "dashboard_channel": None,
    "dashboard_title": "Welcome to Our Community",
    "dashboard_description": "Welcome! Use the buttons below to explore our community and find the information you need.",
    "dashboard_banner_url": "",
    "dashboard_footer": "Georgia Systems",
    "dashboard_color": "5865F2",
    "dashboard_links": [],
    "dashboard_message_id": None,

    # Application system configuration (stored per server)
    "application_panel_channel": None,
    "application_review_channel": None,
    "application_accepted_role": None,  # Legacy single-role setting
    "application_accepted_roles": [],
    "application_review_permissions": [],
    "applications": [],

    "ticket_categories": {},
    "ticket_inquiry_prompt": "What is your inquiry?",
    "ticket_inactivity_hours": 24,
    "ticket_transcript_channel": None,
    "suspicious_account_age_days": 7,
    "suspicious_account_alerts": True,
    "report_channel": None,
    "dashboard_theme": "classic",
    "dashboard_panels": [],

    # ER:LC API integration (encrypted key + independent command settings)
    "erlc_encrypted_api_key": None,
    "erlc_logs": {"promotions": None, "demotions": None, "infractions": None, "bans": None},
    "erlc_permissions": {"promote": [], "massPromote": [], "demote": [], "infraction": [], "ban": []},
    "erlc_ranks": [],
    "erlc_links": {},
    "erlc_cases": [],
    "erlc_next_case_id": 1,
    "erlc_temp_bans": [],
    "erlc_tempban_hours": 24,

    "punishment_roles": {
        "Strike 1": None,
        "Strike 2": None,
        "Strike 3": None,
        "Suspension": None,
        "Termination": None,
    },
}


# ==================================================
# JSON STORAGE HELPERS
# ==================================================

def read_json(path, fallback):
    try:
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return fallback


def write_json(path, data):
    temporary_file = path + ".tmp"

    with open(temporary_file, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)

    os.replace(temporary_file, path)


# ==================================================
# SERVER CONFIGURATION STORAGE
# ==================================================

def load_server_configs():
    data = read_json(SERVER_CONFIG_FILE, {})
    return data if isinstance(data, dict) else {}


def save_server_configs(data):
    write_json(SERVER_CONFIG_FILE, data)


def get_server_config(guild_id):
    all_configs = load_server_configs()
    saved = all_configs.get(str(guild_id), {})

    config = json.loads(json.dumps(DEFAULT_CONFIG))

    if isinstance(saved, dict):
        config.update(saved)

        saved_punishments = saved.get("punishment_roles", {})

        if isinstance(saved_punishments, dict):
            config["punishment_roles"].update(saved_punishments)

    return config


def get_config(guild_id):
    """Backward-compatible alias for the server configuration getter."""
    return get_server_config(guild_id)


def set_server_config_value(guild_id, key, value):
    all_configs = load_server_configs()

    server = all_configs.setdefault(str(guild_id), {})
    server[key] = value

    save_server_configs(all_configs)


def set_config_value(guild_id, key, value):
    """Backward-compatible setter used by the /config commands."""
    set_server_config_value(guild_id, key, value)


def get_configured_roles(guild_id, key):
    values = get_server_config(guild_id).get(key, [])

    if not isinstance(values, list):
        return []

    result = []

    for value in values:
        try:
            result.append(int(value))
        except (TypeError, ValueError):
            continue

    return result


def member_has_configured_role(member, key):
    if not isinstance(member, discord.Member):
        return False

    allowed_roles = set(
        get_configured_roles(member.guild.id, key)
    )

    return any(
        role.id in allowed_roles
        for role in member.roles
    )


def get_configured_channel(guild, key):
    if guild is None:
        return None

    channel_id = get_server_config(guild.id).get(key)

    if not channel_id:
        return None

    try:
        return guild.get_channel(int(channel_id))
    except (TypeError, ValueError):
        return None


def get_configured_punishment_role(guild, punishment):
    config = get_server_config(guild.id)

    role_id = config.get("punishment_roles", {}).get(punishment)

    if not role_id:
        return None

    try:
        return guild.get_role(int(role_id))
    except (TypeError, ValueError):
        return None


def get_promotion_roles(guild):
    role_ids = get_configured_roles(
        guild.id,
        "promotion_ladder"
    )

    roles = [
        guild.get_role(role_id)
        for role_id in role_ids
    ]

    roles = [role for role in roles if role is not None]

    # Preserve the configured order.
    return roles


# ==================================================
# PERMISSION HELPERS
# ==================================================

def has_role(member, role_id):
    if not isinstance(member, discord.Member) or not role_id:
        return False

    try:
        role_id = int(role_id)
    except (TypeError, ValueError):
        return False

    return any(
        role.id == role_id
        for role in member.roles
    )


def is_management(member):
    return member_has_configured_role(
        member,
        "promotion_permissions"
    )


def can_issue_infractions(member, guild=None):
    return member_has_configured_role(
        member,
        "infraction_permissions"
    )


def can_promote(member, guild=None):
    return member_has_configured_role(
        member,
        "promotion_permissions"
    )


def can_void(member, guild=None):
    return member_has_configured_role(
        member,
        "void_permissions"
    )


def can_review_appeals(member, guild=None):
    return member_has_configured_role(
        member,
        "appeal_accept_permissions"
    )


def can_approve_partnerships(member, guild=None):
    return member_has_configured_role(
        member,
        "partnership_approval_permissions"
    )


def can_manage_discord_security(member, guild=None):
    return member_has_configured_role(
        member,
        "role_bypass_roles"
    )


def can_add_bots(member, guild=None):
    return member_has_configured_role(
        member,
        "bot_bypass_roles"
    )


# ==================================================
# SECURITY SUSPENSION STORAGE
# ==================================================

def load_security_suspensions():
    data = read_json(SECURITY_FILE, {})
    return data if isinstance(data, dict) else {}


def save_security_suspensions(data):
    write_json(SECURITY_FILE, data)


def security_member_key(guild_id, member_id):
    return f"{guild_id}:{member_id}"


def get_security_suspension(guild_id, member_id):
    data = load_security_suspensions()

    return data.get(
        security_member_key(guild_id, member_id)
    )


def save_security_suspension(
    guild_id,
    member_id,
    role_ids,
    reason,
    moderator_id=None
):
    data = load_security_suspensions()

    key = security_member_key(guild_id, member_id)

    data[key] = {
        "guild_id": guild_id,
        "member_id": member_id,
        "original_roles": list(dict.fromkeys(role_ids)),
        "reason": reason,
        "moderator_id": moderator_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "restoration_pending": True,
    }

    save_security_suspensions(data)


def delete_security_suspension(guild_id, member_id):
    data = load_security_suspensions()

    key = security_member_key(guild_id, member_id)

    if key in data:
        del data[key]
        save_security_suspensions(data)


# ==================================================
# CASE STORAGE
# ==================================================

def load_cases():
    data = read_json(CASE_FILE, [])

    if isinstance(data, dict):
        cases = data.get("cases", [])
        return cases if isinstance(cases, list) else []

    return data if isinstance(data, list) else []


def save_cases(cases):
    next_case = max(
        [
            int(case.get("id", 0))
            for case in cases
        ],
        default=0
    ) + 1

    write_json(
        CASE_FILE,
        {
            "next_case": next_case,
            "cases": cases
        }
    )


def create_case(
    case_type,
    member,
    moderator,
    reason,
    details=None,
    expires_at=None,
    punishment_role_id=None,
    roles_to_restore=None,
    guild_id=None
):
    cases = load_cases()

    case_id = max(
        [
            int(case.get("id", 0))
            for case in cases
        ],
        default=0
    ) + 1

    case = {
        "id": case_id,
        "case_id": case_id,
        "case_number": case_id,
        "guild_id": guild_id or member.guild.id,
        "type": case_type,
        "member_id": member.id,
        "member_name": str(member),
        "moderator_id": moderator.id,
        "moderator_name": str(moderator),
        "reason": reason,
        "details": details or "",
        "date": datetime.now(timezone.utc).isoformat(),
        "void": False,
        "voided": False,
        "appeal": None,
        "expires_at": expires_at,
        "punishment_role_id": punishment_role_id,
        "expired": False,
        "expired_at": None,
        "role_removed": False,
        "roles_to_restore": roles_to_restore or [],
    }

    cases.append(case)
    save_cases(cases)

    return case


def parse_expiration(value):
    if not value:
        return None

    try:
        expiration = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if expiration.tzinfo is None:
            expiration = expiration.replace(
                tzinfo=timezone.utc
            )

        return expiration

    except (ValueError, AttributeError, TypeError):
        return None


# ==================================================
# WEEKLY QUOTA STORAGE
# ==================================================

def get_week_start():
    now = datetime.now(timezone.utc)

    days_since_sunday = (now.weekday() + 1) % 7
    sunday = now - timedelta(days=days_since_sunday)

    return sunday.date().isoformat()


def load_weekly_quota():
    current_week = get_week_start()
    data = read_json(WEEKLY_QUOTA_FILE, {})

    if (
        not isinstance(data, dict)
        or data.get("week_start") != current_week
    ):
        data = {
            "week_start": current_week,
            "counts": {}
        }

    if not isinstance(data.get("counts"), dict):
        data["counts"] = {}

    return data


def save_weekly_quota(data):
    write_json(WEEKLY_QUOTA_FILE, data)


def add_weekly_message(guild_id, member_id):
    data = load_weekly_quota()

    server_counts = data["counts"].setdefault(
        str(guild_id),
        {}
    )

    member_id = str(member_id)

    server_counts[member_id] = int(
        server_counts.get(member_id, 0)
    ) + 1

    save_weekly_quota(data)


def get_weekly_message_count(guild_id, member_id):
    data = load_weekly_quota()

    return int(
        data["counts"]
        .get(str(guild_id), {})
        .get(str(member_id), 0)
    )
# ==================================================
# AUTOMATIC PUNISHMENT EXPIRATION
# ==================================================

@tasks.loop(minutes=1)
async def expire_punishments():
    cases = load_cases()
    now = datetime.now(timezone.utc)
    changed = False

    for case in cases:
        if case.get("type") != "Infraction":
            continue

        if case.get("expired") or case.get("voided") or case.get("void"):
            continue

        expiration = parse_expiration(case.get("expires_at"))
        if expiration is None or expiration > now:
            continue

        try:
            guild = bot.get_guild(int(case.get("guild_id", 0)))
            if guild is None:
                continue

            member = await guild.fetch_member(int(case.get("member_id", 0)))
            punishment_role_id = case.get("punishment_role_id")

            if punishment_role_id:
                role = guild.get_role(int(punishment_role_id))
                if role and role in member.roles:
                    await member.remove_roles(
                        role, reason="Georgia Systems punishment expired"
                    )

            restored_roles = []
            bot_member = guild.me
            for role_id in case.get("roles_to_restore", []):
                role = guild.get_role(int(role_id))
                if (
                    role
                    and bot_member
                    and not role.is_default()
                    and role < bot_member.top_role
                    and role not in member.roles
                ):
                    restored_roles.append(role)

            if restored_roles:
                await member.add_roles(
                    *restored_roles,
                    reason="Georgia Systems punishment expired"
                )

            case["expired"] = True
            case["expired_at"] = now.isoformat()
            case["status"] = "Expired"
            changed = True
            print(f"[Georgia Systems] Expired case #{case.get('case_id', case.get('id'))}")

        except discord.NotFound:
            # Member or guild object no longer exists; leave the case unchanged.
            continue
        except discord.Forbidden:
            print(f"[Georgia Systems] Missing permissions while expiring case #{case.get('id')}")
        except discord.HTTPException as error:
            print(f"[Georgia Systems] Expiration error for case #{case.get('id')}: {error}")
        except (TypeError, ValueError) as error:
            print(f"[Georgia Systems] Invalid expiration data for case #{case.get('id')}: {error}")

    if changed:
        save_cases(cases)


@expire_punishments.before_loop
async def before_expire_punishments():
    await bot.wait_until_ready()


# ==================================================
# BOT SETUP AND COMMON HELPERS
# ==================================================

intents = discord.Intents.default()
intents.members = True
intents.message_content = True
intents.guilds = True

class GeorgiaSystemsBot(commands.Bot):
    async def setup_hook(self):
        # Register persistent views after all classes are loaded.
        self.add_view(AppealReviewView())
        self.add_view(PartnershipReviewView())
        self.add_view(TicketControlsView())
        self.add_view(CloseRequestView())
        self.add_view(ApplicationReviewView())
        for guild_id, saved_config in load_server_configs().items():
            for app in (saved_config.get("applications", []) if isinstance(saved_config, dict) else []):
                if app.get("id"):
                    self.add_view(ApplicationPanelView(int(guild_id), str(app["id"])))
        for guild_id, saved_config in load_server_configs().items():
            categories = saved_config.get("ticket_categories", {}) if isinstance(saved_config, dict) else {}
            if categories:
                self.add_view(TicketPanelView(int(guild_id), categories))

        if not expire_punishments.is_running():
            expire_punishments.start()
        if not ticket_inactivity_monitor.is_running():
            ticket_inactivity_monitor.start()
        if not getattr(self, "_erlc_expiry_task_started", False):
            self._erlc_expiry_task_started = True
            self.loop.create_task(_erlc_expiry_worker())

    async def on_ready(self):
        # Always refresh guild command registrations on startup so newly added
        # commands (including /ticket and /ticketmanage) are published.
        for guild in self.guilds:
            try:
                self.tree.clear_commands(guild=guild)
                self.tree.copy_global_to(guild=guild)
                synced = await self.tree.sync(guild=guild)
                names = ", ".join(command.name for command in synced)
                print(
                    f"[Georgia Systems] Synced {len(synced)} commands to "
                    f"{guild.name} ({guild.id}): {names}"
                )
            except discord.HTTPException as error:
                print(
                    f"[Georgia Systems] FAILED syncing commands to "
                    f"{guild.name} ({guild.id}): {error}"
                )

        # Clear only the remote global registrations to avoid duplicate entries.
        # Restore local definitions afterward so they can be copied to new guilds.
        local_global_commands = self.tree.get_commands()
        try:
            self.tree.clear_commands(guild=None)
            await self.tree.sync()
        except discord.HTTPException as error:
            print(f"[Georgia Systems] Failed clearing global command registrations: {error}")
        finally:
            for command in local_global_commands:
                try:
                    self.tree.add_command(command)
                except app_commands.CommandAlreadyRegistered:
                    pass

    async def on_guild_join(self, guild):
        try:
            self.tree.clear_commands(guild=guild)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            print(
                f"[Georgia Systems] Synced {len(synced)} commands to newly joined "
                f"server {guild.name} ({guild.id})."
            )
        except discord.HTTPException as error:
            print(
                f"[Georgia Systems] FAILED syncing commands to new server "
                f"{guild.name} ({guild.id}): {error}"
            )


bot = GeorgiaSystemsBot(
    command_prefix="!",
    intents=intents
)

bot.commands_synced = False


async def send_log(guild, channel_key, embed):
    channel = get_configured_channel(guild, channel_key)

    if channel is None:
        return False

    try:
        await channel.send(embed=embed)
        return True
    except discord.HTTPException:
        return False


def make_embed(title, description, color=discord.Color.blurple()):
    return discord.Embed(
        title=title,
        description=description,
        color=color,
        timestamp=datetime.now(timezone.utc)
    )


def bot_can_manage_role(guild, role):
    if role is None:
        return False

    bot_member = guild.me

    if bot_member is None:
        return False

    return (
        bot_member.guild_permissions.manage_roles
        and role < bot_member.top_role
        and not role.is_default()
        and not role.managed
    )


async def safe_add_roles(member, roles, reason=None):
    added = []

    for role in roles:
        if role in member.roles:
            continue

        if not bot_can_manage_role(member.guild, role):
            continue

        try:
            await member.add_roles(role, reason=reason)
            added.append(role)
        except discord.HTTPException:
            continue

    return added


async def safe_remove_roles(member, roles, reason=None):
    removed = []

    for role in roles:
        if role not in member.roles:
            continue

        if not bot_can_manage_role(member.guild, role):
            continue

        try:
            await member.remove_roles(role, reason=reason)
            removed.append(role)
        except discord.HTTPException:
            continue

    return removed


async def respond_error(interaction, message):
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


async def respond_success(interaction, message):
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


# ==================================================
# WEEKLY MESSAGE TRACKER
# ==================================================

@bot.event
async def on_message(message):

    # Ignore messages from bots
    if message.author.bot:
        return

    # Application answers are collected in DMs; handle them before guild-only features.
    if message.guild is None:
        matching = [(key, value) for key, value in application_sessions.items() if key[1] == message.author.id]
        if not matching:
            return
        key, session = matching[0]
        answer = (message.content or "").strip()
        if not answer:
            return
        if answer.lower() == "cancel":
            application_sessions.pop(key, None)
            return await message.reply("Your application has been cancelled. You can start again from the application panel.")
        session["answers"].append(answer[:1800])
        session["index"] += 1
        if session["index"] < len(session["questions"]):
            question_index = session["index"]
            return await message.reply(f"**Question {question_index + 1}/{len(session['questions'])}:**\n{session['questions'][question_index]}")
        application_sessions.pop(key, None)
        guild = bot.get_guild(int(session["guild_id"]))
        cfg = get_server_config(session["guild_id"])
        review_channel = guild.get_channel(int(cfg.get("application_review_channel") or 0)) if guild and cfg.get("application_review_channel") else None
        if not isinstance(review_channel, discord.TextChannel):
            return await message.reply("Your answers were received, but the review channel is unavailable. Please contact server staff.")
        data = load_application_data()
        submission_id = str(discord.utils.time_snowflake(discord.utils.utcnow()))
        submission = {"id": submission_id, "guild_id": int(session["guild_id"]), "applicant_id": message.author.id, "application_name": session["app_name"], "questions": session["questions"], "answers": session["answers"], "status": "Pending", "submitted_at": datetime.now(timezone.utc).isoformat()}
        data["submissions"][submission_id] = submission
        save_application_data(data)
        embed = discord.Embed(title=f"New Application | {session['app_name']}", color=discord.Color.gold(), timestamp=datetime.now(timezone.utc))
        embed.add_field(name="Applicant", value=f"{message.author.mention} (`{message.author.id}`)", inline=False)
        for index, question in enumerate(session["questions"]):
            answer_value = session["answers"][index] if index < len(session["answers"]) else "No answer"
            embed.add_field(name=f"{index + 1}. {str(question)[:250]}", value=str(answer_value)[:1000], inline=False)
        embed.set_footer(text=f"Submission ID: {submission_id} • Pending review")
        await review_channel.send(embed=embed, view=ApplicationReviewView())
        return await message.reply("Your application has been submitted successfully. Staff will review it and DM you their decision.")

    # ER:LC management prefix commands (:promote, :demote, :infraction issue)
    if message.guild and message.content.startswith(":"):
        handled = await handle_erlc_prefix(message)
        if handled:
            return

    try:
        # Get this server's configuration
        config = get_config(message.guild.id)

        # Get configured weekly quota roles
        quota_role_ids = config.get("weekly_quota_role")

        # Support either one role ID or multiple role IDs
        if quota_role_ids is not None:

            if not isinstance(quota_role_ids, list):
                quota_role_ids = [quota_role_ids]

            quota_roles = []

            # Convert configured IDs into Discord roles
            for role_id in quota_role_ids:
                try:
                    role = message.guild.get_role(int(role_id))

                    if role is not None:
                        quota_roles.append(role)

                except (TypeError, ValueError):
                    continue

            # Check whether the member has at least one quota role
            member_has_quota_role = any(
                role in message.author.roles
                for role in quota_roles
            )

            # Count the message if the member qualifies
            if member_has_quota_role:
                add_weekly_message(
                    message.guild.id,
                    message.author.id
                )

    except Exception as error:
        print(
            f"[WEEKLY TRACKER ERROR] "
            f"Guild: {message.guild.id} | "
            f"Member: {message.author.id} | "
            f"Error: {error}"
        )

    # Update inactivity tracking whenever a human sends a message in an open ticket.
    try:
        if isinstance(message.channel, discord.TextChannel):
            ticket_data = load_tickets()
            ticket_record = ticket_data.get(str(message.channel.id))
            if isinstance(ticket_record, dict) and not ticket_record.get("closed"):
                ticket_record["last_activity_at"] = datetime.now(timezone.utc).isoformat()
                ticket_record["reminder_sent"] = False
                ticket_data[str(message.channel.id)] = ticket_record
                save_tickets(ticket_data)
    except Exception as error:
        print(f"[Georgia Systems] Ticket activity update failed: {error}")

    # Keep prefix commands working
    await bot.process_commands(message)
# ==================================================
# PROMOTION COMMAND
# ==================================================

staff_group = app_commands.Group(
    name="staff",
    description="Staff management commands"
)


@staff_group.command(
    name="promote",
    description="Promote a staff member"
)
@app_commands.describe(
    member="Staff member to promote",
    role="Promotion rank role to assign",
    reason="Reason for the promotion"
)
async def staff_promote(
    interaction: discord.Interaction,
    member: discord.Member,
    role: discord.Role,
    reason: str
):
    if not can_promote(interaction.user, interaction.guild):
        return await respond_error(
            interaction,
            "You do not have permission to promote staff."
        )

    if member.bot:
        return await respond_error(
            interaction,
            "Bots cannot be promoted."
        )

    promotion_roles = get_promotion_roles(interaction.guild)

    if role not in promotion_roles:
        return await respond_error(
            interaction,
            "That role is not in the configured promotion ladder. Add it with `/config promotion_add` first."
        )

    current_role = next(
        (rank for rank in sorted(promotion_roles, key=lambda item: item.position, reverse=True)
         if rank in member.roles),
        None
    )
    next_role = role

    if not bot_can_manage_role(interaction.guild, next_role):
        return await respond_error(
            interaction,
            f"I cannot manage {next_role.mention}. Move my bot role above it."
        )

    await interaction.response.defer(ephemeral=True)

    # Assign exactly the rank selected by the staff member issuing the promotion.
    roles_to_remove = []

    try:
        if next_role not in member.roles:
            await member.add_roles(
                next_role,
                reason=f"Georgia Systems promotion by {interaction.user}"
            )

    except discord.HTTPException:
        return await interaction.followup.send(
            "I couldn't update the member's roles. Check my role hierarchy and permissions.",
            ephemeral=True
        )

    case = create_case(
        "Promotion",
        member,
        interaction.user,
        reason,
        f"Promoted to {next_role.name}",
        None,
        next_role.id,
        [role.id for role in roles_to_remove],
        guild_id=interaction.guild.id
    )

    embed = make_embed(
        "Staff Promotion",
        (
            f"**Member:** {member.mention}\n"
            f"**Promoted to:** {next_role.mention}\n"
            f"**Previous rank:** {current_role.mention if current_role else 'None'}\n"
            f"**Promoted by:** {interaction.user.mention}\n"
            f"**Reason:** {reason}\n"
            f"**Case ID:** `{case['case_id']}`"
        ),
        discord.Color.green()
    )

    await send_log(
        interaction.guild,
        "promotion_log_channel",
        embed
    )

    try:
        await member.send(
            embed=make_embed(
                "Staff Promotion",
                f"You have been promoted in **{interaction.guild.name}**.\n"
                f"**Your new role:** {next_role.name}\n"
                f"**Reason:** {reason}",
                discord.Color.green()
            )
        )
    except (discord.Forbidden, discord.HTTPException):
        # Closed DMs must never prevent the promotion or its audit log.
        pass

    await interaction.followup.send(
        f"Successfully promoted {member.mention} to {next_role.mention}.",
        ephemeral=True
    )


bot.tree.add_command(staff_group)


# ==================================================
# INFRACTION COMMAND
# ==================================================

infraction_group = app_commands.Group(
    name="infraction",
    description="Infraction management"
)


@infraction_group.command(
    name="issue",
    description="Issue a Infraction"
)
@app_commands.describe(
    member="Member receiving the infraction",
    punishment="Punishment to issue",
    reason="Reason for the punishment",
    details="Additional information",
    duration="Required only for suspensions",
    rank_role="Rank role to promote/demote the member to"
)
@app_commands.choices(
    punishment=[
        app_commands.Choice(name="Warning", value="Warning"),
        app_commands.Choice(name="Strike 1", value="Strike 1"),
        app_commands.Choice(name="Strike 2", value="Strike 2"),
        app_commands.Choice(name="Strike 3", value="Strike 3"),
        app_commands.Choice(name="Suspension", value="Suspension"),
        app_commands.Choice(name="Demotion", value="Demotion"),
        app_commands.Choice(name="Termination", value="Termination")
    ],
    duration=[
        app_commands.Choice(name="1 Hour", value="1h"),
        app_commands.Choice(name="6 Hours", value="6h"),
        app_commands.Choice(name="12 Hours", value="12h"),
        app_commands.Choice(name="1 Day", value="1d"),
        app_commands.Choice(name="3 Days", value="3d"),
        app_commands.Choice(name="7 Days", value="7d"),
        app_commands.Choice(name="30 Days", value="30d")
    ]
)
async def infraction_issue(
    interaction: discord.Interaction,
    member: discord.Member,
    punishment: app_commands.Choice[str],
    reason: str,
    details: str = "None",
    duration: app_commands.Choice[str] = None,
    rank_role: discord.Role = None
):
    if not can_issue_infractions(interaction.user, interaction.guild):
        return await respond_error(
            interaction,
            "You do not have permission to issue infractions."
        )

    punishment_name = punishment.value

    if punishment_name == "Suspension" and duration is None:
        return await respond_error(
            interaction,
            "You must select a duration for a suspension."
        )

    if punishment_name != "Suspension" and duration is not None:
        return await respond_error(
            interaction,
            "A duration is only used for suspensions."
        )

    if rank_role is not None and punishment_name != "Demotion":
        return await respond_error(
            interaction,
            "The rank_role option is only used for demotions."
        )

    config = get_config(interaction.guild.id)
    punishment_role = get_configured_punishment_role(
        interaction.guild,
        punishment_name
    )
    punishment_role_id = punishment_role.id if punishment_role else None

    expires_at = None

    if punishment_name == "Suspension":
        expires_at = (
            datetime.now(timezone.utc)
            + PUNISHMENT_DURATIONS[duration.value]
        ).isoformat()

        if punishment_role_id is None:
            return await respond_error(
                interaction,
                "A Suspension role has not been configured. Use `/config punishment_role`."
            )

    if punishment_name in {"Strike 1", "Strike 2", "Strike 3"}:
        if punishment_role_id is None:
            return await respond_error(
                interaction,
                f"The {punishment_name} role has not been configured."
            )

    await interaction.response.defer(ephemeral=True)

    roles_to_restore = []

    if punishment_name == "Suspension":
        suspended_role = punishment_role

        if suspended_role is None:
            return await interaction.followup.send(
                "The configured Suspension role no longer exists.",
                ephemeral=True
            )

        roles_to_restore = [
            role.id for role in member.roles
            if not role.is_default()
            and role.id != suspended_role.id
            and role.id not in config.get("bot_bypass_roles", [])
        ]

        try:
            removable_roles = [
                role for role in member.roles
                if not role.is_default()
                and role != suspended_role
                and bot_can_manage_role(interaction.guild, role)
            ]

            if removable_roles:
                await member.remove_roles(
                    *removable_roles,
                    reason="Georgia Systems suspension"
                )

            await member.add_roles(
                suspended_role,
                reason="Georgia Systems suspension"
            )

        except discord.HTTPException:
            return await interaction.followup.send(
                "I couldn't apply the suspension. Check my role permissions and hierarchy.",
                ephemeral=True
            )

    elif punishment_name in {"Strike 1", "Strike 2", "Strike 3"}:
        role = punishment_role

        if role is None or not bot_can_manage_role(interaction.guild, role):
            return await interaction.followup.send(
                "I cannot manage the configured strike role.",
                ephemeral=True
            )

        try:
            await member.add_roles(
                role,
                reason=f"Georgia Systems {punishment_name}"
            )
        except discord.HTTPException:
            return await interaction.followup.send(
                "I couldn't apply the strike role.",
                ephemeral=True
            )

    elif punishment_name == "Demotion":
        promotion_roles = get_promotion_roles(interaction.guild)

        if rank_role is None:
            return await interaction.followup.send(
                "Choose the rank role to demote the member to in the `rank_role` option.",
                ephemeral=True
            )

        if rank_role not in promotion_roles:
            return await interaction.followup.send(
                "The selected role is not in the configured promotion ladder. Add it with `/config promotion_add` first.",
                ephemeral=True
            )

        if rank_role not in member.roles:
            # The chosen destination rank is granted after higher ranks are removed.
            pass

        higher_roles = [
            role for role in promotion_roles
            if role.position > rank_role.position and role in member.roles
        ]
        unmanageable = [role for role in higher_roles if not bot_can_manage_role(interaction.guild, role)]

        if not bot_can_manage_role(interaction.guild, rank_role) or unmanageable:
            return await interaction.followup.send(
                "I cannot manage the selected rank or one of the higher roles. Move my bot role above those roles.",
                ephemeral=True
            )

        roles_to_restore = [role.id for role in higher_roles]

        try:
            if higher_roles:
                await member.remove_roles(
                    *higher_roles,
                    reason=f"Georgia Systems demotion to {rank_role.name}"
                )
            if rank_role not in member.roles:
                await member.add_roles(
                    rank_role,
                    reason=f"Georgia Systems demotion to {rank_role.name}"
                )
        except discord.HTTPException:
            return await interaction.followup.send(
                "I couldn't apply the demotion.",
                ephemeral=True
            )

        punishment_role_id = rank_role.id

        try:
            await member.send(
                embed=make_embed(
                    "Staff Demotion",
                    f"You have been demoted in **{interaction.guild.name}**.\n"
                    f"**Your updated role:** {rank_role.name}\n"
                    f"**Reason:** {reason}",
                    discord.Color.orange()
                )
            )
        except (discord.Forbidden, discord.HTTPException):
            # Complete and log the demotion even if the member's DMs are closed.
            pass

    elif punishment_name == "Termination":
        promotion_roles = get_promotion_roles(interaction.guild)
        if punishment_role is None:
            return await interaction.followup.send(
                "A Termination role has not been configured. Set it in `/config` → Punishment Roles.",
                ephemeral=True
            )
        if not bot_can_manage_role(interaction.guild, punishment_role):
            return await interaction.followup.send(
                "I cannot manage the configured Termination role. Move my bot role above it.",
                ephemeral=True
            )

        try:
            roles_to_remove = [
                role for role in promotion_roles
                if role in member.roles
                and bot_can_manage_role(interaction.guild, role)
            ]
            # Keep removed staff ranks in the case so /void can restore them.
            roles_to_restore = [role.id for role in roles_to_remove]

            if roles_to_remove:
                await member.remove_roles(
                    *roles_to_remove,
                    reason="Georgia Systems termination"
                )
            if punishment_role not in member.roles:
                await member.add_roles(
                    punishment_role,
                    reason="Georgia Systems termination"
                )

        except discord.HTTPException:
            return await interaction.followup.send(
                "I couldn't remove the member's promotion roles.",
                ephemeral=True
            )

    case = create_case(
        "Infraction",
        member,
        interaction.user,
        reason,
        details,
        expires_at,
        punishment_role_id,
        roles_to_restore,
        guild_id=interaction.guild.id
    )

    embed = make_embed(
        "Infraction",
        (
            f"**Member:** {member.mention}\n"
            f"**Punishment:** {punishment_name}\n"
            f"**Issued by:** {interaction.user.mention}\n"
            f"**Reason:** {reason}\n"
            f"**Details:** {details}\n"
            f"**Duration:** {duration.name if duration else 'Permanent / Not required'}\n"
            f"**Case ID:** `{case['case_id']}`"
        ),
        discord.Color.red()
    )

    await send_log(
        interaction.guild,
        "infraction_log_channel",
        embed
    )

    # Notify the member privately. A closed DM must not undo the infraction,
    # role assignment, case record, or staff log.
    try:
        duration_text = duration.name if duration else "N/A"
        reason_text = reason or "N/A"
        details_text = details or "N/A"
        await member.send(
            embed=make_embed(
                "Infraction Notice",
                (
                    f"You have received **{punishment_name}** in **{interaction.guild.name}**.\\n"
                    f"**Reason:** {reason_text}\\n"
                    f"**Details:** {details_text}\\n"
                    f"**Duration:** {duration_text}\\n"
                    f"**Case ID:** `{case['case_id']}`"
                ),
                discord.Color.red()
            )
        )
    except (discord.Forbidden, discord.HTTPException):
        pass

    await interaction.followup.send(
        f"Successfully issued **{punishment_name}** to {member.mention}. Case ID: `{case['case_id']}`",
        ephemeral=True
    )


bot.tree.add_command(infraction_group)
# ==================================================
# WEEKLY QUOTA COMMAND
# ==================================================

weekly_group = app_commands.Group(
    name="weekly",
    description="Weekly staff activity"
)


@weekly_group.command(
    name="quota",
    description="View the weekly message quota leaderboard"
)
async def weekly_quota(interaction: discord.Interaction):
    guild = interaction.guild
    config = get_config(guild.id)
    quota_role_id = config.get("weekly_quota_role")
    required_messages = max(1, int(config.get("weekly_quota_amount", WEEKLY_QUOTA) or WEEKLY_QUOTA))

    if not quota_role_id:
        return await respond_error(
            interaction,
            "The weekly quota role has not been configured."
        )

    quota_role = guild.get_role(int(quota_role_id))

    if quota_role is None:
        return await respond_error(
            interaction,
            "The configured weekly quota role no longer exists."
        )

    members = [
        member for member in quota_role.members
        if not member.bot
    ]

    members.sort(
        key=lambda member: get_weekly_message_count(
            guild.id,
            member.id
        ),
        reverse=True
    )

    embed = make_embed(
        "Weekly Staff Quota",
        f"Required messages: **{required_messages}**",
        discord.Color.blurple()
    )

    if not members:
        embed.description += "\n\nNo members currently have the quota role."
    else:
        lines = []

        for index, member in enumerate(members[:20], start=1):
            count = get_weekly_message_count(guild.id, member.id)
            status = "Complete" if count >= required_messages else "In progress"

            lines.append(
                f"**{index}.** {member.mention} — `{count}/{required_messages}` — {status}"
            )

        embed.add_field(
            name="Leaderboard",
            value="\n".join(lines),
            inline=False
        )

    await interaction.response.send_message(
        embed=embed,
        ephemeral=True
    )


bot.tree.add_command(weekly_group)


# ==================================================
# CASE HISTORY COMMAND
# ==================================================

@bot.tree.command(
    name="history",
    description="View a member's Georgia Systems case history"
)
@app_commands.describe(
    member="Member whose history you want to view"
)
async def history_command(
    interaction: discord.Interaction,
    member: discord.Member
):
    if not can_void(interaction.user, interaction.guild):
        return await respond_error(
            interaction,
            "You do not have permission to view case history."
        )

    cases = load_cases()

    member_cases = [
        case for case in cases
        if str(case.get("guild_id")) == str(interaction.guild.id)
        and str(case.get("member_id")) == str(member.id)
    ]

    member_cases.sort(
        key=lambda case: case.get("created_at", ""),
        reverse=True
    )

    embed = make_embed(
        f"Case History — {member}",
        f"Total cases: **{len(member_cases)}**",
        discord.Color.blurple()
    )

    if not member_cases:
        embed.description += "\n\nNo cases were found for this member."
    else:
        for case in member_cases[:10]:
            status = (
                "Voided" if case.get("voided")
                else "Expired" if case.get("expired")
                else "Active"
            )

            embed.add_field(
                name=f"Case {case.get('case_id', 'Unknown')} — {status}",
                value=(
                    f"**Type:** {case.get('case_type', 'Unknown')}\n"
                    f"**Punishment:** {case.get('punishment', 'Unknown')}\n"
                    f"**Reason:** {case.get('reason', 'None')}\n"
                    f"**Details:** {case.get('details', 'None')}"
                ),
                inline=False
            )

    await interaction.response.send_message(
        embed=embed,
        ephemeral=True
    )


# ==================================================
# VOID CASE COMMAND
# ==================================================

@bot.tree.command(
    name="void",
    description="Void a case and restore the member's saved roles."
)
@app_commands.describe(
    case_number="The ID of the case you want to void",
    reason="Why this case is being voided"
)
async def void_case(
    interaction: discord.Interaction,
    case_number: int,
    reason: str
):

    # ----------------------------------------------
    # BASIC CHECKS
    # ----------------------------------------------

    if interaction.guild is None:
        await interaction.response.send_message(
            "This command can only be used inside a server.",
            ephemeral=True
        )
        return

    if not can_void(interaction.user):
        await interaction.response.send_message(
            "You do not have permission to void cases.",
            ephemeral=True
        )
        return

    await interaction.response.defer(ephemeral=True)

    guild = interaction.guild

    # ----------------------------------------------
    # FIND CASE
    # ----------------------------------------------

    cases = load_cases()

    case = None

    if isinstance(cases, dict):
        case = cases.get(str(case_number))

        if case is None:
            for stored_case in cases.values():
                if isinstance(stored_case, dict):
                    stored_id = stored_case.get(
                        "id",
                        stored_case.get("case_id")
                    )

                    if str(stored_id) == str(case_number):
                        case = stored_case
                        break

    elif isinstance(cases, list):
        for stored_case in cases:
            if isinstance(stored_case, dict):
                stored_id = stored_case.get(
                    "id",
                    stored_case.get("case_id")
                )

                if str(stored_id) == str(case_number):
                    case = stored_case
                    break

    if case is None:
        await interaction.followup.send(
            f"Case `{case_number}` could not be found.",
            ephemeral=True
        )
        return

    # ----------------------------------------------
    # CHECK CASE STATUS
    # ----------------------------------------------

    if case.get("voided", False):
        await interaction.followup.send(
            "This case has already been voided.",
            ephemeral=True
        )
        return

    if str(case.get("status", "")).lower() == "voided":
        await interaction.followup.send(
            "This case has already been voided.",
            ephemeral=True
        )
        return

    # ----------------------------------------------
    # FIND MEMBER
    # ----------------------------------------------

    member_id = case.get("member_id")

    if not member_id:
        await interaction.followup.send(
            "This case does not contain a member ID.",
            ephemeral=True
        )
        return

    member = guild.get_member(int(member_id))

    if member is None:
        try:
            member = await guild.fetch_member(int(member_id))
        except discord.NotFound:
            await interaction.followup.send(
                "The member from this case is no longer in the server. "
                "The case can be voided, but their roles cannot be restored "
                "until they rejoin.",
                ephemeral=True
            )
            return
        except discord.HTTPException:
            await interaction.followup.send(
                "I couldn't retrieve the member. Please try again.",
                ephemeral=True
            )
            return

    # ----------------------------------------------
    # CHECK BOT PERMISSIONS
    # ----------------------------------------------

    if not guild.me.guild_permissions.manage_roles:
        await interaction.followup.send(
            "I need the **Manage Roles** permission to restore roles.",
            ephemeral=True
        )
        return

    bot_top_role = guild.me.top_role

    # ----------------------------------------------
    # RESTORE SAVED ROLES
    # ----------------------------------------------

    restoration_notes = []

    roles_to_restore = case.get(
        "roles_to_restore",
        case.get("roles_to_restore_on_void", [])
    )

    punishment_role_id = case.get("punishment_role_id")

    roles_to_add = []

    for role_id in roles_to_restore:
        try:
            role = guild.get_role(int(role_id))
        except (TypeError, ValueError):
            continue

        if role is None:
            restoration_notes.append(
                f"Role `{role_id}` no longer exists."
            )
            continue

        if role.is_default():
            continue

        if role >= bot_top_role:
            restoration_notes.append(
                f"Could not restore **{role.name}** because it is "
                "above my highest role."
            )
            continue

        if role not in member.roles and role not in roles_to_add:
            roles_to_add.append(role)

    # ----------------------------------------------
    # REMOVE PUNISHMENT ROLE
    # ----------------------------------------------

    punishment_role_removed = False

    if punishment_role_id:
        try:
            punishment_role = guild.get_role(
                int(punishment_role_id)
            )
        except (TypeError, ValueError):
            punishment_role = None

        if punishment_role is not None:
            if punishment_role in member.roles:
                if punishment_role < bot_top_role:
                    try:
                        await member.remove_roles(
                            punishment_role,
                            reason=f"Case #{case_number} voided"
                        )
                        punishment_role_removed = True
                    except discord.HTTPException:
                        restoration_notes.append(
                            f"Could not remove punishment role "
                            f"**{punishment_role.name}**."
                        )
                else:
                    restoration_notes.append(
                        f"Could not remove **{punishment_role.name}** "
                        "because it is above my highest role."
                    )

    # ----------------------------------------------
    # ADD RESTORED ROLES
    # ----------------------------------------------

    if roles_to_add:
        try:
            await member.add_roles(
                *roles_to_add,
                reason=f"Case #{case_number} voided"
            )

            restoration_notes.append(
                "Restored: " + ", ".join(
                    role.name for role in roles_to_add
                )
            )

        except discord.HTTPException:
            restoration_notes.append(
                "Discord rejected the role restoration. "
                "Check my role hierarchy and permissions."
            )

    # ----------------------------------------------
    # UPDATE CASE
    # ----------------------------------------------

    case["voided"] = True
    case["status"] = "Voided"
    case["voided_by"] = interaction.user.id
    case["void_reason"] = reason
    case["voided_at"] = datetime.now(timezone.utc).isoformat()
    case["roles_restored_on_void"] = [
        role.id for role in roles_to_add
    ]
    case["punishment_role_removed_on_void"] = (
        punishment_role_removed
    )

    save_cases(cases)

    # ----------------------------------------------
    # MEMBER DISPLAY
    # ----------------------------------------------

    member_display = (
        member.mention
        if member
        else f"`{member_id}`"
    )

    restoration_text = (
        "\n".join(restoration_notes)
        if restoration_notes
        else "No role restoration was needed."
    )

    # ----------------------------------------------
    # CREATE VOID EMBED
    # ----------------------------------------------

    embed = make_embed(
        "Case Voided",
        (
            f"**Case ID:** `{case_number}`\n"
            f"**Member:** {member_display}\n"
            f"**Voided by:** {interaction.user.mention}\n"
            f"**Reason:** {reason}\n\n"
            f"**Role restoration:**\n{restoration_text}"
        ),
        discord.Color.orange()
    )

    # ----------------------------------------------
    # SEND LOG
    # ----------------------------------------------

    log_channel = get_configured_channel(
        guild,
        "infraction_log_channel"
    )

    if log_channel:
        try:
            await log_channel.send(embed=embed)
        except discord.HTTPException:
            pass

    # ----------------------------------------------
    # CONFIRMATION
    # ----------------------------------------------

    await interaction.followup.send(
        f"Case `{case_number}` has been voided.\n"
        f"Member: {member.mention}\n"
        f"Role restoration: {restoration_text}",
        ephemeral=True
    )


# ==================================================
# ROLE MANAGEMENT COMMANDS
# ==================================================

role_group = app_commands.Group(
    name="role",
    description="Manage member roles"
)


@role_group.command(
    name="add",
    description="Add a role to a server member"
)
@app_commands.describe(
    member="Member who should receive the role",
    role="Role to add"
)
@app_commands.checks.has_permissions(manage_roles=True)
async def role_add_command(
    interaction: discord.Interaction,
    member: discord.Member,
    role: discord.Role
):
    guild = interaction.guild
    if guild is None:
        return await respond_error(interaction, "This command can only be used in a server.")

    if member.id == guild.owner_id:
        return await respond_error(interaction, "I cannot change the server owner's roles.")

    if member.id == interaction.user.id:
        # Self-role changes are still permitted only when the caller's Manage Roles
        # permission and Discord's hierarchy allow it.
        pass
    elif member.top_role >= interaction.user.top_role and interaction.user.id != guild.owner_id:
        return await respond_error(interaction, "You cannot manage a member whose highest role is equal to or above yours.")

    if role.is_default() or role.managed:
        return await respond_error(interaction, "That role cannot be assigned manually.")

    if role >= interaction.user.top_role and interaction.user.id != guild.owner_id:
        return await respond_error(interaction, "You cannot assign a role equal to or above your highest role.")

    if not bot_can_manage_role(guild, role):
        return await respond_error(interaction, "I cannot manage that role. Give me Manage Roles and move my bot role above the selected role.")

    if role in member.roles:
        return await respond_error(interaction, f"{member.mention} already has {role.mention}.")

    try:
        await member.add_roles(role, reason=f"/role add by {interaction.user}")
    except discord.Forbidden:
        return await respond_error(interaction, "Discord denied the role update. Check role hierarchy and Manage Roles permission.")
    except discord.HTTPException:
        return await respond_error(interaction, "I couldn't add that role because Discord returned an error.")

    await respond_success(interaction, f"Added {role.mention} to {member.mention}.")


bot.tree.add_command(role_group)


# ==================================================
# MODERATION COMMANDS
# ==================================================

@bot.tree.command(name="mute", description="Timeout a member for a specified duration")
@app_commands.describe(member="Member to timeout", duration="How long the timeout lasts", reason="Reason for the timeout")
@app_commands.choices(duration=[
    app_commands.Choice(name="60 seconds", value="60"),
    app_commands.Choice(name="5 minutes", value="300"),
    app_commands.Choice(name="10 minutes", value="600"),
    app_commands.Choice(name="1 hour", value="3600"),
    app_commands.Choice(name="1 day", value="86400"),
    app_commands.Choice(name="7 days", value="604800"),
    app_commands.Choice(name="28 days", value="2419200"),
])
@app_commands.checks.has_permissions(moderate_members=True)
@app_commands.checks.bot_has_permissions(moderate_members=True)
async def mute_command(
    interaction: discord.Interaction,
    member: discord.Member,
    duration: app_commands.Choice[str],
    reason: str = "No reason provided"
):
    if member.id == interaction.user.id:
        return await interaction.response.send_message("You can't timeout yourself.", ephemeral=True)
    if member.id == interaction.guild.owner_id or member.top_role >= interaction.user.top_role:
        return await interaction.response.send_message("You can't timeout this member because of their role hierarchy.", ephemeral=True)
    seconds = int(duration.value)
    until = discord.utils.utcnow() + timedelta(seconds=seconds)
    try:
        await member.timeout(until, reason=f"{interaction.user}: {reason}")
    except discord.Forbidden:
        return await interaction.response.send_message("I don't have permission to timeout that member.", ephemeral=True)
    await interaction.response.send_message(
        f"🔇 Timed out {member.mention} for **{duration.name}**.\nReason: {reason}",
        ephemeral=True
    )


@bot.tree.command(name="unmute", description="Remove a member's timeout")
@app_commands.describe(member="Member whose timeout should be removed", reason="Reason for removing the timeout")
@app_commands.guild_only()
@app_commands.checks.has_permissions(moderate_members=True)
@app_commands.checks.bot_has_permissions(moderate_members=True)
async def unmute_command(
    interaction: discord.Interaction,
    member: discord.Member,
    reason: str = "No reason provided"
):
    if member.id == interaction.user.id:
        return await interaction.response.send_message(
            "You can't remove your own timeout with this command.", ephemeral=True
        )

    if member.id == interaction.guild.owner_id:
        return await interaction.response.send_message(
            "You can't modify the server owner's timeout.", ephemeral=True
        )

    if interaction.user.id != interaction.guild.owner_id and member.top_role >= interaction.user.top_role:
        return await interaction.response.send_message(
            "You can't unmute this member because of their role hierarchy.", ephemeral=True
        )

    if not member.is_timed_out():
        return await interaction.response.send_message(
            f"{member.mention} is not currently timed out.", ephemeral=True
        )

    try:
        await member.timeout(None, reason=f"Timeout removed by {interaction.user}: {reason}")
    except discord.Forbidden:
        return await interaction.response.send_message(
            "I don't have permission to remove this member's timeout. Check my permissions and role hierarchy.",
            ephemeral=True
        )
    except discord.HTTPException:
        return await interaction.response.send_message(
            "Discord returned an error while removing the timeout. Please try again.",
            ephemeral=True
        )

    await interaction.response.send_message(
        f"🔊 Removed the timeout from {member.mention}.\nReason: {reason}",
        ephemeral=True
    )


@bot.tree.command(name="ban", description="Ban a member from this server")
@app_commands.describe(member="Member to ban", reason="Reason for the ban", delete_message_days="Days of recent messages to delete (0-7)")
@app_commands.checks.has_permissions(ban_members=True)
@app_commands.checks.bot_has_permissions(ban_members=True)
async def ban_command(
    interaction: discord.Interaction,
    member: discord.Member,
    reason: str = "No reason provided",
    delete_message_days: app_commands.Range[int, 0, 7] = 0
):
    if member.id == interaction.user.id:
        return await interaction.response.send_message("You can't ban yourself.", ephemeral=True)
    if member.id == interaction.guild.owner_id or member.top_role >= interaction.user.top_role:
        return await interaction.response.send_message("You can't ban this member because of their role hierarchy.", ephemeral=True)
    try:
        await interaction.guild.ban(
            member, reason=f"{interaction.user}: {reason}",
            delete_message_seconds=delete_message_days * 86400
        )
    except discord.Forbidden:
        return await interaction.response.send_message("I don't have permission to ban that member.", ephemeral=True)
    await interaction.response.send_message(f"🔨 Banned **{member}**.\nReason: {reason}", ephemeral=True)


@bot.tree.command(name="kick", description="Kick a member from this server")
@app_commands.describe(member="Member to kick", reason="Reason for the kick")
@app_commands.checks.has_permissions(kick_members=True)
@app_commands.checks.bot_has_permissions(kick_members=True)
async def kick_command(
    interaction: discord.Interaction,
    member: discord.Member,
    reason: str = "No reason provided"
):
    if member.id == interaction.user.id:
        return await interaction.response.send_message("You can't kick yourself.", ephemeral=True)
    if member.id == interaction.guild.owner_id or member.top_role >= interaction.user.top_role:
        return await interaction.response.send_message("You can't kick this member because of their role hierarchy.", ephemeral=True)
    try:
        await member.kick(reason=f"{interaction.user}: {reason}")
    except discord.Forbidden:
        return await interaction.response.send_message("I don't have permission to kick that member.", ephemeral=True)
    await interaction.response.send_message(f"👢 Kicked **{member}**.\nReason: {reason}", ephemeral=True)


@bot.tree.command(name="unban", description="Unban a user from this server")
@app_commands.describe(user_id="The numeric Discord user ID", reason="Reason for the unban")
@app_commands.checks.has_permissions(ban_members=True)
@app_commands.checks.bot_has_permissions(ban_members=True)
async def unban_command(
    interaction: discord.Interaction,
    user_id: str,
    reason: str = "No reason provided"
):
    try:
        target_id = int(user_id)
        if target_id <= 0:
            raise ValueError
    except ValueError:
        return await interaction.response.send_message("Enter a valid numeric Discord user ID.", ephemeral=True)
    try:
        entry = await interaction.guild.fetch_ban(discord.Object(id=target_id))
    except discord.NotFound:
        return await interaction.response.send_message("That user is not banned from this server.", ephemeral=True)
    except discord.Forbidden:
        return await interaction.response.send_message("I don't have permission to view or remove bans.", ephemeral=True)
    try:
        await interaction.guild.unban(entry.user, reason=f"{interaction.user}: {reason}")
    except discord.Forbidden:
        return await interaction.response.send_message("I don't have permission to unban that user.", ephemeral=True)
    await interaction.response.send_message(f"Unbanned **{entry.user}**.\nReason: {reason}", ephemeral=True)




# ==================================================
# FREE BUILT-IN TICKET SUPPORT + HUMAN HANDOFF
# ==================================================

def ticket_record_for_channel(channel):
    """Return the stored ticket record, or None if this is not a Georgia Systems ticket."""
    if not isinstance(channel, discord.TextChannel):
        return None

    tickets = load_tickets()
    record = tickets.get(str(channel.id))
    if isinstance(record, dict):
        return record

    # Backward-compatible fallback for older ticket channels.
    topic = channel.topic or ""
    if "Georgia Systems ticket" not in topic:
        return None

    parsed = {}
    for part in topic.split("|"):
        part = part.strip()
        if "=" in part:
            key, value = part.split("=", 1)
            parsed[key.strip()] = value.strip()

    try:
        owner_id = int(parsed.get("owner", 0))
        staff_role_id = int(parsed.get("role", 0))
        claimed_by = int(parsed.get("claimed_by", 0) or 0)
    except (TypeError, ValueError):
        return None

    if not owner_id:
        return None

    return {
        "guild_id": channel.guild.id,
        "owner_id": owner_id,
        "staff_role_id": staff_role_id,
        "closed": "closed=true" in topic,
        "claimed_by": claimed_by,
        "_legacy_record": True,
    }


# ==================================================
# TICKET SYSTEM
# ==================================================

TICKET_FILE = "tickets.json"


def ticket_slug(value: str) -> str:
    value = re.sub(r"[^a-z0-9-]+", "-", value.lower()).strip("-")
    return value[:40] or "support"


def load_tickets():
    data = read_json(TICKET_FILE, {})
    return data if isinstance(data, dict) else {}


def save_tickets(data):
    write_json(TICKET_FILE, data)


def ticket_categories_for(guild_id):
    categories = get_server_config(guild_id).get("ticket_categories", {})
    return categories if isinstance(categories, dict) else {}


def register_ticket_panel_view(guild_id):
    categories = ticket_categories_for(guild_id)
    if categories:
        bot.add_view(TicketPanelView(guild_id, categories))



class TicketCategoryButton(discord.ui.Button):
    def __init__(self, guild_id: int, key: str, details: dict, position: int):
        label = str(details.get("button_label") or details.get("name", key))[:80]
        super().__init__(
            label=label,
            style=discord.ButtonStyle.secondary,
            custom_id=f"miami_systems_ticket_open:{guild_id}:{key}",
            row=position // 5
        )
        self.guild_id = guild_id
        self.category_key = key

    async def callback(self, interaction: discord.Interaction):
        if interaction.guild is None or interaction.guild.id != self.guild_id:
            return await interaction.response.send_message("This ticket panel belongs to another server.", ephemeral=True)
        details = ticket_categories_for(self.guild_id).get(self.category_key)
        if not isinstance(details, dict):
            return await interaction.response.send_message("This ticket category is no longer configured.", ephemeral=True)
        staff_role = interaction.guild.get_role(int(details.get("role_id", 0) or 0))
        if staff_role is None:
            return await interaction.response.send_message("The assigned staff role no longer exists. Ask an administrator to update this category.", ephemeral=True)
        if not interaction.guild.me or not interaction.guild.me.guild_permissions.manage_channels:
            return await interaction.response.send_message("I need **Manage Channels** to create tickets.", ephemeral=True)
        for channel in interaction.guild.text_channels:
            topic = channel.topic or ""
            if f"owner={interaction.user.id}" in topic and f"category={self.category_key}" in topic and "closed=true" not in topic:
                return await interaction.response.send_message(f"You already have an open ticket for this category: {channel.mention}", ephemeral=True)
        await interaction.response.send_modal(TicketInquiryModal(self.guild_id, self.category_key, details))


class TicketInquiryModal(discord.ui.Modal):
    def __init__(self, guild_id: int, category_key: str, details: dict):
        cfg = get_server_config(guild_id)
        prompt = str(cfg.get("ticket_inquiry_prompt") or "What is your inquiry?")[:45]
        super().__init__(title=str(details.get("name", "Support"))[:45])
        self.guild_id = guild_id
        self.category_key = category_key
        self.inquiry = discord.ui.TextInput(label=prompt, style=discord.TextStyle.paragraph, required=True, max_length=1500, placeholder="Tell us how we can help...")
        self.add_item(self.inquiry)
        self.extra_inputs = []
        for index, question in enumerate(details.get("questions", [])[:4]):
            field = discord.ui.TextInput(label=str(question)[:45], style=discord.TextStyle.paragraph, required=True, max_length=1000)
            self.extra_inputs.append((str(question), field))
            self.add_item(field)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        guild, member = interaction.guild, interaction.user
        details = ticket_categories_for(self.guild_id).get(self.category_key)
        if not guild or not isinstance(details, dict):
            return await interaction.followup.send("This ticket type is no longer available.", ephemeral=True)
        staff_role = guild.get_role(int(details.get("role_id", 0) or 0))
        bot_member = guild.me
        if staff_role is None or bot_member is None or not bot_member.guild_permissions.manage_channels:
            return await interaction.followup.send("The ticket staff role or bot permissions are unavailable. Please contact an administrator.", ephemeral=True)
        for channel in guild.text_channels:
            topic = channel.topic or ""
            if f"owner={member.id}" in topic and f"category={self.category_key}" in topic and "closed=true" not in topic:
                return await interaction.followup.send(f"You already have an open ticket: {channel.mention}", ephemeral=True)
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            member: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True, embed_links=True),
            bot_member: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, manage_channels=True, manage_messages=True),
            staff_role: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True, embed_links=True)
        }
        category_name = str(details.get("name", self.category_key))
        priority_emoji = "🟢"
        channel_name = f"{priority_emoji}-ticket-{ticket_slug(category_name)}-{ticket_slug(member.name)}"[:95]
        now = datetime.now(timezone.utc).isoformat()
        answers = [{"question": "Inquiry", "answer": self.inquiry.value.strip()}]
        answers.extend({"question": q, "answer": field.value.strip()} for q, field in self.extra_inputs)
        try:
            ticket_channel = await guild.create_text_channel(name=channel_name, overwrites=overwrites, topic=f"Georgia Systems ticket | owner={member.id} | role={staff_role.id} | category={self.category_key} | closed=false | claimed_by=0", reason=f"Ticket opened by {member} ({member.id})")
            cfg = get_server_config(guild.id)
            color_text = str(cfg.get("ticket_panel_color", "#27274B"))
            color = discord.Color.from_str(color_text) if re.fullmatch(r"#[0-9a-fA-F]{6}", color_text) else discord.Color.blurple()
            embed = discord.Embed(title=f"{category_name} Ticket", description=f"Welcome {member.mention}! Your ticket has been created.\n\nAssigned team: {staff_role.mention}", color=color, timestamp=datetime.now(timezone.utc))
            embed.add_field(name="Priority", value="🟢 Normal", inline=True)
            for item in answers:
                embed.add_field(name=str(item["question"])[:256], value=str(item["answer"])[:1000], inline=False)
            embed.set_footer(text="Georgia Systems Ticket System")
            control_message = await ticket_channel.send(content=f"{member.mention} {staff_role.mention}", embed=embed, view=TicketControlsView(), allowed_mentions=discord.AllowedMentions(users=[member], roles=[staff_role]))
            tickets = load_tickets()
            tickets[str(ticket_channel.id)] = {"guild_id": guild.id, "owner_id": member.id, "staff_role_id": staff_role.id, "category": self.category_key, "opened_at": now, "last_activity_at": now, "closed": False, "claimed_by": None, "priority": "normal", "answers": answers, "reminder_sent": False, "control_message_id": control_message.id}
            save_tickets(tickets)
        except discord.Forbidden:
            return await interaction.followup.send("I couldn't create the ticket. Check my **Manage Channels** permission.", ephemeral=True)
        except discord.HTTPException as error:
            print(f"[Georgia Systems] Ticket creation failed: {error}")
            return await interaction.followup.send("Discord couldn't create the ticket. Please try again.", ephemeral=True)
        await interaction.followup.send(f"Your private ticket is ready: {ticket_channel.mention}", ephemeral=True)


class TicketPanelView(discord.ui.View):
    def __init__(self, guild_id: int, categories: dict, selected_keys=None):
        super().__init__(timeout=None)
        selected = set(selected_keys or categories.keys())
        for index, (key, details) in enumerate(categories.items()):
            if key not in selected:
                continue
            if index >= 10:
                break
            if isinstance(details, dict):
                self.add_item(TicketCategoryButton(guild_id, key, details, index))


class TicketControlsView(discord.ui.View):
    def __init__(self, claimed_by=None):
        super().__init__(timeout=None)
        self.claimed_by = int(claimed_by or 0)
        for item in self.children:
            if isinstance(item, discord.ui.Button) and item.custom_id == "miami_systems_ticket_claim":
                item.label = "Unclaim" if self.claimed_by else "Claim Ticket"
                item.emoji = "↩️" if self.claimed_by else "🙋"
                item.style = discord.ButtonStyle.secondary if self.claimed_by else discord.ButtonStyle.success

    @discord.ui.button(
        label="Claim Ticket", style=discord.ButtonStyle.success,
        emoji="🙋", custom_id="miami_systems_ticket_claim"
    )
    async def claim_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        channel, guild = interaction.channel, interaction.guild
        if guild is None or not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message("Use this inside a ticket channel.", ephemeral=True)

        tickets = load_tickets()
        record = tickets.get(str(channel.id), {})
        if not record and "Georgia Systems ticket" not in (channel.topic or ""):
            return await interaction.response.send_message("This is not a Georgia Systems ticket.", ephemeral=True)

        role_id = int(record.get("staff_role_id", 0))
        if not role_id:
            match = re.search(r"role=(\d+)", channel.topic or "")
            role_id = int(match.group(1)) if match else 0
        staff_role = guild.get_role(role_id)
        member = interaction.user
        if not isinstance(member, discord.Member) or not (
            member.guild_permissions.manage_channels or (staff_role and staff_role in member.roles)
        ):
            return await interaction.response.send_message(
                "Only the assigned staff team can claim this ticket.", ephemeral=True
            )

        claimed_by = int(record.get("claimed_by") or 0)
        if claimed_by:
            if claimed_by != member.id:
                claimant = guild.get_member(claimed_by)
                return await interaction.response.send_message(f"This ticket is already claimed by {claimant.mention if claimant else 'another staff member'}.", ephemeral=True)
            record["claimed_by"] = None
            record.pop("claimed_at", None)
            topic = re.sub(r"claimed_by=\d+", "claimed_by=0", channel.topic or "")
            await channel.edit(topic=topic, reason=f"Ticket unclaimed by {member}")
            tickets[str(channel.id)] = record
            save_tickets(tickets)
            await interaction.response.send_message("The ticket is now unclaimed. Another staff member may claim it.", ephemeral=True)
        else:
            record["claimed_by"] = member.id
            record["claimed_at"] = datetime.now(timezone.utc).isoformat()
            topic = re.sub(r"claimed_by=\d+", f"claimed_by={member.id}", channel.topic or "")
            await channel.edit(topic=topic, reason=f"Ticket claimed by {member}")
            tickets[str(channel.id)] = record
            save_tickets(tickets)
            await interaction.response.send_message(f"🙋 Ticket claimed by {member.mention}.", ephemeral=True)
        try:
            await interaction.message.edit(view=TicketControlsView(record.get("claimed_by")))
        except discord.HTTPException:
            pass

    @discord.ui.button(
        label="Close Ticket", style=discord.ButtonStyle.danger,
        emoji="🔒", custom_id="miami_systems_ticket_close"
    )
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        await close_georgia_systems_ticket(interaction)


async def send_ticket_transcript(channel, record, closed_by=None):
    """Export a plain-text transcript to the configured log channel."""
    lines = [f"Georgia Systems Ticket Transcript", f"Guild: {channel.guild.name} ({channel.guild.id})", f"Channel: #{channel.name} ({channel.id})", f"Owner ID: {record.get('owner_id')}", f"Category: {record.get('category', 'unknown')}", f"Priority: {record.get('priority', 'normal')}", f"Claimed by: {record.get('claimed_by')}", f"Closed by: {getattr(closed_by, 'id', 'automatic')}", "=" * 72]
    try:
        async for message in channel.history(limit=None, oldest_first=True):
            stamp = message.created_at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            body = (message.content or "").replace("\n", " ")
            if message.embeds:
                body += " [embed: " + "; ".join((e.title or "") + " " + (e.description or "") for e in message.embeds)[:800] + "]"
            if message.attachments:
                body += " [attachments: " + ", ".join(a.url for a in message.attachments) + "]"
            lines.append(f"[{stamp}] {message.author} ({message.author.id}): {body}")
    except discord.HTTPException as error:
        lines.append(f"Transcript collection warning: {error}")
    content = "\n".join(lines).encode("utf-8", errors="replace")
    file = discord.File(io.BytesIO(content), filename=f"ticket-{channel.id}-transcript.txt")
    cfg = get_server_config(channel.guild.id)
    target = channel.guild.get_channel(int(cfg.get("ticket_transcript_channel") or 0)) if cfg.get("ticket_transcript_channel") else None
    if not isinstance(target, discord.TextChannel):
        target = channel.guild.get_channel(int(cfg.get("security_log_channel") or 0)) if cfg.get("security_log_channel") else None
    if isinstance(target, discord.TextChannel):
        try:
            await target.send(content=f"Transcript for **#{channel.name}** (ticket owner <@{record.get('owner_id')}>).", file=file, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException as error:
            print(f"[Georgia Systems] Transcript upload failed for {channel.id}: {error}")


@tasks.loop(minutes=5)
async def ticket_inactivity_monitor():
    now = datetime.now(timezone.utc)
    tickets = load_tickets()
    changed = False
    for channel_id, record in list(tickets.items()):
        if not isinstance(record, dict) or record.get("closed"):
            continue
        try:
            guild = bot.get_guild(int(record.get("guild_id", 0)))
            channel = guild.get_channel(int(channel_id)) if guild else None
            if not isinstance(channel, discord.TextChannel):
                continue
            cfg = get_server_config(guild.id)
            total_hours = max(2, min(720, int(cfg.get("ticket_inactivity_hours", 24) or 24)))
            last = datetime.fromisoformat(str(record.get("last_activity_at") or record.get("opened_at")))
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            inactive_hours = (now - last).total_seconds() / 3600
            owner_id = int(record.get("owner_id", 0) or 0)
            if inactive_hours >= total_hours and record.get("reminder_sent"):
                record["closed"] = True
                record["closed_at"] = now.isoformat()
                record["closed_reason"] = "Automatic inactivity closure"
                tickets[channel_id] = record
                changed = True
                await send_ticket_transcript(channel, record, None)
                await channel.send(embed=discord.Embed(title="Ticket Automatically Closed", description=f"This ticket was closed after {total_hours} hours of inactivity.", color=discord.Color.red()))
                await asyncio.sleep(2)
                await channel.delete(reason="Georgia Systems automatic inactivity closure")
            elif inactive_hours >= total_hours / 2 and not record.get("reminder_sent"):
                remaining = max(1, total_hours - int(total_hours / 2))
                embed = discord.Embed(title="Ticket Inactivity Notice", description=f"This ticket has been inactive. If you don't reply, it will be closed within **{remaining} hours**.", color=discord.Color.orange())
                embed.set_footer(text="Reply in this ticket to keep it open.")
                await channel.send(content=f"<@{owner_id}>", embed=embed, allowed_mentions=discord.AllowedMentions(users=[discord.Object(id=owner_id)]))
                record["reminder_sent"] = True
                record["reminder_sent_at"] = now.isoformat()
                tickets[channel_id] = record
                changed = True
        except (ValueError, TypeError, discord.NotFound, discord.Forbidden, discord.HTTPException) as error:
            print(f"[Georgia Systems] Ticket inactivity check failed for {channel_id}: {error}")
    if changed:
        save_tickets(tickets)


@ticket_inactivity_monitor.before_loop
async def before_ticket_inactivity_monitor():
    await bot.wait_until_ready()


class CloseRequestView(discord.ui.View):
    """Persistent close-request button restricted to this ticket's creator and claimer."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Close Ticket", style=discord.ButtonStyle.danger,
        emoji="🔒", custom_id="miami_systems_close_request_confirm"
    )
    async def confirm_close(self, interaction: discord.Interaction, button: discord.ui.Button):
        channel = interaction.channel
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message(
                "Use this button inside the ticket channel.", ephemeral=True
            )

        record = ticket_record_for_channel(channel)
        if not record or record.get("closed"):
            return await interaction.response.send_message(
                "This ticket is no longer open.", ephemeral=True
            )

        try:
            owner_id = int(record.get("owner_id", 0) or 0)
            claimer_id = int(record.get("claimed_by", 0) or 0)
        except (TypeError, ValueError):
            owner_id = claimer_id = 0

        if interaction.user.id not in {owner_id, claimer_id}:
            return await interaction.response.send_message(
                "Only this ticket's creator or assigned claimer can use this button.",
                ephemeral=True
            )

        await close_georgia_systems_ticket(
            interaction, allowed_user_ids={owner_id, claimer_id}
        )


async def close_georgia_systems_ticket(interaction: discord.Interaction, allowed_user_ids=None):
    channel, guild = interaction.channel, interaction.guild
    if guild is None or not isinstance(channel, discord.TextChannel):
        return await interaction.response.send_message("Use this inside a ticket channel.", ephemeral=True)

    tickets = load_tickets()
    record = tickets.get(str(channel.id), {})
    topic = channel.topic or ""
    if not record and "Georgia Systems ticket" not in topic:
        return await interaction.response.send_message("This is not a Georgia Systems ticket.", ephemeral=True)

    if not record:
        parsed = {}
        for part in topic.split("|"):
            part = part.strip()
            if "=" in part:
                k, v = part.split("=", 1)
                parsed[k] = v
        record = {
            "owner_id": parsed.get("owner", 0),
            "staff_role_id": parsed.get("role", 0)
        }

    owner_id = int(record.get("owner_id", 0))
    role_id = int(record.get("staff_role_id", 0))
    staff_role = guild.get_role(role_id)
    member = interaction.user
    if allowed_user_ids is not None:
        if member.id not in allowed_user_ids:
            return await interaction.response.send_message(
                "Only this ticket's creator or assigned claimer can close it.", ephemeral=True
            )
    else:
        is_owner = member.id == owner_id
        is_staff = isinstance(member, discord.Member) and staff_role in member.roles if staff_role else False
        is_admin = isinstance(member, discord.Member) and member.guild_permissions.manage_channels
        if not (is_owner or is_staff or is_admin):
            return await interaction.response.send_message(
                "Only the ticket creator, assigned staff, or a channel manager can close this ticket.",
                ephemeral=True
            )

    await interaction.response.send_message("🔒 Ticket closed. A transcript will be saved before this channel is deleted.", ephemeral=True)
    record.update({"closed": True, "closed_by": member.id, "closed_at": datetime.now(timezone.utc).isoformat()})
    tickets[str(channel.id)] = record
    save_tickets(tickets)
    await send_ticket_transcript(channel, record, member)
    await channel.send(embed=discord.Embed(title="Ticket Closed", description=f"Closed by {member.mention}. This channel will now be deleted.", color=discord.Color.red()))
    await asyncio.sleep(5)
    try:
        await channel.delete(reason=f"Ticket closed by {member} ({member.id})")
    except discord.Forbidden:
        await interaction.followup.send(
            "I couldn't delete this channel. Please grant me **Manage Channels**.",
            ephemeral=True
        )
    except discord.NotFound:
        pass


# /close request — notify only the staff member who claimed this ticket.
close_group = app_commands.Group(
    name="close",
    description="Ticket closure request commands"
)


@close_group.command(
    name="request",
    description="Ask the staff member who claimed your ticket to close it"
)
@app_commands.guild_only()
async def close_request_command(interaction: discord.Interaction):
    channel = interaction.channel
    guild = interaction.guild
    if guild is None or not isinstance(channel, discord.TextChannel):
        return await interaction.response.send_message(
            "Use this command inside your ticket channel.", ephemeral=True
        )

    record = ticket_record_for_channel(channel)
    if not record or record.get("closed"):
        return await interaction.response.send_message(
            "This isn't an open Georgia Systems ticket.", ephemeral=True
        )

    try:
        owner_id = int(record.get("owner_id", 0) or 0)
        claimer_id = int(record.get("claimed_by", 0) or 0)
    except (TypeError, ValueError):
        owner_id = claimer_id = 0

    # Any member who can access this ticket may request closure. The actual
    # Close Ticket button remains restricted to the creator and assigned claimer.
    if not isinstance(interaction.user, discord.Member) or not channel.permissions_for(interaction.user).view_channel:
        return await interaction.response.send_message(
            "You must have access to this ticket to request closure.", ephemeral=True
        )

    if not claimer_id:
        return await interaction.response.send_message(
            "This ticket hasn't been claimed yet, so there isn't a ticket claimer to notify.",
            ephemeral=True
        )

    claimer = guild.get_member(claimer_id)
    if claimer is None:
        try:
            claimer = await guild.fetch_member(claimer_id)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            claimer = None

    if claimer is None:
        return await interaction.response.send_message(
            "I couldn't find the staff member who claimed this ticket.", ephemeral=True
        )

    request_embed = discord.Embed(
        title="🔒 Ticket Close Request",
        description=(
            f"{interaction.user.mention} has requested to close this ticket.\n\n"
            f"**Requested by:** {interaction.user.mention}\n"
            f"**Ticket creator:** <@{owner_id}>\n"
            f"**Ticket claimer:** {claimer.mention}\n\n"
            "Only the ticket creator or assigned claimer can use the button below to close it."
        ),
        color=discord.Color.red(),
        timestamp=datetime.now(timezone.utc)
    )
    request_embed.set_footer(text="Georgia Systems Ticket System")
    await interaction.response.send_message(
        content=claimer.mention,
        embed=request_embed,
        view=CloseRequestView(),
        allowed_mentions=discord.AllowedMentions(users=[claimer], everyone=False, roles=False)
    )


bot.tree.add_command(close_group)


@bot.tree.command(
    name="ticketcategory",
    description="Add or update a ticket category and its assigned staff role"
)
@app_commands.guild_only()
@app_commands.checks.has_permissions(manage_guild=True)
@app_commands.describe(
    name="The category name shown on the ticket panel",
    staff_role="Only this staff role and the ticket creator can view tickets in this category",
    description="Optional short description shown in the panel",
    questions="Optional extra questions, one per line (up to 4)"
)
async def ticket_category_command(
    interaction: discord.Interaction,
    name: app_commands.Range[str, 2, 50],
    staff_role: discord.Role,
    description: app_commands.Range[str, 1, 100] = None,
    questions: app_commands.Range[str, 1, 500] = None
):
    guild = interaction.guild
    if staff_role.is_default() or staff_role.managed:
        return await interaction.response.send_message(
            "Choose a normal server role for ticket staff.",
            ephemeral=True
        )

    key = ticket_slug(name)
    config = get_server_config(guild.id)
    categories = config.get("ticket_categories", {})
    if not isinstance(categories, dict):
        categories = {}

    if key not in categories and len(categories) >= 10:
        return await interaction.response.send_message(
            "A server can have up to 10 ticket categories. Remove one before adding another.",
            ephemeral=True
        )

    categories[key] = {
        "name": name,
        "role_id": staff_role.id,
        "description": description or f"Open a {name} ticket",
        "questions": [line.strip()[:180] for line in (questions or "").split("\n") if line.strip()][:4]
    }
    set_server_config_value(guild.id, "ticket_categories", categories)
    register_ticket_panel_view(guild.id)

    await interaction.response.send_message(
        f"Ticket category **{name}** is configured. Assigned staff role: {staff_role.mention}.\n"
        "Use `/ticketpanel` to send or refresh the ticket panel.",
        ephemeral=True
    )



class TicketManageCategorySelect(discord.ui.Select):
    def __init__(self, guild_id: int, categories: dict):
        self.guild_id = guild_id
        options = []
        for key, details in list(categories.items())[:25]:
            if isinstance(details, dict):
                options.append(discord.SelectOption(
                    label=str(details.get("name", key))[:100],
                    value=str(key)[:100],
                    description=f"Staff role ID: {details.get('role_id', 'unknown')}"[:100]
                ))
        super().__init__(
            placeholder="Select a ticket type to manage...",
            min_values=1, max_values=1, options=options
        )

    async def callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.manage_guild:
            return await interaction.response.send_message("Manage Server permission required.", ephemeral=True)
        key = self.values[0]
        categories = ticket_categories_for(self.guild_id)
        details = categories.get(key)
        if not isinstance(details, dict):
            return await interaction.response.send_message("That ticket type no longer exists.", ephemeral=True)
        role = interaction.guild.get_role(int(details.get("role_id", 0)))
        embed = discord.Embed(
            title=f"Managing: {details.get('name', key)}",
            description=(
                f"**Category key:** `{key}`\n"
                f"**Assigned staff:** {role.mention if role else 'Role missing'}\n"
                f"**Description:** {details.get('description', 'No description set')}\n\n"
                "Use `/ticketcategory` with the same name to update its assigned staff role or description."
            ),
            color=discord.Color.blurple()
        )
        self.view.selected_key = key
        await interaction.response.edit_message(embed=embed, view=self.view)



class TicketPanelDescriptionModal(discord.ui.Modal):
    def __init__(self, guild_id: int):
        super().__init__(title="Edit Ticket Panel Description")
        self.guild_id = guild_id
        current = get_server_config(guild_id).get("ticket_panel_description") or (
            "Need assistance?\n\nSelect a button below to open a private ticket."
        )
        self.description_input = discord.ui.TextInput(
            label="Panel Description",
            style=discord.TextStyle.paragraph,
            placeholder="Write the message members will see above the ticket buttons...",
            default=str(current)[:4000],
            required=True,
            min_length=1,
            max_length=4000
        )
        self.add_item(self.description_input)

    async def on_submit(self, interaction: discord.Interaction):
        description = self.description_input.value.strip()
        set_server_config_value(self.guild_id, "ticket_panel_description", description)

        # Update the already-posted panel when possible, so changes are visible immediately.
        cfg = get_server_config(self.guild_id)
        channel_id = cfg.get("ticket_panel_channel")
        message_id = cfg.get("ticket_panel_message_id")
        updated_existing = False
        if channel_id and message_id:
            channel = interaction.guild.get_channel(int(channel_id))
            if isinstance(channel, discord.TextChannel):
                try:
                    message = await channel.fetch_message(int(message_id))
                    title = str(cfg.get("ticket_panel_name") or "Support")[:256]
                    color_text = str(cfg.get("ticket_panel_color") or "#27274B")
                    color = (
                        discord.Color.from_str(color_text)
                        if re.fullmatch(r"#[0-9a-fA-F]{6}", color_text)
                        else discord.Color.blurple()
                    )
                    embed = discord.Embed(title=title, description=description, color=color)
                    await message.edit(
                        embed=embed,
                        view=TicketPanelView(self.guild_id, ticket_categories_for(self.guild_id))
                    )
                    updated_existing = True
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    pass

        message = "✅ Ticket panel description saved."
        if updated_existing:
            message += " The existing panel has also been updated."
        else:
            message += " Run `/ticketpanel` to publish the updated panel."
        await interaction.response.send_message(message, ephemeral=True)


class TicketPanelNameModal(discord.ui.Modal):
    def __init__(self, guild_id: int):
        super().__init__(title="Edit Ticket Panel Title")
        self.guild_id = guild_id
        current = get_server_config(guild_id).get("ticket_panel_name") or "Support"
        self.name_input = discord.ui.TextInput(
            label="Ticket Panel Title",
            placeholder="Enter the title everyone will see on your ticket panel...",
            default=str(current)[:100],
            required=True,
            min_length=1,
            max_length=100,
        )
        self.add_item(self.name_input)

    async def on_submit(self, interaction: discord.Interaction):
        title = self.name_input.value.strip()
        if not title:
            return await interaction.response.send_message("The panel title cannot be empty.", ephemeral=True)
        set_server_config_value(self.guild_id, "ticket_panel_name", title)

        cfg = get_server_config(self.guild_id)
        channel_id = cfg.get("ticket_panel_channel")
        message_id = cfg.get("ticket_panel_message_id")
        updated_existing = False
        if channel_id and message_id:
            channel = interaction.guild.get_channel(int(channel_id))
            if isinstance(channel, discord.TextChannel):
                try:
                    message = await channel.fetch_message(int(message_id))
                    description = str(cfg.get("ticket_panel_description") or "Need assistance?\n\nSelect a button below to open a private ticket.")[:4000]
                    color_text = str(cfg.get("ticket_panel_color") or "#27274B")
                    color = discord.Color.from_str(color_text) if re.fullmatch(r"#[0-9a-fA-F]{6}", color_text) else discord.Color.blurple()
                    await message.edit(
                        embed=discord.Embed(title=title, description=description, color=color),
                        view=TicketPanelView(self.guild_id, ticket_categories_for(self.guild_id)),
                    )
                    updated_existing = True
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    pass

        response = "✅ Ticket panel title saved."
        response += " The existing panel was updated." if updated_existing else " Run `/ticketpanel` to publish the new title."
        await interaction.response.send_message(response, ephemeral=True)


class TicketManageView(discord.ui.View):
    def __init__(self, guild_id: int, categories: dict):
        super().__init__(timeout=300)
        self.guild_id = guild_id
        self.selected_key = None
        if categories:
            self.add_item(TicketManageCategorySelect(guild_id, categories))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message("Manage Server permission required.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Edit Panel Title", style=discord.ButtonStyle.secondary, emoji="✏️")
    async def edit_panel_title(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(TicketPanelNameModal(self.guild_id))

    @discord.ui.button(label="Edit Panel Description", style=discord.ButtonStyle.secondary, emoji="📝")
    async def edit_panel_description(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(TicketPanelDescriptionModal(self.guild_id))

    @discord.ui.button(label="Post / Refresh Panel", style=discord.ButtonStyle.primary, emoji="📨")
    async def publish_panel(self, interaction: discord.Interaction, button: discord.ui.Button):
        categories = ticket_categories_for(self.guild_id)
        if not categories:
            return await interaction.response.send_message("Add a ticket type first with `/ticketcategory`.", ephemeral=True)
        cfg = get_server_config(self.guild_id)
        destination = interaction.guild.get_channel(int(cfg.get("ticket_panel_channel") or 0)) if cfg.get("ticket_panel_channel") else interaction.channel
        if destination is None:
            destination = interaction.channel
        title = str(cfg.get("ticket_panel_name") or "Support")[:256]
        description = str(cfg.get("ticket_panel_description") or "Need assistance?\n\nSelect a button below to open a private ticket.")[:4000]
        color_text = str(cfg.get("ticket_panel_color") or "#27274B")
        color = discord.Color.from_str(color_text) if re.fullmatch(r"#[0-9a-fA-F]{6}", color_text) else discord.Color.blurple()
        embed = discord.Embed(title=title, description=description, color=color)
        try:
            message = await destination.send(embed=embed, view=TicketPanelView(self.guild_id, categories))
        except discord.Forbidden:
            return await interaction.response.send_message("I cannot post in that channel. Check my channel permissions.", ephemeral=True)
        set_server_config_value(self.guild_id, "ticket_panel_channel", destination.id)
        set_server_config_value(self.guild_id, "ticket_panel_message_id", message.id)
        set_server_config_value(self.guild_id, "ticket_panel_posted", True)
        await interaction.response.send_message(f"Ticket panel posted in {destination.mention}.", ephemeral=True)

    @discord.ui.button(label="Delete Selected Type", style=discord.ButtonStyle.danger, emoji="🗑️")
    async def delete_category(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self.selected_key:
            return await interaction.response.send_message("Select a ticket type first.", ephemeral=True)
        categories = ticket_categories_for(self.guild_id)
        removed = categories.pop(self.selected_key, None)
        if removed is None:
            return await interaction.response.send_message("That ticket type no longer exists.", ephemeral=True)
        set_server_config_value(self.guild_id, "ticket_categories", categories)
        self.selected_key = None
        await interaction.response.edit_message(
            content="Ticket type deleted. Existing ticket channels are not affected.",
            embed=ticket_manage_embed(interaction.guild),
            view=TicketManageView(self.guild_id, categories)
        )


def ticket_manage_embed(guild: discord.Guild):
    categories = ticket_categories_for(guild.id)
    cfg = get_server_config(guild.id)
    channel = guild.get_channel(int(cfg.get("ticket_panel_channel") or 0)) if cfg.get("ticket_panel_channel") else None
    embed = discord.Embed(
        title="🎟️ Georgia Systems Ticket Management",
        description=(
            "Manage ticket types, assigned staff teams, and your public ticket panel.\n\n"
            f"**Panel:** {cfg.get('ticket_panel_name') or 'Support'}\n"
            f"**Panel channel:** {channel.mention if channel else 'Not configured'}\n"
            f"**Ticket types:** {len(categories)} / 10\n\n"
            "Select a ticket type below to inspect it. Use `/ticketcategory` to add or update a type."
        ),
        color=discord.Color.blurple()
    )
    for key, details in list(categories.items())[:10]:
        role = guild.get_role(int(details.get("role_id", 0))) if isinstance(details, dict) else None
        embed.add_field(
            name=str(details.get("name", key)) if isinstance(details, dict) else key,
            value=f"Assigned team: {role.mention if role else 'Role missing'}",
            inline=True
        )
    if not categories:
        embed.add_field(name="No ticket types yet", value="Create one with `/ticketcategory`.", inline=False)
    return embed


@bot.tree.command(name="ticket", description="Open the Georgia Systems ticket management dashboard")
@app_commands.guild_only()
@app_commands.checks.has_permissions(manage_guild=True)
async def ticket_manage_alias_command(interaction: discord.Interaction):
    categories = ticket_categories_for(interaction.guild.id)
    await interaction.response.send_message(
        embed=ticket_manage_embed(interaction.guild),
        view=TicketManageView(interaction.guild.id, categories),
        ephemeral=True
    )


@bot.tree.command(name="ticketmanage", description="Open the Georgia Systems ticket management dashboard")
@app_commands.guild_only()
@app_commands.checks.has_permissions(manage_guild=True)
async def ticket_manage_command(interaction: discord.Interaction):
    categories = ticket_categories_for(interaction.guild.id)
    await interaction.response.send_message(
        embed=ticket_manage_embed(interaction.guild),
        view=TicketManageView(interaction.guild.id, categories),
        ephemeral=True
    )


@bot.tree.command(
    name="ticketpanel",
    description="Post or refresh the Georgia Systems ticket panel"
)
@app_commands.guild_only()
@app_commands.checks.has_permissions(manage_guild=True)
@app_commands.describe(channel="Where to post the ticket panel (optional)")
async def ticket_panel_command(
    interaction: discord.Interaction,
    channel: discord.TextChannel = None
):
    guild = interaction.guild
    categories = ticket_categories_for(guild.id)
    if not categories:
        return await interaction.response.send_message(
            "No ticket categories are configured yet. Add them with `/ticketcategory` first.",
            ephemeral=True
        )
    bot_member = guild.me
    if bot_member is None or not bot_member.guild_permissions.manage_channels:
        return await interaction.response.send_message(
            "I need **Manage Channels** to create private ticket channels.", ephemeral=True
        )

    cfg = get_server_config(guild.id)
    destination = channel
    if destination is None and cfg.get("ticket_panel_channel"):
        destination = guild.get_channel(int(cfg["ticket_panel_channel"]))
    if destination is None:
        destination = interaction.channel
    title = str(cfg.get("ticket_panel_name") or "Support")[:256]
    description = str(cfg.get("ticket_panel_description") or (
        "Need assistance?\n\nSelect a button below to open a private ticket."
    ))[:4000]
    color_text = str(cfg.get("ticket_panel_color") or "#27274B")
    color = discord.Color.from_str(color_text) if re.fullmatch(r"#[0-9a-fA-F]{6}", color_text) else discord.Color.from_rgb(39, 39, 75)
    panel = discord.Embed(title=title, description=description, color=color)
    panel_view = TicketPanelView(guild.id, categories)

    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        message = await destination.send(embed=panel, view=panel_view)
    except discord.Forbidden:
        return await interaction.followup.send(
            f"I can't post in {destination.mention}. Check **View Channel** and **Send Messages**.",
            ephemeral=True
        )
    except discord.HTTPException as error:
        print(f"[Georgia Systems] Ticket panel send failed: {error}")
        return await interaction.followup.send("Discord couldn't post the ticket panel.", ephemeral=True)

    set_server_config_value(guild.id, "ticket_panel_channel", destination.id)
    set_server_config_value(guild.id, "ticket_panel_message_id", message.id)
    set_server_config_value(guild.id, "ticket_panel_posted", True)
    register_ticket_panel_view(guild.id)
    await interaction.followup.send(
        f"✅ Georgia Systems ticket panel posted in {destination.mention}.", ephemeral=True
    )




@bot.tree.command(name="ticketpanelcategory", description="Post a separate ticket panel for one category")
@app_commands.guild_only()
@app_commands.checks.has_permissions(manage_guild=True)
@app_commands.describe(category="Configured ticket category name", channel="Channel to post the panel in")
async def ticket_panel_category_command(interaction: discord.Interaction, category: str, channel: discord.TextChannel = None):
    categories = ticket_categories_for(interaction.guild.id)
    key = next((k for k, v in categories.items() if str(v.get("name", k)).casefold() == category.casefold() or k.casefold() == category.casefold()), None)
    if key is None:
        return await interaction.response.send_message("That ticket category was not found. Check `/ticket` to see configured categories.", ephemeral=True)
    destination = channel or interaction.channel
    details = categories[key]
    cfg = get_server_config(interaction.guild.id)
    color_text = str(cfg.get("ticket_panel_color") or "#27274B")
    color = discord.Color.from_str(color_text) if re.fullmatch(r"#[0-9a-fA-F]{6}", color_text) else discord.Color.blurple()
    embed = discord.Embed(title=str(details.get("panel_title") or details.get("name", "Support"))[:256], description=str(details.get("description") or f"Open a {details.get('name', key)} ticket")[:4000], color=color)
    await destination.send(embed=embed, view=TicketPanelView(interaction.guild.id, categories, [key]))
    await interaction.response.send_message(f"Separate **{details.get('name', key)}** panel posted in {destination.mention}.", ephemeral=True)


@bot.tree.command(name="ticketpriority", description="Set the priority of the current ticket")
@app_commands.guild_only()
@app_commands.choices(priority=[app_commands.Choice(name="Low", value="low"), app_commands.Choice(name="Normal", value="normal"), app_commands.Choice(name="High", value="high"), app_commands.Choice(name="Urgent", value="urgent")])
async def ticket_priority_command(interaction: discord.Interaction, priority: app_commands.Choice[str]):
    channel = interaction.channel
    if not isinstance(channel, discord.TextChannel):
        return await interaction.response.send_message("Use this command inside a ticket channel.", ephemeral=True)
    tickets = load_tickets(); record = tickets.get(str(channel.id))
    if not isinstance(record, dict) or record.get("closed"):
        return await interaction.response.send_message("This is not an open Georgia Systems ticket.", ephemeral=True)
    staff_role = interaction.guild.get_role(int(record.get("staff_role_id", 0) or 0))
    if not (interaction.user.guild_permissions.manage_channels or (staff_role and staff_role in getattr(interaction.user, "roles", []))):
        return await interaction.response.send_message("Only this ticket's staff team can change its priority.", ephemeral=True)
    symbols = {"low":"⚪", "normal":"🟢", "high":"🟠", "urgent":"🔴"}
    labels = {"low":"Low", "normal":"Normal", "high":"High", "urgent":"Urgent"}
    record["priority"] = priority.value; tickets[str(channel.id)] = record; save_tickets(tickets)
    base = re.sub(r"^(?:⚪|🟢|🟠|🔴)-", "", channel.name)
    await channel.edit(name=f"{symbols[priority.value]}-{base}"[:100], reason=f"Ticket priority set to {labels[priority.value]}")
    await channel.send(embed=discord.Embed(title="Ticket Priority Updated", description=f"Priority is now {symbols[priority.value]} **{labels[priority.value]}**.", color={"low":discord.Color.light_grey(),"normal":discord.Color.green(),"high":discord.Color.orange(),"urgent":discord.Color.red()}[priority.value]))
    await interaction.response.send_message(f"Ticket priority updated to {symbols[priority.value]} **{labels[priority.value]}**.", ephemeral=True)


@bot.tree.command(name="ticketreassign", description="Reassign the current ticket to a staff member")
@app_commands.guild_only()
@app_commands.describe(member="Staff member to assign this ticket to")
async def ticket_reassign_command(interaction: discord.Interaction, member: discord.Member):
    channel = interaction.channel
    if not isinstance(channel, discord.TextChannel):
        return await interaction.response.send_message("Use this command inside a ticket channel.", ephemeral=True)
    tickets = load_tickets(); record = tickets.get(str(channel.id))
    if not isinstance(record, dict) or record.get("closed"):
        return await interaction.response.send_message("This is not an open Georgia Systems ticket.", ephemeral=True)
    staff_role = interaction.guild.get_role(int(record.get("staff_role_id", 0) or 0))
    if not interaction.user.guild_permissions.manage_channels and not (staff_role and staff_role in getattr(interaction.user, "roles", [])):
        return await interaction.response.send_message("Only this ticket's assigned staff team can reassign it.", ephemeral=True)
    if staff_role and staff_role not in member.roles and not member.guild_permissions.manage_channels:
        return await interaction.response.send_message(f"{member.mention} must have the assigned staff role {staff_role.mention}.", ephemeral=True)
    await channel.set_permissions(member, view_channel=True, send_messages=True, read_message_history=True, attach_files=True, embed_links=True)
    old = int(record.get("claimed_by") or 0)
    if old and old != member.id:
        old_member = interaction.guild.get_member(old)
        if old_member:
            await channel.set_permissions(old_member, overwrite=None)
    record["claimed_by"] = member.id; record["claimed_at"] = datetime.now(timezone.utc).isoformat()
    tickets[str(channel.id)] = record; save_tickets(tickets)
    topic = re.sub(r"claimed_by=\d+", f"claimed_by={member.id}", channel.topic or "")
    await channel.edit(topic=topic, reason=f"Ticket reassigned to {member}")
    if record.get("control_message_id"):
        try:
            control_message = await channel.fetch_message(int(record["control_message_id"]))
            await control_message.edit(view=TicketControlsView(member.id))
        except (discord.NotFound, discord.Forbidden, discord.HTTPException, ValueError):
            pass
    await interaction.response.send_message(f"Ticket reassigned to {member.mention}. They can now use **Unclaim** to release it.", ephemeral=True)


# ==================================================
# NEXORA-STYLE DASHBOARD SYSTEM (PYTHON / discord.py)
# ==================================================

class DashboardContentModal(discord.ui.Modal, title="Edit Georgia Systems Dashboard"):
    def __init__(self, guild_id):
        super().__init__()
        self.guild_id = guild_id
        cfg = get_server_config(guild_id)
        self.title_input = discord.ui.TextInput(label="Panel title", max_length=256, required=True, default=str(cfg.get("dashboard_title") or "Welcome to Our Community")[:256])
        self.description_input = discord.ui.TextInput(label="Welcome description", style=discord.TextStyle.paragraph, max_length=2500, required=True, default=str(cfg.get("dashboard_description") or "Welcome!")[:2500])
        self.banner_input = discord.ui.TextInput(label="Banner image URL (optional)", max_length=500, required=False, default=str(cfg.get("dashboard_banner_url") or "")[:500])
        self.footer_input = discord.ui.TextInput(label="Footer text (optional)", max_length=200, required=False, default=str(cfg.get("dashboard_footer") or "Georgia Systems")[:200])
        self.color_input = discord.ui.TextInput(label="Embed color HEX (example: 5865F2)", max_length=7, required=True, default=str(cfg.get("dashboard_color") or "5865F2")[:7])
        for item in (self.title_input, self.description_input, self.banner_input, self.footer_input, self.color_input):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction):
        if not config_permission(interaction):
            return await interaction.response.send_message("Administrator permission required.", ephemeral=True)
        color = self.color_input.value.strip().lstrip("#")
        banner = self.banner_input.value.strip()
        if not re.fullmatch(r"[0-9a-fA-F]{6}", color):
            return await interaction.response.send_message("Enter a valid six-character HEX color, such as `5865F2`.", ephemeral=True)
        if banner and not re.match(r"^https?://", banner, re.I):
            return await interaction.response.send_message("The banner must use an HTTP or HTTPS URL.", ephemeral=True)
        for key, value in {
            "dashboard_title": self.title_input.value.strip(),
            "dashboard_description": self.description_input.value.strip(),
            "dashboard_banner_url": banner,
            "dashboard_footer": self.footer_input.value.strip(),
            "dashboard_color": color.upper(),
        }.items():
            set_config_value(interaction.guild.id, key, value)
        await interaction.response.send_message("Dashboard content saved. Use `/dashboard post` or `/dashboard update` to publish it.", ephemeral=True)


class DashboardLinkModal(discord.ui.Modal, title="Add Dashboard Quick Link"):
    label_input = discord.ui.TextInput(label="Button/link label", max_length=80, required=True)
    url_input = discord.ui.TextInput(label="Website URL (https://...)", max_length=500, required=True)
    emoji_input = discord.ui.TextInput(label="Emoji (optional)", max_length=32, required=False)

    async def on_submit(self, interaction: discord.Interaction):
        if not config_permission(interaction):
            return await interaction.response.send_message("Administrator permission required.", ephemeral=True)
        url = self.url_input.value.strip()
        if not re.match(r"^https?://", url, re.I):
            return await interaction.response.send_message("Enter a valid HTTP or HTTPS URL.", ephemeral=True)
        cfg = get_server_config(interaction.guild.id)
        links = list(cfg.get("dashboard_links", []))
        if len(links) >= 25:
            return await interaction.response.send_message("You can add up to 25 dashboard links.", ephemeral=True)
        links.append({"label": self.label_input.value.strip(), "url": url, "emoji": self.emoji_input.value.strip()})
        set_config_value(interaction.guild.id, "dashboard_links", links)
        await interaction.response.send_message("Quick link added. Use `/dashboard update` to refresh the panel.", ephemeral=True)


class DashboardRemoveLinkSelect(discord.ui.Select):
    def __init__(self, owner_id, guild_id):
        self.owner_id = owner_id
        self.guild_id = guild_id
        links = get_server_config(guild_id).get("dashboard_links", [])
        options = [discord.SelectOption(label=str(x.get("label", "Link"))[:100], value=str(i)) for i, x in enumerate(links[:25])]
        super().__init__(placeholder="Choose a quick link to remove", min_values=1, max_values=1, options=options or [discord.SelectOption(label="No links configured", value="none")], disabled=not options)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            return await interaction.response.send_message("Only the administrator who opened this menu can use it.", ephemeral=True)
        if self.values[0] == "none":
            return await interaction.response.send_message("There are no dashboard links to remove.", ephemeral=True)
        cfg = get_server_config(self.guild_id)
        links = list(cfg.get("dashboard_links", []))
        index = int(self.values[0])
        if index >= len(links):
            return await interaction.response.send_message("That link no longer exists. Reopen dashboard settings.", ephemeral=True)
        removed = links.pop(index)
        set_config_value(self.guild_id, "dashboard_links", links)
        await interaction.response.send_message(f"Removed dashboard link **{removed.get('label', 'Link')}**. Use `/dashboard update` to refresh the panel.", ephemeral=True)


class DashboardQuickLinksView(discord.ui.View):
    def __init__(self, guild_id):
        super().__init__(timeout=None)
        links = get_server_config(guild_id).get("dashboard_links", [])
        for item in links[:25]:
            url = str(item.get("url", ""))
            label = str(item.get("label", "Open link"))[:80]
            if not url.startswith(("https://", "http://")):
                continue
            button = discord.ui.Button(label=label, url=url, style=discord.ButtonStyle.link, emoji=(str(item.get("emoji"))[:32] or None))
            self.add_item(button)


class DashboardSettingsView(discord.ui.View):
    def __init__(self, owner_id, guild_id):
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.guild_id = guild_id
        self.add_item(DashboardRemoveLinkSelect(owner_id, guild_id))

    async def interaction_check(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the administrator who opened this menu can use it.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Edit Panel Content", emoji="📝", style=discord.ButtonStyle.primary, row=1)
    async def edit_content(self, interaction, button):
        await interaction.response.send_modal(DashboardContentModal(self.guild_id))

    @discord.ui.button(label="Add Quick Link", emoji="➕", style=discord.ButtonStyle.success, row=1)
    async def add_link(self, interaction, button):
        await interaction.response.send_modal(DashboardLinkModal())


class ConfigFeatureOpenButton(discord.ui.Button):
    def __init__(self, owner_id, feature):
        self.owner_id = owner_id
        self.feature = feature
        super().__init__(label="Dashboard Settings" if feature == "dashboard" else "Application Settings", style=discord.ButtonStyle.secondary, emoji="🖥️" if feature == "dashboard" else "📝", row=3)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            return await interaction.response.send_message("Only the administrator who opened this menu can use it.", ephemeral=True)
        if self.feature == "dashboard":
            cfg = get_server_config(interaction.guild.id)
            channel = interaction.guild.get_channel(int(cfg.get("dashboard_channel") or 0)) if cfg.get("dashboard_channel") else None
            text = (f"**Dashboard Settings**\nPost channel: {channel.mention if channel else 'Not set — choose Dashboard post channel in the configuration selector'}\n"
                    f"Title: **{cfg.get('dashboard_title', 'Welcome')}**\nQuick links: **{len(cfg.get('dashboard_links', []))}**\n\n"
                    "Edit the panel, add/remove quick links, and use `/dashboard post` or `/dashboard update` to publish it.")
            await interaction.response.send_message(text, view=DashboardSettingsView(self.owner_id, interaction.guild.id), ephemeral=True)
        else:
            await interaction.response.send_message("Use `/applications` to create and manage application forms. Set the panel channel, review channel, accepted role, and reviewer roles in this configuration menu.", ephemeral=True)


# ==================================================
# NEXORA-STYLE APPLICATION SYSTEM (PYTHON / discord.py)
# ==================================================

class ApplicationCreateModal(discord.ui.Modal, title="Create Application"):
    name_input = discord.ui.TextInput(label="Application name", max_length=80, required=True)
    description_input = discord.ui.TextInput(label="Panel description", style=discord.TextStyle.paragraph, max_length=1000, required=True)

    async def on_submit(self, interaction):
        cfg = get_server_config(interaction.guild.id)
        apps = list(cfg.get("applications", []))
        if len(apps) >= 25:
            return await interaction.response.send_message("You can create up to 25 application forms.", ephemeral=True)
        app = {"id": str(discord.utils.time_snowflake(discord.utils.utcnow())), "name": self.name_input.value.strip(), "description": self.description_input.value.strip(), "questions": []}
        apps.append(app)
        set_config_value(interaction.guild.id, "applications", apps)
        await interaction.response.send_message(f"Created **{app['name']}**. Reopen `/applications` to add questions and post its panel.", ephemeral=True)


class ApplicationEditModal(discord.ui.Modal, title="Edit Application"):
    def __init__(self, guild_id, app_id):
        super().__init__()
        self.guild_id, self.app_id = guild_id, app_id
        app = next((x for x in get_server_config(guild_id).get("applications", []) if x.get("id") == app_id), None)
        self.name_input = discord.ui.TextInput(label="Application name", max_length=80, required=True, default=str(app.get("name", ""))[:80] if app else "")
        self.description_input = discord.ui.TextInput(label="Panel description", style=discord.TextStyle.paragraph, max_length=1000, required=True, default=str(app.get("description", ""))[:1000] if app else "")
        self.add_item(self.name_input)
        self.add_item(self.description_input)

    async def on_submit(self, interaction):
        cfg = get_server_config(self.guild_id)
        for app in cfg.get("applications", []):
            if app.get("id") == self.app_id:
                app["name"] = self.name_input.value.strip()
                app["description"] = self.description_input.value.strip()
                set_config_value(self.guild_id, "applications", cfg["applications"])
                return await interaction.response.send_message("Application updated.", ephemeral=True)
        await interaction.response.send_message("That application no longer exists.", ephemeral=True)


class ApplicationQuestionModal(discord.ui.Modal, title="Edit Application Question"):
    def __init__(self, guild_id, app_id, index=None):
        super().__init__()
        self.guild_id, self.app_id, self.index = guild_id, app_id, index
        app = next((x for x in get_server_config(guild_id).get("applications", []) if x.get("id") == app_id), None)
        default = str(app.get("questions", [])[index])[:500] if app and index is not None and index < len(app.get("questions", [])) else ""
        self.question_input = discord.ui.TextInput(label="Question", style=discord.TextStyle.paragraph, max_length=500, required=True, default=default)
        self.add_item(self.question_input)

    async def on_submit(self, interaction):
        cfg = get_server_config(self.guild_id)
        app = next((x for x in cfg.get("applications", []) if x.get("id") == self.app_id), None)
        if not app:
            return await interaction.response.send_message("That application no longer exists.", ephemeral=True)
        questions = list(app.get("questions", []))
        if self.index is None:
            if len(questions) >= 30:
                return await interaction.response.send_message("Each application can have up to 30 questions.", ephemeral=True)
            questions.append(self.question_input.value.strip())
        elif self.index < len(questions):
            questions[self.index] = self.question_input.value.strip()
        else:
            return await interaction.response.send_message("That question no longer exists.", ephemeral=True)
        app["questions"] = questions
        set_config_value(self.guild_id, "applications", cfg["applications"])
        await interaction.response.send_message("Application question saved.", ephemeral=True)


class ApplicationPanelView(discord.ui.View):
    def __init__(self, guild_id, app_id):
        super().__init__(timeout=None)
        self.guild_id, self.app_id = int(guild_id), str(app_id)
        button = discord.ui.Button(label="Apply Now", emoji="📝", style=discord.ButtonStyle.success, custom_id=f"miami_systems_apply:{self.guild_id}:{self.app_id}")
        button.callback = self.apply_callback
        self.add_item(button)

    async def apply_callback(self, interaction):
        cfg = get_server_config(self.guild_id)
        app = next((x for x in cfg.get("applications", []) if x.get("id") == self.app_id), None)
        if not app or not app.get("questions"):
            return await interaction.response.send_message("This application is no longer available.", ephemeral=True)
        if not cfg.get("application_review_channel"):
            return await interaction.response.send_message("Applications are not fully configured. Please contact staff.", ephemeral=True)
        key = (self.guild_id, interaction.user.id)
        if key in application_sessions:
            return await interaction.response.send_message("You already have an application in progress. Check your DMs.", ephemeral=True)
        application_sessions[key] = {"guild_id": self.guild_id, "app_id": self.app_id, "app_name": app["name"], "questions": list(app["questions"]), "answers": [], "index": 0}
        try:
            await interaction.user.send(f"**{app['name']} Application**\nThanks for applying to **{interaction.guild.name if interaction.guild else 'our server'}**. Answer each question in a separate DM. Type `cancel` to stop.\n\n**Question 1/{len(app['questions'])}:**\n{app['questions'][0]}")
        except discord.Forbidden:
            application_sessions.pop(key, None)
            return await interaction.response.send_message("I couldn't DM you. Enable Direct Messages for this server, then try again.", ephemeral=True)
        await interaction.response.send_message("Check your DMs — I sent the first application question.", ephemeral=True)


class ApplicationReviewView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def _decide(self, interaction, accepted):
        if not interaction.guild or not interaction.message.embeds:
            return await interaction.response.send_message("This review message is missing its application details.", ephemeral=True)
        cfg = get_server_config(interaction.guild.id)
        permitted = interaction.user.guild_permissions.administrator or member_has_configured_role(interaction.user, "application_review_permissions")
        if not permitted:
            return await interaction.response.send_message("Only configured application reviewers can review applications.", ephemeral=True)
        data = load_application_data()
        footer = interaction.message.embeds[0].footer.text if interaction.message.embeds[0].footer else ""
        match = re.search(r"Submission ID:\s*(\d+)", footer)
        submission = data["submissions"].get(match.group(1)) if match else None
        if not submission or submission.get("guild_id") != interaction.guild.id:
            return await interaction.response.send_message("This application submission could not be found.", ephemeral=True)
        if submission.get("status") != "Pending":
            return await interaction.response.send_message(f"This application has already been {submission.get('status', 'reviewed').lower()}.", ephemeral=True)
        status = "Accepted" if accepted else "Declined"
        submission["status"] = status
        submission["reviewed_by"] = interaction.user.id
        submission["reviewed_at"] = datetime.now(timezone.utc).isoformat()
        save_application_data(data)
        role_note = ""
        if accepted:
            configured_role_ids = cfg.get("application_accepted_roles", [])
            if not isinstance(configured_role_ids, list):
                configured_role_ids = [configured_role_ids] if configured_role_ids else []

            # Include the previous single-role setting for servers upgrading from older versions.
            legacy_role_id = cfg.get("application_accepted_role")
            if legacy_role_id and str(legacy_role_id) not in {str(x) for x in configured_role_ids}:
                configured_role_ids.append(legacy_role_id)

            member = interaction.guild.get_member(int(submission["applicant_id"]))
            if member is None:
                try:
                    member = await interaction.guild.fetch_member(int(submission["applicant_id"]))
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    member = None

            if not configured_role_ids:
                role_note = "\nNo application accepted roles are configured."
            elif member is None:
                role_note = "\nCould not find the applicant in this server; no roles were assigned."
            else:
                assigned_roles = []
                failed_roles = []
                for role_id in configured_role_ids:
                    try:
                        role = interaction.guild.get_role(int(role_id))
                    except (TypeError, ValueError):
                        role = None
                    if role is None or not bot_can_manage_role(interaction.guild, role):
                        failed_roles.append(str(role_id))
                        continue
                    if role in member.roles:
                        assigned_roles.append(role)
                        continue
                    try:
                        await member.add_roles(role, reason="Application accepted")
                        assigned_roles.append(role)
                    except discord.HTTPException:
                        failed_roles.append(str(role_id))

                if assigned_roles:
                    role_note = "\nAccepted roles assigned: " + ", ".join(role.mention for role in assigned_roles)
                if failed_roles:
                    role_note += "\nSome roles could not be assigned. Check that the bot's role is above each configured role."
        old = interaction.message.embeds[0]
        updated = discord.Embed.from_dict(old.to_dict())
        updated.color = discord.Color.green() if accepted else discord.Color.red()
        updated.add_field(name="Decision", value=f"{status} by {interaction.user.mention}{role_note}", inline=False)
        await interaction.response.edit_message(embed=updated, view=None)
        try:
            user = await bot.fetch_user(int(submission["applicant_id"]))
            await user.send(f"Your **{submission['application_name']}** application in **{interaction.guild.name}** has been **{status.lower()}**.")
        except (discord.Forbidden, discord.NotFound, discord.HTTPException):
            pass

    @discord.ui.button(label="Accept", emoji="✅", style=discord.ButtonStyle.success, custom_id="miami_systems_application_accept")
    async def accept(self, interaction, button):
        await self._decide(interaction, True)

    @discord.ui.button(label="Decline", emoji="❌", style=discord.ButtonStyle.danger, custom_id="miami_systems_application_decline")
    async def decline(self, interaction, button):
        await self._decide(interaction, False)


class ApplicationQuestionSelect(discord.ui.Select):
    def __init__(self, owner_id, guild_id, app_id, page=0):
        self.owner_id, self.guild_id, self.app_id, self.page = owner_id, guild_id, app_id, page
        app = next((x for x in get_server_config(guild_id).get("applications", []) if x.get("id") == app_id), None)
        questions = app.get("questions", []) if app else []
        start = page * 25
        page_questions = questions[start:start + 25]
        options = [
            discord.SelectOption(
                label=f"Question {start + offset + 1}",
                description=str(question)[:90],
                value=str(start + offset)
            )
            for offset, question in enumerate(page_questions)
        ]
        super().__init__(
            placeholder=f"Choose a question (page {page + 1})",
            min_values=1,
            max_values=1,
            options=options or [discord.SelectOption(label="No questions on this page", value="none")],
            disabled=not options,
            row=0
        )

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            return await interaction.response.send_message("Only the administrator who opened this menu can use it.", ephemeral=True)
        if self.values[0] == "none":
            return await interaction.response.send_message("Add a question first.", ephemeral=True)
        index = int(self.values[0])
        selected_application_questions[(self.guild_id, self.owner_id, self.app_id)] = index
        await interaction.response.send_message(f"Selected question {index + 1}.", ephemeral=True)


selected_application_questions = {}


class ApplicationQuestionManagerView(discord.ui.View):
    def __init__(self, owner_id, guild_id, app_id, page=0):
        super().__init__(timeout=300)
        self.owner_id, self.guild_id, self.app_id = owner_id, guild_id, app_id
        self.page = max(0, int(page))
        self._refresh_question_controls()

    def _question_count(self):
        app = next((x for x in get_server_config(self.guild_id).get("applications", []) if x.get("id") == self.app_id), None)
        return len(app.get("questions", [])) if app else 0

    def _refresh_question_controls(self):
        for child in list(self.children):
            if isinstance(child, ApplicationQuestionSelect) or getattr(child, "custom_id", "") in {
                f"miami_systems_app_q_prev:{self.guild_id}:{self.app_id}",
                f"miami_systems_app_q_next:{self.guild_id}:{self.app_id}"
            }:
                self.remove_item(child)

        count = self._question_count()
        max_page = max(0, (count - 1) // 25)
        self.page = min(self.page, max_page)
        self.add_item(ApplicationQuestionSelect(self.owner_id, self.guild_id, self.app_id, self.page))

        previous = discord.ui.Button(
            label="Previous Page", emoji="⬅️", style=discord.ButtonStyle.secondary,
            row=2, disabled=self.page <= 0,
            custom_id=f"miami_systems_app_q_prev:{self.guild_id}:{self.app_id}"
        )
        next_page = discord.ui.Button(
            label="Next Page", emoji="➡️", style=discord.ButtonStyle.secondary,
            row=2, disabled=(self.page + 1) * 25 >= count,
            custom_id=f"miami_systems_app_q_next:{self.guild_id}:{self.app_id}"
        )

        async def previous_callback(interaction):
            if interaction.user.id != self.owner_id:
                return await interaction.response.send_message("Only the administrator who opened this menu can use it.", ephemeral=True)
            self.page = max(0, self.page - 1)
            self._refresh_question_controls()
            await interaction.response.edit_message(view=self)

        async def next_callback(interaction):
            if interaction.user.id != self.owner_id:
                return await interaction.response.send_message("Only the administrator who opened this menu can use it.", ephemeral=True)
            self.page += 1
            self._refresh_question_controls()
            await interaction.response.edit_message(view=self)

        previous.callback = previous_callback
        next_page.callback = next_callback
        self.add_item(previous)
        self.add_item(next_page)

    async def interaction_check(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the administrator who opened this menu can use it.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Add Question", emoji="➕", style=discord.ButtonStyle.success, row=1)
    async def add_question(self, interaction, button):
        await interaction.response.send_modal(ApplicationQuestionModal(self.guild_id, self.app_id))

    @discord.ui.button(label="Edit Selected", emoji="✏️", style=discord.ButtonStyle.primary, row=1)
    async def edit_question(self, interaction, button):
        index = selected_application_questions.get((self.guild_id, self.owner_id, self.app_id))
        if index is None:
            return await interaction.response.send_message("Select a question first.", ephemeral=True)
        await interaction.response.send_modal(ApplicationQuestionModal(self.guild_id, self.app_id, index))

    @discord.ui.button(label="Remove Selected", emoji="🗑️", style=discord.ButtonStyle.danger, row=1)
    async def remove_question(self, interaction, button):
        index = selected_application_questions.get((self.guild_id, self.owner_id, self.app_id))
        cfg = get_server_config(self.guild_id)
        app = next((x for x in cfg.get("applications", []) if x.get("id") == self.app_id), None)
        if app is None or index is None or index >= len(app.get("questions", [])):
            return await interaction.response.send_message("Select a valid question first.", ephemeral=True)
        removed = app["questions"].pop(index)
        set_config_value(self.guild_id, "applications", cfg["applications"])
        selected_application_questions.pop((self.guild_id, self.owner_id, self.app_id), None)
        self._refresh_question_controls()
        await interaction.response.edit_message(
            content=f"Removed question: {str(removed)[:150]}\nUse the page buttons to browse the remaining questions.",
            view=self
        )


class ApplicationManagerView(discord.ui.View):
    def __init__(self, owner_id, guild_id):
        super().__init__(timeout=300)
        self.owner_id, self.guild_id = owner_id, guild_id
        self.add_item(ApplicationSelect(owner_id, guild_id))

    async def interaction_check(self, interaction):
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Only the administrator who opened this menu can use it.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Add Application", emoji="➕", style=discord.ButtonStyle.success, row=1)
    async def add_app(self, interaction, button):
        await interaction.response.send_modal(ApplicationCreateModal())

    @discord.ui.button(label="Edit Selected", emoji="✏️", style=discord.ButtonStyle.primary, row=1)
    async def edit_app(self, interaction, button):
        app_id = selected_application_ids.get((self.guild_id, self.owner_id))
        if not app_id:
            return await interaction.response.send_message("Select an application first.", ephemeral=True)
        await interaction.response.send_modal(ApplicationEditModal(self.guild_id, app_id))

    @discord.ui.button(label="Remove Selected", emoji="🗑️", style=discord.ButtonStyle.danger, row=1)
    async def remove_app(self, interaction, button):
        app_id = selected_application_ids.get((self.guild_id, self.owner_id))
        cfg = get_server_config(self.guild_id)
        apps = list(cfg.get("applications", []))
        if not app_id or not any(x.get("id") == app_id for x in apps):
            return await interaction.response.send_message("Select an application first.", ephemeral=True)
        removed = next(x for x in apps if x.get("id") == app_id)
        apps = [x for x in apps if x.get("id") != app_id]
        set_config_value(self.guild_id, "applications", apps)
        selected_application_ids.pop((self.guild_id, self.owner_id), None)
        await interaction.response.send_message(f"Removed application **{removed.get('name', 'Application')}**. Existing submissions remain in the review archive.", ephemeral=True)

    @discord.ui.button(label="Manage Questions", emoji="🛠️", style=discord.ButtonStyle.secondary, row=2)
    async def manage_questions(self, interaction, button):
        app_id = selected_application_ids.get((self.guild_id, self.owner_id))
        if not app_id:
            return await interaction.response.send_message("Select an application first.", ephemeral=True)
        app = next((x for x in get_server_config(self.guild_id).get("applications", []) if x.get("id") == app_id), None)
        if not app:
            return await interaction.response.send_message("That application no longer exists.", ephemeral=True)
        question_list = "\n".join(f"**{i + 1}.** {q}" for i, q in enumerate(app.get("questions", []))) or "No questions configured yet."
        await interaction.response.send_message(f"**{app['name']} — Questions**\n{question_list}", view=ApplicationQuestionManagerView(self.owner_id, self.guild_id, app_id), ephemeral=True)

    @discord.ui.button(label="Add Question", emoji="❓", style=discord.ButtonStyle.secondary, row=2)
    async def add_question(self, interaction, button):
        app_id = selected_application_ids.get((self.guild_id, self.owner_id))
        if not app_id:
            return await interaction.response.send_message("Select an application first.", ephemeral=True)
        await interaction.response.send_modal(ApplicationQuestionModal(self.guild_id, app_id))

    @discord.ui.button(label="Post Panel", emoji="📨", style=discord.ButtonStyle.primary, row=2)
    async def post_panel(self, interaction, button):
        app_id = selected_application_ids.get((self.guild_id, self.owner_id))
        cfg = get_server_config(self.guild_id)
        app = next((x for x in cfg.get("applications", []) if x.get("id") == app_id), None)
        if not app or not app.get("questions"):
            return await interaction.response.send_message("Select an application with at least one question.", ephemeral=True)
        channel = interaction.guild.get_channel(int(cfg.get("application_panel_channel") or 0)) if cfg.get("application_panel_channel") else None
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message("Set the Application panel channel in `/config` first.", ephemeral=True)
        embed = discord.Embed(title=f"Georgia Systems | {app['name']}", description=app.get("description", "Click below to apply."), color=discord.Color.from_rgb(124, 58, 237))
        embed.set_footer(text=f"{len(app['questions'])} application question(s)")
        message = await channel.send(embed=embed, view=ApplicationPanelView(self.guild_id, app_id))
        bot.add_view(ApplicationPanelView(self.guild_id, app_id), message_id=message.id)
        await interaction.response.send_message(f"Posted **{app['name']}** in {channel.mention}.", ephemeral=True)


selected_application_ids = {}


class ApplicationSelect(discord.ui.Select):
    def __init__(self, owner_id, guild_id):
        self.owner_id, self.guild_id = owner_id, guild_id
        apps = get_server_config(guild_id).get("applications", [])
        options = [discord.SelectOption(label=str(app.get("name", "Application"))[:100], value=str(app.get("id")), description=f"{len(app.get('questions', []))} question(s)") for app in apps[:25]]
        super().__init__(placeholder="Choose an application to manage", min_values=1, max_values=1, options=options or [discord.SelectOption(label="No applications yet", value="none")], disabled=not options)

    async def callback(self, interaction):
        if interaction.user.id != self.owner_id:
            return await interaction.response.send_message("Only the administrator who opened this menu can use it.", ephemeral=True)
        if self.values[0] == "none":
            return await interaction.response.send_message("Create an application first.", ephemeral=True)
        selected_application_ids[(self.guild_id, self.owner_id)] = self.values[0]
        await interaction.response.send_message(f"Selected application `{self.values[0]}`. Use the buttons to edit it, add questions, or post its panel.", ephemeral=True)


@bot.tree.command(name="applications", description="Create and manage Georgia Systems application forms")
@app_commands.guild_only()
@app_commands.checks.has_permissions(administrator=True)
async def applications_manager_command(interaction: discord.Interaction):
    cfg = get_server_config(interaction.guild.id)
    panel = interaction.guild.get_channel(int(cfg.get("application_panel_channel") or 0)) if cfg.get("application_panel_channel") else None
    review = interaction.guild.get_channel(int(cfg.get("application_review_channel") or 0)) if cfg.get("application_review_channel") else None
    embed = discord.Embed(title="Georgia Systems Applications", description=(f"Panel channel: {panel.mention if panel else 'Not set'}\nReview channel: {review.mention if review else 'Not set'}\nForms: **{len(cfg.get('applications', []))}**\n\nSet the channels and accepted role in `/config`, then create a form below."), color=discord.Color.blurple())
    await interaction.response.send_message(embed=embed, view=ApplicationManagerView(interaction.user.id, interaction.guild.id), ephemeral=True)


# Commands for posting and editing the server dashboard.
dashboard_group = app_commands.Group(name="dashboard", description="Manage the Georgia Systems welcome and information dashboard")


@dashboard_group.command(name="settings", description="Open dashboard editing controls")
@app_commands.guild_only()
@app_commands.checks.has_permissions(administrator=True)
async def dashboard_settings_command(interaction: discord.Interaction):
    cfg = get_server_config(interaction.guild.id)
    channel = interaction.guild.get_channel(int(cfg.get("dashboard_channel") or 0)) if cfg.get("dashboard_channel") else None
    embed = discord.Embed(title="Georgia Systems Dashboard Settings", description=f"Post channel: {channel.mention if channel else 'Not set — select Dashboard post channel in /config'}\nTitle: **{cfg.get('dashboard_title', 'Welcome')}**\nQuick links: **{len(cfg.get('dashboard_links', []))}**\n\nEdit content and quick links here. Publish with `/dashboard post`.", color=discord.Color.blurple())
    await interaction.response.send_message(embed=embed, view=DashboardSettingsView(interaction.user.id, interaction.guild.id), ephemeral=True)


@dashboard_group.command(name="preview", description="Preview the configured dashboard privately")
@app_commands.guild_only()
@app_commands.checks.has_permissions(administrator=True)
async def dashboard_preview_command(interaction: discord.Interaction):
    await interaction.response.send_message(embed=build_dashboard_embed(interaction.guild), ephemeral=True)


@dashboard_group.command(name="post", description="Post the configured dashboard")
@app_commands.guild_only()
@app_commands.checks.has_permissions(administrator=True)
async def dashboard_post_command(interaction: discord.Interaction):
    cfg = get_server_config(interaction.guild.id)
    channel = interaction.guild.get_channel(int(cfg.get("dashboard_channel") or 0)) if cfg.get("dashboard_channel") else None
    if not isinstance(channel, discord.TextChannel):
        return await interaction.response.send_message("Set the Dashboard post channel in `/config` first.", ephemeral=True)
    message = await channel.send(embed=build_dashboard_embed(interaction.guild), view=DashboardQuickLinksView(interaction.guild.id))
    set_config_value(interaction.guild.id, "dashboard_message_id", message.id)
    await interaction.response.send_message(f"Dashboard posted in {channel.mention}.", ephemeral=True)


@dashboard_group.command(name="update", description="Update the previously posted dashboard")
@app_commands.guild_only()
@app_commands.checks.has_permissions(administrator=True)
async def dashboard_update_command(interaction: discord.Interaction):
    cfg = get_server_config(interaction.guild.id)
    channel = interaction.guild.get_channel(int(cfg.get("dashboard_channel") or 0)) if cfg.get("dashboard_channel") else None
    message_id = cfg.get("dashboard_message_id")
    if not isinstance(channel, discord.TextChannel) or not message_id:
        return await interaction.response.send_message("No dashboard message is saved. Set the channel and use `/dashboard post` first.", ephemeral=True)
    try:
        message = await channel.fetch_message(int(message_id))
        await message.edit(embed=build_dashboard_embed(interaction.guild), view=DashboardQuickLinksView(interaction.guild.id))
    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
        return await interaction.response.send_message("I couldn't update the saved dashboard message. Use `/dashboard post` to create a new one.", ephemeral=True)
    await interaction.response.send_message(f"Dashboard updated in {channel.mention}.", ephemeral=True)


def build_dashboard_embed(guild):
    cfg = get_server_config(guild.id)
    theme_palette = {"classic":"5865F2", "midnight":"202225", "emerald":"2ECC71", "crimson":"E74C3C", "violet":"9B59B6"}
    color_text = str(cfg.get("dashboard_color") or theme_palette.get(str(cfg.get("dashboard_theme", "classic")), "5865F2")).lstrip("#")
    color = discord.Color(int(color_text, 16)) if re.fullmatch(r"[0-9a-fA-F]{6}", color_text) else discord.Color.blurple()
    embed = discord.Embed(title=str(cfg.get("dashboard_title") or "Welcome")[:256], description=str(cfg.get("dashboard_description") or "Welcome!")[:2500], color=color)
    if cfg.get("dashboard_footer"):
        embed.set_footer(text=str(cfg["dashboard_footer"])[:200])
    banner = str(cfg.get("dashboard_banner_url") or "")
    if banner.startswith(("https://", "http://")):
        embed.set_image(url=banner)
    if cfg.get("dashboard_stats_enabled", True):
        embed.add_field(name="Live Server Statistics", value=f"Members: **{guild.member_count or 0}**\nRoles: **{len(guild.roles)}**\nChannels: **{len(guild.channels)}**", inline=False)
    links = [x for x in cfg.get("dashboard_links", []) if x.get("label") and str(x.get("url", "")).startswith(("https://", "http://"))]
    if links:
        embed.add_field(name="Quick Links", value="\n".join(f"{x.get('emoji', '')} [{str(x['label'])[:80]}]({x['url']})" for x in links)[:1024], inline=False)
    return embed


@dashboard_group.command(name="theme", description="Choose a dashboard theme")
@app_commands.guild_only()
@app_commands.checks.has_permissions(administrator=True)
@app_commands.choices(theme=[app_commands.Choice(name="Classic Blue", value="classic"), app_commands.Choice(name="Midnight", value="midnight"), app_commands.Choice(name="Emerald", value="emerald"), app_commands.Choice(name="Crimson", value="crimson"), app_commands.Choice(name="Violet", value="violet")])
async def dashboard_theme_command(interaction: discord.Interaction, theme: app_commands.Choice[str]):
    set_config_value(interaction.guild.id, "dashboard_theme", theme.value)
    palette = {"classic":"5865F2", "midnight":"202225", "emerald":"2ECC71", "crimson":"E74C3C", "violet":"9B59B6"}
    set_config_value(interaction.guild.id, "dashboard_color", palette[theme.value])
    await interaction.response.send_message(f"Dashboard theme set to **{theme.name}**. Use `/dashboard update` to refresh the posted panel.", ephemeral=True)


@bot.tree.command(name="dashboardpanel", description="Create and publish an additional custom dashboard panel")
@app_commands.guild_only()
@app_commands.checks.has_permissions(administrator=True)
@app_commands.describe(title="Panel title", description="Panel description", channel="Where to post the panel")
async def dashboard_custom_panel_command(interaction: discord.Interaction, title: app_commands.Range[str, 1, 100], description: app_commands.Range[str, 1, 1500], channel: discord.TextChannel = None):
    cfg = get_server_config(interaction.guild.id)
    palette = {"classic":0x5865F2, "midnight":0x202225, "emerald":0x2ECC71, "crimson":0xE74C3C, "violet":0x9B59B6}
    color = palette.get(str(cfg.get("dashboard_theme", "classic")), 0x5865F2)
    embed = discord.Embed(title=title, description=description, color=color, timestamp=datetime.now(timezone.utc))
    embed.set_footer(text="Georgia Systems Dashboard")
    destination = channel or interaction.channel
    message = await destination.send(embed=embed)
    panels = list(cfg.get("dashboard_panels", []))
    panels.append({"title": title, "description": description, "channel_id": destination.id, "message_id": message.id})
    set_config_value(interaction.guild.id, "dashboard_panels", panels[-20:])
    await interaction.response.send_message(f"Custom dashboard panel **{title}** posted in {destination.mention}.", ephemeral=True)


# Add dashboard command group to the command tree after it is defined.
bot.tree.add_command(dashboard_group)


# ==================================================
# SINGLE CONFIGURATION DASHBOARD
# ==================================================

CONFIG_SETTINGS = [
    ("promotion_ladder", "Promotion ladder", "roles"),
    ("promotion_permissions", "Promotion permissions", "roles"),
    ("infraction_permissions", "Infraction permissions", "roles"),
    ("void_permissions", "Void permissions", "roles"),
    ("appeal_accept_permissions", "Appeal permissions", "roles"),
    ("partnership_approval_permissions", "Partnership approval roles", "roles"),
    ("bot_bypass_roles", "Bot bypass roles", "roles"),
    ("role_bypass_roles", "Security bypass roles", "roles"),
    ("discord_suspended_role", "Discord suspended role", "role"),
    ("weekly_quota_role", "Weekly quota role", "role"),
    ("weekly_quota_amount", "Weekly quota message amount", "number"),
    ("session_ping_role", "Session ping role", "role"),
    ("session_announcement_channel", "Session announcement channel", "channel"),
    ("session_start_message", "Session start message", "text"),
    ("session_start_banner_url", "Session start banner URL", "text"),
    ("session_end_message", "Session end message", "text"),
    ("session_end_banner_url", "Session end banner URL", "text"),
    ("security_log_channel", "Security log channel", "channel"),
    ("promotion_log_channel", "Promotion log channel", "channel"),
    ("infraction_log_channel", "Infraction log channel", "channel"),
    ("partnership_review_channel", "Partnership review channel", "channel"),
    ("partnership_announcement_channel", "Partnership announcement channel", "channel"),
    ("appeal_approval_channel", "Appeal approval channel", "channel"),
    ("ticket_panel_channel", "Ticket panel channel", "channel"),
    ("ticket_transcript_channel", "Ticket transcript channel", "channel"),
    ("report_channel", "User report channel", "channel"),
    ("dashboard_channel", "Dashboard post channel", "channel"),
    ("application_panel_channel", "Application panel channel", "channel"),
    ("application_review_channel", "Application review channel", "channel"),
    ("application_accepted_roles", "Application accepted roles", "roles"),
    ("application_review_permissions", "Application review permissions", "roles"),
    ("punishment:Strike 1", "Strike 1 role", "role"),
    ("punishment:Strike 2", "Strike 2 role", "role"),
    ("punishment:Strike 3", "Strike 3 role", "role"),
    ("punishment:Suspension", "Suspension role", "role"),
    ("punishment:Termination", "Termination role", "role"),
]


def config_dashboard_embed(guild: discord.Guild):
    cfg = get_server_config(guild.id)
    def status(key):
        value = cfg.get(key)
        if isinstance(value, list):
            return f"✅ `{len(value)}` configured" if value else "❌"
        return "✅" if value else "❌"

    embed = discord.Embed(
        title="👁️ Welcome to Georgia Systems",
        description=(
            "👁️ Hi, and thank you for choosing **Georgia Systems**, a multipurpose "
            "security bot made for you. You can edit everything with the menu below!"
        ),
        color=discord.Color.from_rgb(39, 39, 75)
    )
    embed.add_field(
        name="⚙️ Configuration",
        value=(
            f"› Promotion Ladder: {status('promotion_ladder')}\n"
            f"› Promotion Permissions: {status('promotion_permissions')}\n"
            f"› Infraction Permissions: {status('infraction_permissions')}\n"
            f"› Void Permissions: {status('void_permissions')}\n"
            f"› Appeal Permissions: {status('appeal_accept_permissions')}\n"
            f"› Partnership Approval: {status('partnership_approval_permissions')}\n"
            f"› Security Log Channel: {status('security_log_channel')}\n"
            f"› Promotion Log Channel: {status('promotion_log_channel')}\n"
            f"› Infraction Log Channel: {status('infraction_log_channel')}\n"
            f"› Review / Announcement Channels: "
            f"{status('partnership_review_channel')} / {status('partnership_announcement_channel')}\n"
            f"› Appeal Channel: {status('appeal_approval_channel')}\n"
            f"› Weekly Quota Role: {status('weekly_quota_role')}\n"
            f"› Weekly Quota Amount: **{int(cfg.get('weekly_quota_amount', WEEKLY_QUOTA) or WEEKLY_QUOTA)} messages**\n"
            f"› Session Channel: {status('session_announcement_channel')}\n"
            f"› Session Ping Role: {status('session_ping_role')}\n"
            f"› Session Start Banner: {'✅' if cfg.get('session_start_banner_url') else '❌'}\n"
            f"› Session End Banner: {'✅' if cfg.get('session_end_banner_url') else '❌'}\n"
            f"› Suspended Role: {status('discord_suspended_role')}\n"
            f"› Ticket Transcript Channel: {status('ticket_transcript_channel')}\n"
            f"› User Report Channel: {status('report_channel')}\n"
        ),
        inline=False
    )
    ticket_categories = cfg.get("ticket_categories", {})
    panel_channel = guild.get_channel(int(cfg.get("ticket_panel_channel") or 0)) if cfg.get("ticket_panel_channel") else None
    panel_color = cfg.get("ticket_panel_color") or "#27274B"
    panel_details = (
        f"› Name: **{cfg.get('ticket_panel_name') or 'Support'}**\n"
        f"› Panel Channel: {panel_channel.mention if panel_channel else '❌ Not set'}\n"
        f"› Posted: {'✅' if cfg.get('ticket_panel_posted') else '❌'}\n"
        f"› Accent Color: `{panel_color}`\n"
        f"› Display: **Buttons**\n"
        f"› Placement: **Inside Embed**\n"
        f"› Blacklist Roles: **0**\n"
        f"› Panel Blocks: **1**\n"
        f"› Ticket Types: **{len(ticket_categories)} / 10**\n"
        f"› Inactivity Closure: **{int(cfg.get('ticket_inactivity_hours', 24) or 24)} hours**\n"
        f"› Inquiry Prompt: **{str(cfg.get('ticket_inquiry_prompt') or 'What is your inquiry?')[:60]}**\n"
    )
    embed.add_field(name="🎟️ Ticket Panel", value=panel_details, inline=False)
    dashboard_channel = guild.get_channel(int(cfg.get("dashboard_channel") or 0)) if cfg.get("dashboard_channel") else None
    app_panel = guild.get_channel(int(cfg.get("application_panel_channel") or 0)) if cfg.get("application_panel_channel") else None
    app_review = guild.get_channel(int(cfg.get("application_review_channel") or 0)) if cfg.get("application_review_channel") else None
    accepted_role_ids = cfg.get("application_accepted_roles", [])
    if not isinstance(accepted_role_ids, list):
        accepted_role_ids = [accepted_role_ids] if accepted_role_ids else []
    if not accepted_role_ids and cfg.get("application_accepted_role"):
        accepted_role_ids = [cfg["application_accepted_role"]]
    accepted_roles = []
    for role_id in accepted_role_ids:
        try:
            role = guild.get_role(int(role_id))
        except (TypeError, ValueError):
            role = None
        if role is not None and role not in accepted_roles:
            accepted_roles.append(role)
    accepted_roles_text = ", ".join(role.mention for role in accepted_roles) or "❌ Not set"
    embed.add_field(
        name="🖥️ Dashboard",
        value=(f"› Channel: {dashboard_channel.mention if dashboard_channel else '❌ Not set'}\n"
               f"› Title: **{str(cfg.get('dashboard_title') or 'Welcome')[:100]}**\n"
               f"› Quick Links: **{len(cfg.get('dashboard_links', []))}**"),
        inline=False
    )
    embed.add_field(
        name="📝 Applications",
        value=(f"› Panel Channel: {app_panel.mention if app_panel else '❌ Not set'}\n"
               f"› Review Channel: {app_review.mention if app_review else '❌ Not set'}\n"
               f"› Accepted Roles: {accepted_roles_text}\n"
               f"› Reviewer Roles: {status('application_review_permissions')}\n"
               f"› Forms: **{len(cfg.get('applications', []))}**"),
        inline=False
    )
    embed.add_field(
        name="🛡️ Permissions",
        value=(
            f"› Bot Bypass Roles: {status('bot_bypass_roles')}\n"
            f"› Manager / Security Bypass: {status('role_bypass_roles')}"
        ),
        inline=False
    )
    punishment_lines = []
    for name in PUNISHMENT_NAMES:
        rid = cfg.get("punishment_roles", {}).get(name)
        role = guild.get_role(int(rid)) if rid else None
        punishment_lines.append(f"› {name}: {role.mention if role else '❌'}")
    embed.add_field(name="⚖️ Punishment Roles", value="\n".join(punishment_lines), inline=False)
    embed.set_footer(text=f"{guild.name} • Select a setting below to edit it")
    return embed


class ConfigSettingSelect(discord.ui.Select):
    def __init__(self, start=0, end=25):
        options = [
            discord.SelectOption(label=label, value=key, description=f"Edit {label.lower()}")
            for key, label, _kind in CONFIG_SETTINGS[start:end]
        ]
        super().__init__(
            placeholder="Edit configuration..." if start == 0 else "More configuration settings...",
            min_values=1, max_values=1, options=options, row=0 if start == 0 else 1
        )

    async def callback(self, interaction: discord.Interaction):
        key = self.values[0]
        label, kind = next((label, kind) for k, label, kind in CONFIG_SETTINGS if k == key)
        view = ConfigEditView(interaction.user.id, key, label, kind)
        await interaction.response.edit_message(
            content=f"**Editing: {label}**\nChoose the value below, then return to the dashboard.",
            embed=config_dashboard_embed(interaction.guild),
            view=view
        )


class ConfigRoleSelect(discord.ui.RoleSelect):
    def __init__(self, owner_id, key, label, multiple):
        self.owner_id, self.key, self.label, self.multiple = owner_id, key, label, multiple
        super().__init__(
            placeholder=f"Select {label.lower()}",
            min_values=0,
            max_values=25 if multiple else 1
        )

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            return await interaction.response.send_message("Only the administrator who opened this menu can edit it.", ephemeral=True)
        guild = interaction.guild
        selected = list(self.values)
        if self.key.startswith("punishment:"):
            cfg = get_server_config(guild.id)
            punishment = self.key.split(":", 1)[1]
            cfg["punishment_roles"][punishment] = selected[0].id if selected else None
            set_config_value(guild.id, "punishment_roles", cfg["punishment_roles"])
        elif self.multiple:
            if self.key == "promotion_ladder":
                selected.sort(key=lambda role: role.position)
            set_config_value(guild.id, self.key, [role.id for role in selected])
        else:
            set_config_value(guild.id, self.key, selected[0].id if selected else None)
        await interaction.response.edit_message(
            content=f"✅ Updated **{self.label}**.",
            embed=config_dashboard_embed(guild),
            view=ConfigDashboardView(self.owner_id)
        )


class ConfigChannelSelect(discord.ui.ChannelSelect):
    def __init__(self, owner_id, key, label):
        self.owner_id, self.key, self.label = owner_id, key, label
        super().__init__(
            placeholder=f"Select {label.lower()}",
            min_values=0, max_values=1,
            channel_types=[discord.ChannelType.text, discord.ChannelType.news]
        )

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            return await interaction.response.send_message("Only the administrator who opened this menu can edit it.", ephemeral=True)
        channel = self.values[0] if self.values else None
        set_config_value(interaction.guild.id, self.key, channel.id if channel else None)
        await interaction.response.edit_message(
            content=f"✅ Updated **{self.label}**.",
            embed=config_dashboard_embed(interaction.guild),
            view=ConfigDashboardView(self.owner_id)
        )


class QuotaAmountModal(discord.ui.Modal):
    def __init__(self, guild_id):
        super().__init__(title="Set Weekly Message Quota")
        self.guild_id = guild_id
        current = get_server_config(guild_id).get("weekly_quota_amount", WEEKLY_QUOTA)
        self.amount = discord.ui.TextInput(
            label="Required messages per week",
            placeholder="Enter a number from 1 to 100000",
            default=str(current),
            min_length=1,
            max_length=6,
            required=True
        )
        self.add_item(self.amount)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            amount = int(self.amount.value.strip())
        except ValueError:
            return await interaction.response.send_message("Enter a whole number between 1 and 100000.", ephemeral=True)
        if not 1 <= amount <= 100000:
            return await interaction.response.send_message("The weekly quota must be between 1 and 100000 messages.", ephemeral=True)
        set_server_config_value(self.guild_id, "weekly_quota_amount", amount)
        await interaction.response.send_message(
            f"✅ Weekly message quota set to **{amount} messages per week**.",
            ephemeral=True
        )


class QuotaAmountButton(discord.ui.Button):
    def __init__(self, owner_id):
        super().__init__(label="Set message amount", style=discord.ButtonStyle.primary)
        self.owner_id = owner_id

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            return await interaction.response.send_message("Only the administrator who opened this configuration menu can use it.", ephemeral=True)
        await interaction.response.send_modal(QuotaAmountModal(interaction.guild.id))


class ConfigTextModal(discord.ui.Modal):
    def __init__(self, owner_id, guild_id, key, label):
        self.owner_id = owner_id
        self.guild_id = guild_id
        self.key = key
        self.setting_label = label
        cfg = get_server_config(guild_id)
        is_url = key.endswith("banner_url")
        super().__init__(title=f"Edit {label}"[:45])
        self.value_input = discord.ui.TextInput(
            label=("Image URL (HTTPS)" if is_url else label)[:45],
            style=discord.TextStyle.paragraph if not is_url else discord.TextStyle.short,
            required=False,
            max_length=500 if is_url else 1000,
            default=str(cfg.get(key) or "")[:(500 if is_url else 1000)],
            placeholder="Paste a direct image URL" if is_url else "Enter the message to send"
        )
        self.add_item(self.value_input)

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            return await interaction.response.send_message(
                "Only the administrator who opened this menu can edit it.", ephemeral=True
            )
        value = self.value_input.value.strip()
        if self.key.endswith("banner_url") and value and not re.match(r"^https://", value, re.I):
            return await interaction.response.send_message(
                "Please use a direct HTTPS image URL, or leave it blank to remove the banner.",
                ephemeral=True
            )
        set_server_config_value(self.guild_id, self.key, value)
        await interaction.response.send_message(
            f"Updated **{self.setting_label}**.", ephemeral=True
        )


class ConfigTextButton(discord.ui.Button):
    def __init__(self, owner_id, key, label):
        super().__init__(label=f"Edit {label}"[:80], style=discord.ButtonStyle.primary)
        self.owner_id = owner_id
        self.key = key
        self.setting_label = label

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            return await interaction.response.send_message(
                "Only the administrator who opened this menu can use it.", ephemeral=True
            )
        await interaction.response.send_modal(
            ConfigTextModal(self.owner_id, interaction.guild.id, self.key, self.setting_label)
        )


class ConfigEditView(discord.ui.View):
    def __init__(self, owner_id, key, label, kind):
        super().__init__(timeout=300)
        self.owner_id = owner_id
        multiple = kind == "roles"
        if kind in ("roles", "role"):
            self.add_item(ConfigRoleSelect(owner_id, key, label, multiple))
        elif kind == "number":
            self.add_item(QuotaAmountButton(owner_id))
        elif kind == "text":
            self.add_item(ConfigTextButton(owner_id, key, label))
        else:
            self.add_item(ConfigChannelSelect(owner_id, key, label))
        self.add_item(ConfigBackButton(owner_id))


class ConfigBackButton(discord.ui.Button):
    def __init__(self, owner_id):
        super().__init__(label="Back to configuration", style=discord.ButtonStyle.secondary)
        self.owner_id = owner_id

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            return await interaction.response.send_message("Only the administrator who opened this menu can use it.", ephemeral=True)
        await interaction.response.edit_message(
            content="Choose a setting from **Edit configuration...**.",
            embed=config_dashboard_embed(interaction.guild),
            view=ConfigDashboardView(self.owner_id)
        )



class TicketPanelEditSelect(discord.ui.Select):
    def __init__(self, owner_id):
        self.owner_id = owner_id
        options = [
            discord.SelectOption(label="Panel Name", value="ticket_panel_name", description="Change the panel title"),
            discord.SelectOption(label="Panel Description", value="ticket_panel_description", description="Change the panel text"),
            discord.SelectOption(label="Accent Color", value="ticket_panel_color", description="Set a HEX color"),
        ]
        super().__init__(placeholder="Edit this panel...", min_values=1, max_values=1, options=options, row=2)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            return await interaction.response.send_message("Only the administrator who opened this menu can edit it.", ephemeral=True)
        key = self.values[0]
        await interaction.response.send_modal(TicketPanelValueModal(self.owner_id, interaction.guild.id, key))


class TicketPanelValueModal(discord.ui.Modal):
    def __init__(self, owner_id, guild_id, key):
        self.owner_id, self.guild_id, self.key = owner_id, guild_id, key
        labels = {
            "ticket_panel_name": ("Panel Name", 1, 100),
            "ticket_panel_description": ("Panel Description", 1, 4000),
            "ticket_panel_color": ("Accent Color (HEX)", 7, 7)
        }
        label, min_len, max_len = labels[key]
        super().__init__(title=f"Edit {label}")
        self.value_input = discord.ui.TextInput(
            label=label, required=True, min_length=min_len, max_length=max_len,
            style=discord.TextStyle.paragraph if key == "ticket_panel_description" else discord.TextStyle.short,
            default=str(get_server_config(self.guild_id).get(key) or (
                "#27274B" if key == "ticket_panel_color" else
                "Support" if key == "ticket_panel_name" else
                "Need assistance?\n\nSelect a button below to open a private ticket."
            ))
        )
        self.add_item(self.value_input)

    async def on_submit(self, interaction: discord.Interaction):
        value = self.value_input.value.strip()
        if self.key == "ticket_panel_color" and not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            return await interaction.response.send_message("Enter a HEX color such as `#27274B`.", ephemeral=True)
        set_server_config_value(interaction.guild.id, self.key, value)
        await interaction.response.send_message(
            f"✅ Updated the ticket panel. Run `/ticketpanel` to publish the changes.",
            ephemeral=True
        )


class GeorgiaSystemsAutomationSettingsModal(discord.ui.Modal, title="Georgia Systems Automation Settings"):
    def __init__(self, guild_id):
        super().__init__()
        self.guild_id = guild_id
        cfg = get_server_config(guild_id)
        self.inactivity = discord.ui.TextInput(label="Ticket inactivity close time (hours)", default=str(cfg.get("ticket_inactivity_hours", 24)), max_length=3, required=True)
        self.prompt = discord.ui.TextInput(label="Ticket inquiry prompt", default=str(cfg.get("ticket_inquiry_prompt", "What is your inquiry?"))[:45], max_length=45, required=True)
        self.account_age = discord.ui.TextInput(label="Suspicious account age threshold (days)", default=str(cfg.get("suspicious_account_age_days", 7)), max_length=3, required=True)
        for item in (self.inactivity, self.prompt, self.account_age): self.add_item(item)
    async def on_submit(self, interaction: discord.Interaction):
        try:
            hours = int(self.inactivity.value)
            age = int(self.account_age.value)
        except ValueError:
            return await interaction.response.send_message("Hours and account age must be whole numbers.", ephemeral=True)
        if not 2 <= hours <= 720 or not 0 <= age <= 365:
            return await interaction.response.send_message("Use 2–720 hours and 0–365 days.", ephemeral=True)
        set_server_config_value(self.guild_id, "ticket_inactivity_hours", hours)
        set_server_config_value(self.guild_id, "ticket_inquiry_prompt", self.prompt.value.strip())
        set_server_config_value(self.guild_id, "suspicious_account_age_days", age)
        await interaction.response.send_message(f"Settings saved. Tickets are reminded after {hours // 2} hours and close after {hours} hours. The inquiry prompt and suspicious-account threshold were also updated.", ephemeral=True)


class GeorgiaSystemsAutomationSettingsButton(discord.ui.Button):
    def __init__(self, owner_id):
        super().__init__(label="Ticket & Security Automation", style=discord.ButtonStyle.primary, emoji="⚙️")
        self.owner_id = owner_id
    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.owner_id:
            return await interaction.response.send_message("Only the administrator who opened this menu can use it.", ephemeral=True)
        await interaction.response.send_modal(GeorgiaSystemsAutomationSettingsModal(interaction.guild.id))


class ConfigDashboardView(discord.ui.View):
    def __init__(self, owner_id):
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.add_item(ConfigSettingSelect(0, 25))
        if len(CONFIG_SETTINGS) > 25:
            self.add_item(ConfigSettingSelect(25, 50))
        self.add_item(TicketPanelEditSelect(owner_id))
        self.add_item(GeorgiaSystemsAutomationSettingsButton(owner_id))
        self.add_item(ConfigFeatureOpenButton(owner_id, "dashboard"))
        self.add_item(ConfigFeatureOpenButton(owner_id, "applications"))

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Only the administrator who opened this configuration menu can use it.",
                ephemeral=True
            )
            return False
        return True


@bot.tree.command(name="config", description="Open the server configuration dashboard")
@app_commands.checks.has_permissions(administrator=True)
async def config_dashboard_command(interaction: discord.Interaction):
    view = ConfigDashboardView(interaction.user.id)
    await interaction.response.send_message(
        "Choose a setting from **Edit configuration...**.",
        embed=config_dashboard_embed(interaction.guild),
        view=view,
        ephemeral=True
    )


class UserReportModal(discord.ui.Modal, title="Submit a User Report"):
    reported_input = discord.ui.TextInput(label="User ID or @mention", max_length=100, required=True)
    reason_input = discord.ui.TextInput(label="What happened?", style=discord.TextStyle.paragraph, max_length=1500, required=True)
    evidence_input = discord.ui.TextInput(label="Evidence or message link (optional)", max_length=500, required=False)
    async def on_submit(self, interaction: discord.Interaction):
        cfg = get_server_config(interaction.guild.id)
        channel = interaction.guild.get_channel(int(cfg.get("report_channel") or 0)) if cfg.get("report_channel") else None
        if not isinstance(channel, discord.TextChannel):
            return await interaction.response.send_message("User reports are not configured yet. Ask an administrator to set **User report channel** in `/config`.", ephemeral=True)
        embed = discord.Embed(title="New User Report", color=discord.Color.orange(), timestamp=datetime.now(timezone.utc))
        embed.add_field(name="Reporter", value=f"{interaction.user.mention} (`{interaction.user.id}`)", inline=False)
        embed.add_field(name="Reported user", value=self.reported_input.value[:100], inline=False)
        embed.add_field(name="Details", value=self.reason_input.value[:1500], inline=False)
        if self.evidence_input.value.strip(): embed.add_field(name="Evidence", value=self.evidence_input.value[:500], inline=False)
        await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
        await interaction.response.send_message("Your report has been sent to the server's report team.", ephemeral=True)


@bot.tree.command(name="report", description="Privately submit a report about a server member")
@app_commands.guild_only()
async def report_command(interaction: discord.Interaction):
    await interaction.response.send_modal(UserReportModal())


@bot.tree.command(name="poll", description="Create a poll with up to four choices")
@app_commands.guild_only()
@app_commands.checks.has_permissions(manage_messages=True)
@app_commands.describe(question="Poll question", option1="First option", option2="Second option", option3="Optional third option", option4="Optional fourth option")
async def poll_command(interaction: discord.Interaction, question: app_commands.Range[str, 1, 200], option1: app_commands.Range[str, 1, 80], option2: app_commands.Range[str, 1, 80], option3: app_commands.Range[str, 1, 80] = None, option4: app_commands.Range[str, 1, 80] = None):
    options = [x for x in [option1, option2, option3, option4] if x]
    emojis = ["1️⃣", "2️⃣", "3️⃣", "4️⃣"]
    embed = discord.Embed(title="📊 " + question, description="\n".join(f"{emojis[i]} {value}" for i, value in enumerate(options)), color=discord.Color.blurple(), timestamp=datetime.now(timezone.utc))
    embed.set_footer(text=f"Poll created by {interaction.user}")
    await interaction.response.send_message("Poll created.", ephemeral=True)
    message = await interaction.channel.send(embed=embed)
    for emoji in emojis[:len(options)]:
        try: await message.add_reaction(emoji)
        except discord.HTTPException: break


# Ticket and security automation values are edited through the single `/config` dashboard button.




# Legacy config subcommands intentionally not registered; /config opens the dashboard.
# ==================================================
# APPEAL SYSTEM
# ==================================================

class AppealModal(discord.ui.Modal, title="Submit an Appeal"):
    case_id = discord.ui.TextInput(
        label="Case ID",
        placeholder="Enter the case ID",
        max_length=30
    )

    explanation = discord.ui.TextInput(
        label="Why should this case be reviewed?",
        style=discord.TextStyle.paragraph,
        placeholder="Explain why you are appealing this case...",
        max_length=1500
    )

    async def on_submit(self, interaction: discord.Interaction):
        cases = load_cases()

        case = next(
            (
                item for item in cases
                if str(item.get("case_id")) == str(self.case_id.value)
                and str(item.get("guild_id")) == str(interaction.guild.id)
                and str(item.get("member_id")) == str(interaction.user.id)
            ),
            None
        )

        if case is None:
            return await respond_error(
                interaction,
                "I couldn't find a case belonging to you with that ID."
            )

        if case.get("voided"):
            return await respond_error(
                interaction,
                "That case has already been voided."
            )

        appeal_id = f"A{int(datetime.now(timezone.utc).timestamp())}"

        case["appeal"] = {
            "appeal_id": appeal_id,
            "explanation": self.explanation.value,
            "submitted_by": interaction.user.id,
            "submitted_at": datetime.now(timezone.utc).isoformat(),
            "status": "Pending"
        }

        save_cases(cases)

        review_channel = get_configured_channel(
            interaction.guild,
            "appeal_approval_channel"
        )

        if review_channel is None:
            return await respond_error(
                interaction,
                "The appeal review channel has not been configured."
            )

        embed = make_embed(
            "New Case Appeal",
            (
                f"**Appeal ID:** `{appeal_id}`\n"
                f"**Case ID:** `{self.case_id.value}`\n"
                f"**Member:** {interaction.user.mention}\n"
                f"**Original reason:** {case.get('reason', 'None')}\n\n"
                f"**Appeal explanation:**\n{self.explanation.value}"
            ),
            discord.Color.orange()
        )

        try:
            await review_channel.send(
                embed=embed,
                view=AppealReviewView()
            )
        except discord.HTTPException:
            return await respond_error(
                interaction,
                "I couldn't send the appeal to the review channel."
            )

        await interaction.response.send_message(
            f"Your appeal `{appeal_id}` has been submitted for review.",
            ephemeral=True
        )


class AppealReviewView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Accept Appeal",
        style=discord.ButtonStyle.success,
        custom_id="miami_systems_appeal_accept"
    )
    async def accept_appeal(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        if not can_review_appeals(interaction.user, interaction.guild):
            return await respond_error(
                interaction,
                "You do not have permission to review appeals."
            )

        message = interaction.message

        if not message.embeds:
            return await respond_error(
                interaction,
                "Appeal information could not be read."
            )

        description = message.embeds[0].description or ""
        appeal_id = None
        case_id = None

        for line in description.splitlines():
            if line.startswith("**Appeal ID:**"):
                appeal_id = line.split("`")[1]
            elif line.startswith("**Case ID:**"):
                case_id = line.split("`")[1]

        if not case_id:
            return await respond_error(
                interaction,
                "The case ID could not be found."
            )

        cases = load_cases()

        case = next(
            (
                item for item in cases
                if str(item.get("case_id")) == str(case_id)
                and str(item.get("guild_id")) == str(interaction.guild.id)
            ),
            None
        )

        if case is None:
            return await respond_error(
                interaction,
                "That case could not be found."
            )

        appeal = case.get("appeal", {})

        if appeal.get("status") != "Pending":
            return await respond_error(
                interaction,
                "This appeal has already been reviewed."
            )

        appeal["status"] = "Accepted"
        appeal["reviewed_by"] = interaction.user.id
        appeal["reviewed_at"] = datetime.now(timezone.utc).isoformat()

        case["voided"] = True
        case["voided_at"] = datetime.now(timezone.utc).isoformat()
        case["voided_by"] = interaction.user.id
        case["void_reason"] = "Appeal accepted"

        save_cases(cases)

        member = interaction.guild.get_member(
            int(case.get("member_id", 0))
        )

        # Restore saved roles for a suspension appeal.
        if member and case.get("roles_to_restore"):
            suspension_role_id = get_configured_punishment_role(
                interaction.guild,
                "Suspension"
            )

            if suspension_role_id:
                suspension_role = suspension_role_id

                if suspension_role and suspension_role in member.roles:
                    try:
                        await member.remove_roles(
                            suspension_role,
                            reason="Georgia Systems appeal accepted"
                        )
                    except discord.HTTPException:
                        pass

            restore_roles = []

            for role_id in case.get("roles_to_restore", []):
                role = interaction.guild.get_role(int(role_id))

                if role and bot_can_manage_role(interaction.guild, role):
                    restore_roles.append(role)

            await safe_add_roles(
                member,
                restore_roles,
                reason="Georgia Systems appeal accepted"
            )

        for child in self.children:
            child.disabled = True

        updated_embed = discord.Embed(
            title="Appeal Accepted",
            description=(
                f"Appeal `{appeal_id or 'Unknown'}` for case `{case_id}` "
                f"was accepted by {interaction.user.mention}."
            ),
            color=discord.Color.green(),
            timestamp=datetime.now(timezone.utc)
        )

        await interaction.response.edit_message(
            embed=updated_embed,
            view=self
        )

    @discord.ui.button(
        label="Deny Appeal",
        style=discord.ButtonStyle.danger,
        custom_id="miami_systems_appeal_deny"
    )
    async def deny_appeal(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        if not can_review_appeals(interaction.user, interaction.guild):
            return await respond_error(
                interaction,
                "You do not have permission to review appeals."
            )

        if not interaction.message.embeds:
            return await respond_error(
                interaction,
                "Appeal information could not be read."
            )

        description = interaction.message.embeds[0].description or ""
        case_id = None

        for line in description.splitlines():
            if line.startswith("**Case ID:**"):
                case_id = line.split("`")[1]

        if not case_id:
            return await respond_error(
                interaction,
                "The case ID could not be found."
            )

        cases = load_cases()

        case = next(
            (
                item for item in cases
                if str(item.get("case_id")) == str(case_id)
                and str(item.get("guild_id")) == str(interaction.guild.id)
            ),
            None
        )

        if case is None:
            return await respond_error(
                interaction,
                "That case could not be found."
            )

        appeal = case.get("appeal", {})

        if appeal.get("status") != "Pending":
            return await respond_error(
                interaction,
                "This appeal has already been reviewed."
            )

        appeal["status"] = "Denied"
        appeal["reviewed_by"] = interaction.user.id
        appeal["reviewed_at"] = datetime.now(timezone.utc).isoformat()

        save_cases(cases)

        for child in self.children:
            child.disabled = True

        updated_embed = make_embed(
            "Appeal Denied",
            f"Appeal for case `{case_id}` was denied by {interaction.user.mention}.",
            discord.Color.red()
        )

        await interaction.response.edit_message(
            embed=updated_embed,
            view=self
        )


@bot.tree.command(
    name="appeal",
    description="Submit an appeal for one of your cases"
)
async def appeal_command(interaction: discord.Interaction):
    await interaction.response.send_modal(AppealModal())
# ==================================================
# PARTNERSHIP APPLICATION SYSTEM
# ==================================================

class PartnershipModal(discord.ui.Modal, title="Partnership Application"):
    server_name = discord.ui.TextInput(
        label="Server Name",
        placeholder="Enter your server name",
        max_length=100
    )

    invite_link = discord.ui.TextInput(
        label="Server Invite Link",
        placeholder="https://discord.gg/example",
        max_length=200
    )

    member_count = discord.ui.TextInput(
        label="Member Count",
        placeholder="How many members does your server have?",
        max_length=20
    )

    description = discord.ui.TextInput(
        label="Server Description",
        style=discord.TextStyle.paragraph,
        placeholder="Describe your server...",
        max_length=1000
    )

    async def on_submit(self, interaction: discord.Interaction):
        review_channel = get_configured_channel(
            interaction.guild,
            "partnership_review_channel"
        )

        if review_channel is None:
            return await respond_error(
                interaction,
                "The partnership review channel has not been configured."
            )

        if not self.invite_link.value.startswith(
            ("https://discord.gg/", "https://discord.com/invite/")
        ):
            return await respond_error(
                interaction,
                "Please enter a valid Discord invite link."
            )

        embed = make_embed(
            "New Partnership Request",
            (
                f"**Applicant:** {interaction.user.mention}\n"
                f"**Server:** {self.server_name.value}\n"
                f"**Invite:** {self.invite_link.value}\n"
                f"**Member Count:** {self.member_count.value}\n\n"
                f"**Description:**\n{self.description.value}"
            ),
            discord.Color.blurple()
        )

        try:
            await review_channel.send(
                embed=embed,
                view=PartnershipReviewView()
            )
        except discord.HTTPException:
            return await respond_error(
                interaction,
                "I couldn't submit the partnership request."
            )

        await interaction.response.send_message(
            "Your partnership request has been submitted.",
            ephemeral=True
        )


class PartnershipReviewView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Approve",
        style=discord.ButtonStyle.success,
        custom_id="miami_systems_partnership_approve"
    )
    async def approve(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        if not can_approve_partnerships(
            interaction.user,
            interaction.guild
        ):
            return await respond_error(
                interaction,
                "You do not have permission to approve partnerships."
            )

        if not interaction.message.embeds:
            return await respond_error(
                interaction,
                "Partnership information could not be read."
            )

        original = interaction.message.embeds[0]
        description = original.description or ""

        if description.startswith("**Status:**"):
            return await respond_error(
                interaction,
                "This request has already been reviewed."
            )

        announcement_channel = get_configured_channel(
            interaction.guild,
            "partnership_announcement_channel"
        )

        if announcement_channel is None:
            return await respond_error(
                interaction,
                "The partnership announcement channel is not configured."
            )

        announcement = make_embed(
            "New Server Partnership",
            description,
            discord.Color.green()
        )

        try:
            await announcement_channel.send(embed=announcement)
        except discord.HTTPException:
            return await respond_error(
                interaction,
                "I couldn't post the partnership announcement."
            )

        approved_embed = make_embed(
            "Partnership Approved",
            f"{description}\n\n**Status:** Approved by {interaction.user.mention}",
            discord.Color.green()
        )

        for child in self.children:
            child.disabled = True

        await interaction.response.edit_message(
            embed=approved_embed,
            view=self
        )

    @discord.ui.button(
        label="Deny",
        style=discord.ButtonStyle.danger,
        custom_id="miami_systems_partnership_deny"
    )
    async def deny(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):
        if not can_approve_partnerships(
            interaction.user,
            interaction.guild
        ):
            return await respond_error(
                interaction,
                "You do not have permission to deny partnerships."
            )

        if not interaction.message.embeds:
            return await respond_error(
                interaction,
                "Partnership information could not be read."
            )

        original = interaction.message.embeds[0]
        description = original.description or ""

        if "**Status:**" in description:
            return await respond_error(
                interaction,
                "This request has already been reviewed."
            )

        denied_embed = make_embed(
            "Partnership Denied",
            f"{description}\n\n**Status:** Denied by {interaction.user.mention}",
            discord.Color.red()
        )

        for child in self.children:
            child.disabled = True

        await interaction.response.edit_message(
            embed=denied_embed,
            view=self
        )


@bot.tree.command(
    name="partnership",
    description="Submit a partnership application"
)
async def partnership_command(interaction: discord.Interaction):
    await interaction.response.send_modal(PartnershipModal())
# ==================================================
# DISCORD SECURITY COMMANDS
# ==================================================

discord_group = app_commands.Group(
    name="discord",
    description="Discord server security management"
)


async def apply_security_suspension(
    member,
    actor,
    reason
):
    guild = member.guild

    config = get_config(guild.id)
    suspended_role_id = config.get("discord_suspended_role")

    if not suspended_role_id:
        return False, "The Discord Suspended role has not been configured."

    suspended_role = guild.get_role(int(suspended_role_id))

    if suspended_role is None:
        return False, "The configured Discord Suspended role no longer exists."

    if not bot_can_manage_role(guild, suspended_role):
        return False, "I cannot manage the Discord Suspended role."

    original_roles = [
        role.id for role in member.roles
        if not role.is_default()
        and role.id != suspended_role.id
    ]

    # Save the roles before changing them, so they can be restored later.
    save_security_suspension(
        guild.id,
        member.id,
        original_roles,
        reason,
        actor.id
    )

    removable_roles = [
        role for role in member.roles
        if not role.is_default()
        and role != suspended_role
        and bot_can_manage_role(guild, role)
    ]

    try:
        if removable_roles:
            await member.remove_roles(
                *removable_roles,
                reason=f"Georgia Systems security suspension: {reason}"
            )

        if suspended_role not in member.roles:
            await member.add_roles(
                suspended_role,
                reason=f"Georgia Systems security suspension: {reason}"
            )

    except discord.HTTPException:
        return False, "Discord rejected the role update. Check the bot's role hierarchy."

    return True, "Member suspended successfully."


async def restore_security_suspension(member, actor):
    guild = member.guild
    suspensions = load_security_suspensions()

    guild_data = suspensions.get(str(guild.id), {})
    record = guild_data.get(str(member.id))

    if not record:
        return False, "No saved suspension record was found."

    config = get_config(guild.id)
    suspended_role_id = config.get("discord_suspended_role")

    if suspended_role_id:
        suspended_role = guild.get_role(int(suspended_role_id))

        if suspended_role and suspended_role in member.roles:
            try:
                await member.remove_roles(
                    suspended_role,
                    reason=f"Georgia Systems unsuspension by {actor}"
                )
            except discord.HTTPException:
                return False, "I couldn't remove the Discord Suspended role."

    restored = []
    skipped = []

    for role_id in record.get("roles", []):
        role = guild.get_role(int(role_id))

        if role is None:
            skipped.append(f"Role `{role_id}` no longer exists.")
            continue

        if role in member.roles:
            continue

        if not bot_can_manage_role(guild, role):
            skipped.append(f"Cannot manage {role.name}.")
            continue

        try:
            await member.add_roles(
                role,
                reason=f"Georgia Systems unsuspension by {actor}"
            )
            restored.append(role)
        except discord.HTTPException:
            skipped.append(f"Could not restore {role.name}.")

    # Keep the record if any roles still need restoration.
    if skipped:
        record["pending_roles"] = [
            role_id for role_id in record.get("roles", [])
            if (
                guild.get_role(int(role_id)) is None
                or guild.get_role(int(role_id)) not in member.roles
            )
        ]
        record["last_restore_attempt"] = datetime.now(
            timezone.utc
        ).isoformat()
        save_security_suspensions(suspensions)

        return True, (
            f"Restored {len(restored)} role(s). "
            f"Some roles still need attention: {' '.join(skipped)}"
        )

    guild_data.pop(str(member.id), None)

    if not guild_data:
        suspensions.pop(str(guild.id), None)
    else:
        suspensions[str(guild.id)] = guild_data

    save_security_suspensions(suspensions)

    return True, f"Successfully restored {len(restored)} role(s)."


@discord_group.command(
    name="suspend",
    description="Apply the Discord Suspended role to a member"
)
@app_commands.describe(
    member="Member to suspend",
    reason="Reason for the suspension"
)
async def discord_suspend(
    interaction: discord.Interaction,
    member: discord.Member,
    reason: str
):
    if not can_manage_discord_security(
        interaction.user,
        interaction.guild
    ):
        return await respond_error(
            interaction,
            "You do not have permission to use Discord security commands."
        )

    if member.id == interaction.user.id:
        return await respond_error(
            interaction,
            "You cannot suspend yourself."
        )

    await interaction.response.defer(ephemeral=True)

    success, message = await apply_security_suspension(
        member,
        interaction.user,
        reason
    )

    if not success:
        return await interaction.followup.send(
            message,
            ephemeral=True
        )

    embed = make_embed(
        "Discord Security Suspension",
        (
            f"**Member:** {member.mention}\n"
            f"**Issued by:** {interaction.user.mention}\n"
            f"**Reason:** {reason}"
        ),
        discord.Color.red()
    )

    await send_log(
        interaction.guild,
        "security_log_channel",
        embed
    )

    await interaction.followup.send(
        message,
        ephemeral=True
    )


@discord_group.command(
    name="unsuspend",
    description="Restore a member's saved roles"
)
@app_commands.describe(
    member="Member to unsuspend"
)
async def discord_unsuspend(
    interaction: discord.Interaction,
    member: discord.Member
):
    if not can_manage_discord_security(
        interaction.user,
        interaction.guild
    ):
        return await respond_error(
            interaction,
            "You do not have permission to use Discord security commands."
        )

    await interaction.response.defer(ephemeral=True)

    success, message = await restore_security_suspension(
        member,
        interaction.user
    )

    if not success:
        return await interaction.followup.send(
            message,
            ephemeral=True
        )

    embed = make_embed(
        "Discord Security Unsuspension",
        (
            f"**Member:** {member.mention}\n"
            f"**Restored by:** {interaction.user.mention}\n"
            f"**Result:** {message}"
        ),
        discord.Color.green()
    )

    await send_log(
        interaction.guild,
        "security_log_channel",
        embed
    )

    await interaction.followup.send(
        message,
        ephemeral=True
    )


bot.tree.add_command(discord_group)


# ==================================================
# SECURITY LOG HELPER
# ==================================================

async def security_log(guild, title, description, color=None):
    embed = make_embed(
        title,
        description,
        color or discord.Color.orange()
    )

    await send_log(
        guild,
        "security_log_channel",
        embed
    )


# ==================================================
# BOT ADD SECURITY MONITOR
# ==================================================

@bot.event
async def on_member_join(member):
    if not member.bot:
        cfg = get_server_config(member.guild.id)
        if cfg.get("suspicious_account_alerts", True):
            threshold = max(0, int(cfg.get("suspicious_account_age_days", 7) or 0))
            account_age_days = (datetime.now(timezone.utc) - member.created_at).total_seconds() / 86400
            if threshold and account_age_days < threshold:
                await security_log(
                    member.guild,
                    "Suspicious New Account",
                    (f"**Member:** {member.mention} (`{member.id}`)\n"
                     f"**Account age:** {account_age_days:.1f} days\n"
                     f"**Alert threshold:** {threshold} days\n"
                     "Georgia Systems flagged this account for staff review. No automatic punishment was applied."),
                    discord.Color.orange()
                )
        return

    await asyncio.sleep(2)

    try:
        async for entry in member.guild.audit_logs(
            limit=5,
            action=discord.AuditLogAction.bot_add
        ):
            if entry.target and entry.target.id == member.id:
                actor = entry.user

                if actor is None:
                    break

                await security_log(
                    member.guild,
                    "Bot Added",
                    (
                        f"**Bot:** {member.mention}\n"
                        f"**Added by:** {actor.mention}\n"
                        f"**Bot ID:** `{member.id}`"
                    )
                )

                if not can_add_bots(actor, member.guild):
                    success, result = await apply_security_suspension(
                        actor,
                        bot.user,
                        "Unauthorized bot addition"
                    )

                    await security_log(
                        member.guild,
                        "Unauthorized Bot Addition",
                        (
                            f"**Actor:** {actor.mention}\n"
                            f"**Added bot:** {member.mention}\n"
                            f"**Security action:** {result}"
                        ),
                        discord.Color.red()
                    )

                return

    except discord.Forbidden:
        await security_log(
            member.guild,
            "Security Audit Unavailable",
            "I do not have permission to view the server audit log."
        )


# ==================================================
# MEMBER ROLE CHANGE SECURITY MONITOR
# ==================================================

@bot.event
async def on_member_update(before, after):
    before_roles = {
        role.id for role in before.roles
        if not role.is_default()
    }
    after_roles = {
        role.id for role in after.roles
        if not role.is_default()
    }

    added_ids = after_roles - before_roles
    removed_ids = before_roles - after_roles

    if not added_ids and not removed_ids:
        return

    # Give Discord a moment to publish the corresponding audit-log entry.
    await asyncio.sleep(1)

    actor = None
    try:
        async for entry in after.guild.audit_logs(
            limit=10,
            action=discord.AuditLogAction.member_role_update
        ):
            age = (datetime.now(timezone.utc) - entry.created_at).total_seconds()
            if (
                entry.target
                and entry.target.id == after.id
                and 0 <= age < 20
            ):
                actor = entry.user
                break
    except discord.Forbidden:
        await security_log(
            after.guild,
            "Security Audit Unavailable",
            "I cannot verify who changed the member's roles because I need the **View Audit Log** permission."
        )

    added_roles = [after.guild.get_role(role_id) for role_id in added_ids]
    removed_roles = [after.guild.get_role(role_id) for role_id in removed_ids]
    added_text = ", ".join(role.mention for role in added_roles if role) or "None"
    removed_text = ", ".join(role.mention for role in removed_roles if role) or "None"

    await security_log(
        after.guild,
        "Member Roles Updated",
        (
            f"**Member:** {after.mention}\n"
            f"**Changed by:** {actor.mention if actor else 'Unknown'}\n"
            f"**Added:** {added_text}\n"
            f"**Removed:** {removed_text}"
        )
    )

    # Only additions are restricted by this protection. Unknown actors are
    # logged but never punished because the responsible account is uncertain.
    if not added_ids or actor is None:
        return

    # Ignore role changes made by Georgia Systems itself, including the suspension
    # role it adds while enforcing this security rule.
    if bot.user and actor.id == bot.user.id:
        return

    config = get_config(after.guild.id)
    if actor.bot:
        bypass_ids = {
            int(role_id)
            for role_id in config.get("bot_bypass_roles", [])
            if str(role_id).isdigit()
        }
        bypass_label = "bot bypass role"
    else:
        bypass_ids = {
            int(role_id)
            for role_id in config.get("role_bypass_roles", [])
            if str(role_id).isdigit()
        }
        bypass_label = "security bypass role"

    actor_member = after.guild.get_member(actor.id)
    if actor_member is None:
        try:
            actor_member = await after.guild.fetch_member(actor.id)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            actor_member = None

    if actor_member is None:
        await security_log(
            after.guild,
            "Role Change Could Not Be Enforced",
            (
                f"**Target:** {after.mention}\n"
                f"**Actor:** {actor.mention}\n"
                f"**Added roles:** {added_text}\n"
                "I could not retrieve the actor as a server member, so no suspension was applied."
            ),
            discord.Color.red()
        )
        return

    if any(role.id in bypass_ids for role in actor_member.roles):
        return

    success, result = await apply_security_suspension(
        actor_member,
        bot.user,
        f"Unauthorized role assignment to {after}"
    )

    await security_log(
        after.guild,
        "Unauthorized Role Assignment",
        (
            f"**Target member:** {after.mention}\n"
            f"**Actor suspended:** {actor_member.mention}\n"
            f"**Actor type:** {'Bot' if actor.bot else 'Member'}\n"
            f"**Added roles:** {added_text}\n"
            f"**Required exemption:** {bypass_label}\n"
            f"**Security action:** {result}"
        ),
        discord.Color.red()
    )


# ==================================================
# MEMBER LEAVE SECURITY LOG
# ==================================================

@bot.event
async def on_member_remove(member):
    await asyncio.sleep(1)

    action = "Member Left"
    actor_text = "Unknown"

    try:
        async for entry in member.guild.audit_logs(
            limit=5,
            action=discord.AuditLogAction.kick
        ):
            if (
                entry.target
                and entry.target.id == member.id
                and (datetime.now(timezone.utc) - entry.created_at).total_seconds() < 15
            ):
                action = "Member Kicked"
                actor_text = entry.user.mention if entry.user else "Unknown"
                break

    except discord.Forbidden:
        pass

    await security_log(
        member.guild,
        action,
        (
            f"**Member:** {member} (`{member.id}`)\n"
            f"**Actor:** {actor_text}"
        )
    )


# ==================================================
# MEMBER BAN SECURITY LOG
# ==================================================

@bot.event
async def on_member_ban(guild, user):
    await security_log(
        guild,
        "Member Banned",
        f"**Member:** {user} (`{user.id}`)",
        discord.Color.red()
    )
# ==================================================
# SECURITY SUSPENSION STORAGE
# ==================================================

def load_security_suspensions():
    return read_json(SECURITY_FILE, {})


def save_security_suspensions(data):
    write_json(SECURITY_FILE, data)


def save_security_suspension(
    guild_id,
    member_id,
    role_ids,
    reason,
    actor_id
):
    data = load_security_suspensions()

    guild_key = str(guild_id)
    member_key = str(member_id)

    if guild_key not in data:
        data[guild_key] = {}

    data[guild_key][member_key] = {
        "roles": [int(role_id) for role_id in role_ids],
        "reason": reason,
        "actor_id": int(actor_id),
        "created_at": datetime.now(timezone.utc).isoformat()
    }

    save_security_suspensions(data)


# ==================================================
# INTERACTIVE EMBED EDITOR
# ==================================================

class EmbedEditorModal(discord.ui.Modal, title="Edit Embed Message"):
    title_input = discord.ui.TextInput(
        label="Title", max_length=256, required=False, placeholder="Embed title"
    )
    description_input = discord.ui.TextInput(
        label="Description", style=discord.TextStyle.paragraph,
        max_length=4000, required=False, placeholder="Embed description"
    )
    footer_input = discord.ui.TextInput(
        label="Footer", max_length=2048, required=False, placeholder="Embed footer"
    )
    color_input = discord.ui.TextInput(
        label="Color (hex)", max_length=7, required=False,
        default="#5865F2", placeholder="#FF0000"
    )

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.title_input.default = editor.embed.title or ""
        self.description_input.default = editor.embed.description or ""
        self.footer_input.default = editor.embed.footer.text or ""
        self.color_input.default = f"#{editor.embed.color.value:06X}" if editor.embed.color else "#5865F2"

    async def on_submit(self, interaction: discord.Interaction):
        try:
            raw_color = self.color_input.value.strip().lstrip("#") or "5865F2"
            if len(raw_color) != 6:
                raise ValueError
            color = discord.Color(int(raw_color, 16))
        except ValueError:
            return await interaction.response.send_message(
                "Enter a valid six-digit hex color, such as `#FF0000`.", ephemeral=True
            )

        self.editor.embed = discord.Embed(
            title=self.title_input.value.strip() or None,
            description=self.description_input.value.strip() or None,
            color=color
        )
        if self.footer_input.value.strip():
            self.editor.embed.set_footer(text=self.footer_input.value.strip())
        await interaction.response.edit_message(
            content="Embed updated. Use **Preview** to review it, **Send** to post it, or **Cancel** to close.",
            embed=self.editor.embed,
            view=self.editor
        )


class EmbedEditorView(discord.ui.View):
    def __init__(self, author_id: int, channel: discord.abc.Messageable):
        super().__init__(timeout=300)
        self.author_id = author_id
        self.channel = channel
        self.embed = discord.Embed(
            title="New Embed",
            description="Edit this message to get started.",
            color=discord.Color.blurple()
        )
        self.finished = False

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                "Only the person who opened this editor can use it.", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="Edit Message", style=discord.ButtonStyle.primary)
    async def edit_embed(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(EmbedEditorModal(self))

    @discord.ui.button(label="Preview", style=discord.ButtonStyle.secondary)
    async def preview_embed(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(
            content="**Live preview** — make changes with Edit Message, then Send when ready.",
            embed=self.embed,
            view=self
        )

    @discord.ui.button(label="Send", style=discord.ButtonStyle.success)
    async def send_embed(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            await self.channel.send(embed=self.embed)
        except discord.HTTPException:
            return await interaction.response.send_message(
                "I couldn't send the embed. Check my channel permissions and try again.", ephemeral=True
            )
        self.finished = True
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(
            content="Embed sent successfully.", embed=self.embed, view=self
        )
        self.stop()

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.danger)
    async def cancel_embed(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.finished = True
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(
            content="Embed editor cancelled. Nothing was sent.", embed=None, view=self
        )
        self.stop()


@bot.tree.command(name="embed", description="Create and send a custom embed")
@app_commands.checks.has_permissions(manage_messages=True)
async def embed_editor_command(interaction: discord.Interaction):
    view = EmbedEditorView(interaction.user.id, interaction.channel)
    await interaction.response.send_message(
        "Use **Edit Message** to set the title, description, footer, and color. Preview before sending.",
        embed=view.embed,
        view=view,
        ephemeral=True
    )


# ==================================================
# VERSION COMMAND
# ==================================================

# ==================================================
# ERLC SESSION ANNOUNCEMENTS
# ==================================================

session_group = app_commands.Group(
    name="session",
    description="Start or end an ERLC session"
)


async def get_session_destination(interaction: discord.Interaction):
    cfg = get_server_config(interaction.guild.id)
    channel_id = cfg.get("session_announcement_channel")
    channel = interaction.guild.get_channel(int(channel_id)) if channel_id else None
    if not isinstance(channel, (discord.TextChannel, discord.Thread)):
        await interaction.response.send_message(
            "Session announcements are not configured. Set the **Session announcement channel** in `/config`.",
            ephemeral=True
        )
        return None, cfg
    return channel, cfg


@session_group.command(name="start", description="Announce that an ERLC session has started")
@app_commands.guild_only()
@app_commands.checks.has_permissions(manage_guild=True)
async def session_start(interaction: discord.Interaction):
    channel, cfg = await get_session_destination(interaction)
    if channel is None:
        return

    role_id = cfg.get("session_ping_role")
    role = interaction.guild.get_role(int(role_id)) if role_id else None
    if role is None:
        return await interaction.response.send_message(
            "Set the **Session ping role** in `/config` before starting a session.",
            ephemeral=True
        )

    message_text = str(cfg.get("session_start_message") or "A session has started! Join us in-game.")[:4000]
    embed = discord.Embed(
        title="ERLC Session Started",
        description=message_text,
        color=discord.Color.green(),
        timestamp=datetime.now(timezone.utc)
    )
    banner = str(cfg.get("session_start_banner_url") or "").strip()
    if banner.startswith("https://"):
        embed.set_image(url=banner)
    embed.set_footer(text="Georgia Systems • ERLC Sessions")

    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        await channel.send(
            content=role.mention,
            embed=embed,
            allowed_mentions=discord.AllowedMentions(roles=True, users=False, everyone=False)
        )
    except discord.Forbidden:
        return await interaction.followup.send(
            "I can't post or mention that role in the configured channel. Check my channel permissions and role hierarchy.",
            ephemeral=True
        )
    except discord.HTTPException as error:
        print(f"[Georgia Systems] Session start announcement failed: {error}")
        return await interaction.followup.send(
            "Discord couldn't send the session announcement.", ephemeral=True
        )
    await interaction.followup.send(
        f"Session start announcement sent to {channel.mention}.", ephemeral=True
    )


@session_group.command(name="end", description="Announce that an ERLC session has ended")
@app_commands.guild_only()
@app_commands.checks.has_permissions(manage_guild=True)
async def session_end(interaction: discord.Interaction):
    channel, cfg = await get_session_destination(interaction)
    if channel is None:
        return

    message_text = str(cfg.get("session_end_message") or "The session has ended.")[:2000]
    embed = None
    banner = str(cfg.get("session_end_banner_url") or "").strip()
    if banner.startswith("https://"):
        embed = discord.Embed(color=discord.Color.dark_grey())
        embed.set_image(url=banner)
        embed.set_footer(text="Georgia Systems • ERLC Sessions")

    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        await channel.send(content=message_text, embed=embed)
    except discord.Forbidden:
        return await interaction.followup.send(
            "I can't post in the configured session channel. Check my channel permissions.",
            ephemeral=True
        )
    except discord.HTTPException as error:
        print(f"[Georgia Systems] Session end announcement failed: {error}")
        return await interaction.followup.send(
            "Discord couldn't send the session end announcement.", ephemeral=True
        )
    await interaction.followup.send(
        f"Session end announcement sent to {channel.mention}.", ephemeral=True
    )


bot.tree.add_command(session_group)


@bot.tree.command(
    name="version",
    description="View Georgia Systems's version information"
)
async def version_command(interaction: discord.Interaction):
    embed = make_embed(
        "Georgia Systems",
        (
            f"**Version:** `{VERSION}`\n"
            f"**Library:** `discord.py`\n"
            f"**Status:** Online\n"
            f"**Server:** {interaction.guild.name}"
        ),
        discord.Color.blurple()
    )

    await interaction.response.send_message(
        embed=embed,
        ephemeral=True
    )



# ==================================================
# GEORGIA SYSTEMS - ER:LC API INTEGRATION
# ==================================================

ERLC_API_BASE = "https://api.erlc.gg"

def _erlc_config(guild_id):
    cfg = get_server_config(guild_id)
    cfg.setdefault("erlc_logs", {"promotions": None, "demotions": None, "infractions": None, "bans": None})
    cfg.setdefault("erlc_permissions", {"promote": [], "massPromote": [], "demote": [], "infraction": [], "ban": []})
    cfg.setdefault("erlc_ranks", [])
    cfg.setdefault("erlc_links", {})
    cfg.setdefault("erlc_cases", [])
    cfg.setdefault("erlc_temp_bans", [])
    cfg.setdefault("erlc_next_case_id", 1)
    cfg.setdefault("erlc_tempban_hours", 24)
    return cfg

def _erlc_save(guild_id, key, value):
    set_server_config_value(guild_id, key, value)

def _erlc_master_key():
    raw = os.getenv("MASTER_KEY", "")
    try:
        key = base64.b64decode(raw, validate=True)
    except Exception:
        key = b""
    if len(key) != 32:
        raise RuntimeError("MASTER_KEY must be a base64-encoded 32-byte key. Generate one and add it to your environment variables.")
    return key

def _erlc_encrypt_api_key(value):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = os.urandom(12)
    encrypted = AESGCM(_erlc_master_key()).encrypt(nonce, value.encode("utf-8"), None)
    return base64.b64encode(nonce + encrypted).decode("ascii")

def _erlc_decrypt_api_key(value):
    if not value:
        return None
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    raw = base64.b64decode(value)
    return AESGCM(_erlc_master_key()).decrypt(raw[:12], raw[12:], None).decode("utf-8")

def _erlc_request_sync(path, key, method="GET", payload=None):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        ERLC_API_BASE + path,
        data=body,
        method=method,
        headers={"server-key": key, "content-type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            raw = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw)
        except Exception:
            detail = {}
        raise RuntimeError(detail.get("message") or detail.get("error") or f"ER:LC API returned HTTP {exc.code}")
    try:
        return json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return {"message": raw}

async def _erlc_request(path, key, method="GET", payload=None):
    return await asyncio.to_thread(_erlc_request_sync, path, key, method, payload)

def _erlc_api_key(guild_id):
    encrypted = _erlc_config(guild_id).get("erlc_encrypted_api_key")
    if not encrypted:
        raise RuntimeError("ER:LC is not configured. The server owner must use /configure api-key first.")
    return _erlc_decrypt_api_key(encrypted)

def _erlc_safe(value):
    return re.sub(r"[\r\n`]", "", str(value or "").strip())[:100]

def _erlc_has_permission(member, cfg, category):
    allowed = cfg.get("erlc_permissions", {}).get(category, [])
    return any(role.id in [int(x) for x in allowed if str(x).isdigit()] for role in getattr(member, "roles", []))

async def _erlc_log(guild, category, title, fields):
    cfg = _erlc_config(guild.id)
    channel_id = cfg.get("erlc_logs", {}).get(category)
    if not channel_id:
        return
    channel = guild.get_channel(int(channel_id))
    if not isinstance(channel, discord.TextChannel):
        try:
            channel = await guild.fetch_channel(int(channel_id))
        except Exception:
            return
    embed = discord.Embed(title=title, color=discord.Color.blue(), timestamp=datetime.now(timezone.utc))
    for name, value, inline in fields:
        embed.add_field(name=str(name)[:256], value=str(value)[:1024] or "—", inline=inline)
    await channel.send(embed=embed)

def _erlc_sorted_ranks(cfg):
    return sorted(cfg.get("erlc_ranks", []), key=lambda item: int(item.get("position", 0)))

async def _erlc_find_linked_member(guild, roblox_name, cfg):
    target = roblox_name.casefold()
    for user_id, name in cfg.get("erlc_links", {}).items():
        if str(name).casefold() == target:
            try:
                return await guild.fetch_member(int(user_id))
            except (discord.NotFound, discord.HTTPException, ValueError):
                return None
    return None

async def _erlc_set_rank(guild, member, rank_index, cfg):
    ranks = _erlc_sorted_ranks(cfg)
    if not ranks or rank_index < 0 or rank_index >= len(ranks):
        raise RuntimeError("No configured rank exists at that position.")
    role_ids = [int(r["roleId"]) for r in ranks]
    roles = [guild.get_role(x) for x in role_ids]
    target_role = guild.get_role(int(ranks[rank_index]["roleId"]))
    if not target_role or not bot_can_manage_role(guild, target_role):
        raise RuntimeError("I cannot manage that rank role. Check my role hierarchy and permissions.")
    await safe_remove_roles(member, [r for r in roles if r], reason="Georgia Systems ER:LC rank update")
    await member.add_roles(target_role, reason="Georgia Systems ER:LC rank update")
    return ranks[rank_index]

def _erlc_parse_infraction(text, default_hours):
    match = re.match(r"^(Warn|Warning|Strike|Kick|Ban|Temp\s+Ban)\s+(.+)$", text or "", re.I)
    if not match:
        return None
    kind = re.sub(r"\s+", " ", match.group(1).lower())
    tail = match.group(2).strip()
    duration_ms = None
    if kind == "temp ban":
        duration_match = re.match(r"^(\d+)(m|h|d)\s+(.+)$", tail, re.I)
        if duration_match:
            n, unit, tail = duration_match.groups()
            duration_ms = int(n) * {"m": 60000, "h": 3600000, "d": 86400000}[unit.lower()]
        else:
            duration_ms = int(default_hours) * 3600000
        if duration_ms <= 0 or duration_ms > 30 * 86400000:
            return None
    return kind, tail, duration_ms

async def _erlc_issue_infraction(message, roblox, rest, cfg):
    parsed = _erlc_parse_infraction(rest, cfg.get("erlc_tempban_hours", 24))
    if not parsed or not parsed[1]:
        await message.reply("Usage: `:infraction issue RobloxUsername Warn|Strike|Kick|Ban|Temp Ban [7d] Reason`")
        return
    kind, reason, duration_ms = parsed
    category = "ban" if kind in ("kick", "ban", "temp ban") else "infraction"
    if not _erlc_has_permission(message.author if isinstance(message.author, discord.Member) else message.guild.get_member(message.author.id), cfg, category):
        await message.reply("You do not have the Discord role required for this infraction type.")
        return
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    case_id = int(cfg.get("erlc_next_case_id", 1))
    expiry = now_ms + duration_ms if kind == "temp ban" else None
    case = {"id": case_id, "roblox": roblox, "type": kind, "reason": reason, "issuerId": str(message.author.id), "createdAt": now_ms, "expiresAt": expiry}
    cases = list(cfg.get("erlc_cases", [])) + [case]
    _erlc_save(message.guild.id, "erlc_cases", cases)
    _erlc_save(message.guild.id, "erlc_next_case_id", case_id + 1)
    if expiry:
        temp = list(cfg.get("erlc_temp_bans", [])) + [{"roblox": roblox, "expiresAt": expiry, "caseId": case_id}]
        _erlc_save(message.guild.id, "erlc_temp_bans", temp)
    api_result = "Not sent to ER:LC"
    try:
        if kind == "kick":
            await _erlc_request("/v2/server/command", _erlc_api_key(message.guild.id), "POST", {"command": f":kick {_erlc_safe(roblox)}"})
            api_result = "ER:LC kick command accepted"
        elif kind in ("ban", "temp ban"):
            await _erlc_request("/v2/server/command", _erlc_api_key(message.guild.id), "POST", {"command": f":ban {_erlc_safe(roblox)}"})
            api_result = "ER:LC ban command accepted"
    except Exception as exc:
        api_result = f"ER:LC action failed: {exc}"
    log_category = "bans" if kind in ("ban", "temp ban") else "infractions"
    await _erlc_log(message.guild, log_category, f"Infraction #{case_id}", [
        ("Roblox username", roblox, True), ("Type", kind, True), ("Reason", reason, False),
        ("Issued by", str(message.author), False), ("ER:LC API", api_result, False)
    ])
    await message.reply(f"Infraction **#{case_id}** recorded for **{roblox}**. {api_result}.")

async def handle_erlc_prefix(message):
    match = re.match(r"^:([a-z]+)\s+([\s\S]*)$", message.content.strip(), re.I)
    if not match:
        return False
    command, rest = match.group(1).lower(), match.group(2).strip()
    if command not in ("promote", "demote", "infraction"):
        return False
    cfg = _erlc_config(message.guild.id)
    try:
        if command == "infraction":
            issue = re.match(r"^issue\s+([\s\S]+)$", rest, re.I)
            if not issue:
                await message.reply("Usage: `:infraction issue RobloxUsername Type Reason`")
                return True
            parts = issue.group(1).strip().split(maxsplit=1)
            if len(parts) < 2:
                await message.reply("Please include an infraction type and reason.")
                return True
            await _erlc_issue_infraction(message, parts[0], parts[1], cfg)
            return True
        if command == "promote":
            args = rest.split()
            mass = bool(args and args[0].lower() == "all")
            permission = "massPromote" if mass else "promote"
            if not _erlc_has_permission(message.author, cfg, permission):
                await message.reply("You do not have the Discord role required for this promotion.")
                return True
            steps, reason = 1, ""
            targets = []
            ranks = _erlc_sorted_ranks(cfg)
            if mass:
                idx = 1
                multiplier = re.match(r"^(\d{1,2})x$", args[idx], re.I) if len(args) > idx else None
                if multiplier:
                    steps, idx = int(multiplier.group(1)), idx + 1
                reason = " ".join(args[idx:])
                if not reason or not 1 <= steps <= 20:
                    await message.reply("Usage: `:promote all [3x] Reason`")
                    return True
                for uid, roblox in cfg.get("erlc_links", {}).items():
                    try:
                        member = await message.guild.fetch_member(int(uid))
                    except Exception:
                        continue
                    rank_index = next((i for i, r in enumerate(ranks) if message.guild.get_role(int(r["roleId"])) in member.roles), -1)
                    if rank_index >= 0:
                        targets.append((member, roblox, rank_index))
            else:
                if len(args) < 2:
                    await message.reply("Usage: `:promote RobloxUsername Reason`")
                    return True
                roblox = args[0]
                reason = " ".join(args[1:])
                member = await _erlc_find_linked_member(message.guild, roblox, cfg)
                if not member:
                    await message.reply("That Roblox username is not linked. The member must run `/link` first.")
                    return True
                rank_index = next((i for i, r in enumerate(ranks) if message.guild.get_role(int(r["roleId"])) in member.roles), -1)
                if rank_index >= 0:
                    targets.append((member, roblox, rank_index))
            done = skipped = 0
            for member, roblox, rank_index in targets:
                try:
                    next_index = rank_index + steps
                    if next_index >= len(ranks):
                        skipped += 1
                        continue
                    new_rank = await _erlc_set_rank(message.guild, member, next_index, cfg)
                    old_rank = ranks[rank_index]["name"]
                    await _erlc_log(message.guild, "promotions", "Staff promotion", [
                        ("Roblox username", roblox, True), ("Discord member", member.mention, True),
                        ("Rank", f"{old_rank} → {new_rank['name']}", False), ("Reason", reason, False),
                        ("Issued by", str(message.author), False)
                    ])
                    done += 1
                except Exception:
                    skipped += 1
            await message.reply(f"Promotion complete: **{done}** updated, **{skipped}** skipped. Reason: {reason}")
            return True
        if command == "demote":
            args = rest.split()
            if not _erlc_has_permission(message.author, cfg, "demote"):
                await message.reply("You do not have the Discord role required to demote staff.")
                return True
            if len(args) < 2:
                await message.reply("Usage: `:demote RobloxUsername Reason`")
                return True
            roblox, reason = args[0], " ".join(args[1:])
            member = await _erlc_find_linked_member(message.guild, roblox, cfg)
            if not member:
                await message.reply("That Roblox username is not linked. The member must run `/link` first.")
                return True
            ranks = _erlc_sorted_ranks(cfg)
            rank_index = next((i for i, r in enumerate(ranks) if message.guild.get_role(int(r["roleId"])) in member.roles), -1)
            if rank_index <= 0:
                await message.reply("That member has no configured rank to demote.")
                return True
            old_rank = ranks[rank_index]["name"]
            new_rank = await _erlc_set_rank(message.guild, member, rank_index - 1, cfg)
            await _erlc_log(message.guild, "demotions", "Staff demotion", [
                ("Roblox username", roblox, True), ("Discord member", member.mention, True),
                ("Rank", f"{old_rank} → {new_rank['name']}", False), ("Reason", reason, False),
                ("Issued by", str(message.author), False)
            ])
            await message.reply(f"{roblox} was demoted to **{new_rank['name']}**. Reason: {reason}")
            return True
    except Exception as exc:
        await message.reply(f"Command failed: {str(exc)[:1500]}")
    return True

async def _erlc_expiry_worker():
    await bot.wait_until_ready()
    while not bot.is_closed():
        all_configs = load_server_configs()
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        for guild_id, cfg in all_configs.items():
            if not isinstance(cfg, dict):
                continue
            due = [item for item in cfg.get("erlc_temp_bans", []) if int(item.get("expiresAt", 0)) <= now_ms]
            for item in due:
                try:
                    key = _erlc_decrypt_api_key(cfg.get("erlc_encrypted_api_key"))
                    await _erlc_request("/v2/server/command", key, "POST", {"command": f":unban {_erlc_safe(item.get('roblox'))}"})
                    remaining = [x for x in cfg.get("erlc_temp_bans", []) if x.get("caseId") != item.get("caseId")]
                    _erlc_save(guild_id, "erlc_temp_bans", remaining)
                except Exception as exc:
                    print(f"[Georgia Systems] Temporary ER:LC unban failed for guild {guild_id}: {exc}")
        await asyncio.sleep(60)

# Owner-only ER:LC configuration command group
erlc_config_group = app_commands.Group(name="configure", description="Configure Georgia Systems ER:LC integration")

@erlc_config_group.command(name="api-key", description="Connect this Discord server to an ER:LC private server")
@app_commands.describe(key="ER:LC private server API key")
async def erlc_config_api_key(interaction: discord.Interaction, key: str):
    if interaction.guild is None or interaction.guild.owner_id != interaction.user.id:
        return await respond_error(interaction, "Only this Discord server's owner can configure the ER:LC API.")
    if len(key.strip()) < 8 or len(key.strip()) > 500:
        return await respond_error(interaction, "That API key does not look valid.")
    await interaction.response.defer(ephemeral=True)
    try:
        result = await _erlc_request("/v2/server", key.strip())
        _erlc_save(interaction.guild.id, "erlc_encrypted_api_key", _erlc_encrypt_api_key(key.strip()))
        await interaction.followup.send(f"ER:LC connected to **{result.get('Name', 'your private server')}**. The API key is encrypted in local storage.", ephemeral=True)
    except Exception as exc:
        await interaction.followup.send(f"Could not connect ER:LC: {str(exc)[:1200]}", ephemeral=True)

@erlc_config_group.command(name="logs", description="Set an ER:LC management log channel")
@app_commands.describe(category="Which log category", channel="Text channel for logs")
@app_commands.choices(category=[
    app_commands.Choice(name="Promotions", value="promotions"),
    app_commands.Choice(name="Demotions", value="demotions"),
    app_commands.Choice(name="Infractions", value="infractions"),
    app_commands.Choice(name="Bans", value="bans")
])
async def erlc_config_logs(interaction: discord.Interaction, category: app_commands.Choice[str], channel: discord.TextChannel):
    if interaction.guild is None or interaction.guild.owner_id != interaction.user.id:
        return await respond_error(interaction, "Only this Discord server's owner can configure ER:LC settings.")
    cfg = _erlc_config(interaction.guild.id)
    logs = dict(cfg.get("erlc_logs", {}))
    logs[category.value] = channel.id
    _erlc_save(interaction.guild.id, "erlc_logs", logs)
    await respond_success(interaction, f"ER:LC **{category.name}** logs will be sent to {channel.mention}.")

@erlc_config_group.command(name="permissions", description="Allow a Discord role to use an ER:LC management command")
@app_commands.describe(category="Command permission category", role="Role to allow")
@app_commands.choices(category=[
    app_commands.Choice(name="Individual promotion", value="promote"),
    app_commands.Choice(name="Mass promotion", value="massPromote"),
    app_commands.Choice(name="Demotion", value="demote"),
    app_commands.Choice(name="Warnings and strikes", value="infraction"),
    app_commands.Choice(name="Kick, ban and temporary ban", value="ban")
])
async def erlc_config_permissions(interaction: discord.Interaction, category: app_commands.Choice[str], role: discord.Role):
    if interaction.guild is None or interaction.guild.owner_id != interaction.user.id:
        return await respond_error(interaction, "Only this Discord server's owner can configure ER:LC settings.")
    cfg = _erlc_config(interaction.guild.id)
    perms = dict(cfg.get("erlc_permissions", {}))
    perms[category.value] = list(set(perms.get(category.value, []) + [role.id]))
    _erlc_save(interaction.guild.id, "erlc_permissions", perms)
    await respond_success(interaction, f"Added {role.mention} to the **{category.name}** permission list.")

@erlc_config_group.command(name="rank-add", description="Map a staff rank to a Discord role")
@app_commands.describe(name="Rank name", role="Discord role for this rank", position="Order; 1 is the lowest rank")
async def erlc_config_rank_add(interaction: discord.Interaction, name: str, role: discord.Role, position: app_commands.Range[int, 1, 100]):
    if interaction.guild is None or interaction.guild.owner_id != interaction.user.id:
        return await respond_error(interaction, "Only this Discord server's owner can configure ER:LC settings.")
    cfg = _erlc_config(interaction.guild.id)
    ranks = [r for r in cfg.get("erlc_ranks", []) if r.get("name", "").casefold() != name.casefold() and int(r.get("roleId", 0)) != role.id]
    ranks.append({"name": name[:50], "roleId": role.id, "position": position})
    _erlc_save(interaction.guild.id, "erlc_ranks", ranks)
    await respond_success(interaction, f"Mapped **{name[:50]}** to {role.mention} at position {position}.")

@erlc_config_group.command(name="rank-remove", description="Remove a mapped staff rank")
@app_commands.describe(name="Rank name to remove")
async def erlc_config_rank_remove(interaction: discord.Interaction, name: str):
    if interaction.guild is None or interaction.guild.owner_id != interaction.user.id:
        return await respond_error(interaction, "Only this Discord server's owner can configure ER:LC settings.")
    cfg = _erlc_config(interaction.guild.id)
    _erlc_save(interaction.guild.id, "erlc_ranks", [r for r in cfg.get("erlc_ranks", []) if r.get("name", "").casefold() != name.casefold()])
    await respond_success(interaction, f"Removed rank mapping **{name[:50]}**.")

@erlc_config_group.command(name="tempban-hours", description="Set the default temporary ban duration")
@app_commands.describe(hours="Default duration in hours (1-720)")
async def erlc_config_tempban_hours(interaction: discord.Interaction, hours: app_commands.Range[int, 1, 720]):
    if interaction.guild is None or interaction.guild.owner_id != interaction.user.id:
        return await respond_error(interaction, "Only this Discord server's owner can configure ER:LC settings.")
    _erlc_save(interaction.guild.id, "erlc_tempban_hours", hours)
    await respond_success(interaction, f"Default temporary ban duration set to **{hours} hours**.")

bot.tree.add_command(erlc_config_group)

@bot.tree.command(name="link", description="Link your Discord account to your Roblox username")
@app_commands.describe(roblox_username="Your exact Roblox username")
async def erlc_link_command(interaction: discord.Interaction, roblox_username: str):
    username = roblox_username.strip()
    if not re.fullmatch(r"[A-Za-z0-9_]{3,20}", username):
        return await respond_error(interaction, "Enter a valid Roblox username (3–20 letters, numbers or underscores).")
    cfg = _erlc_config(interaction.guild.id)
    links = dict(cfg.get("erlc_links", {}))
    for uid, existing in list(links.items()):
        if str(existing).casefold() == username.casefold():
            del links[uid]
    links[str(interaction.user.id)] = username
    _erlc_save(interaction.guild.id, "erlc_links", links)
    await respond_success(interaction, f"Linked your Discord account to Roblox username **{username}**.")

@bot.tree.command(name="unlink", description="Remove your Roblox account link")
async def erlc_unlink_command(interaction: discord.Interaction):
    cfg = _erlc_config(interaction.guild.id)
    links = dict(cfg.get("erlc_links", {}))
    links.pop(str(interaction.user.id), None)
    _erlc_save(interaction.guild.id, "erlc_links", links)
    await respond_success(interaction, "Your Roblox account link was removed.")

erlc_group = app_commands.Group(name="erlc", description="ER:LC private server information")

@erlc_group.command(name="status", description="Show ER:LC server status and player count")
async def erlc_status_command(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    try:
        data = await _erlc_request("/v2/server", _erlc_api_key(interaction.guild.id))
        await interaction.followup.send(
            f"**{data.get('Name', 'ER:LC server')}**\nPlayers: **{data.get('CurrentPlayers', '?')}/{data.get('MaxPlayers', '?')}**\nJoin code: `{data.get('JoinKey') or 'Unavailable'}`",
            ephemeral=True
        )
    except Exception as exc:
        await interaction.followup.send(f"ER:LC status failed: {str(exc)[:1200]}", ephemeral=True)

@erlc_group.command(name="players", description="List players currently in the ER:LC server")
async def erlc_players_command(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    try:
        data = await _erlc_request("/v2/server?Players=true", _erlc_api_key(interaction.guild.id))
        players = data.get("Players") or []
        output = "\n".join(f"• {p.get('Player') or p.get('Name') or 'Unknown'} — {p.get('Team') or 'Unknown team'}" for p in players[:30]) or "No players currently online."
        await interaction.followup.send(f"**Players ({len(players)})**\n{output}{'\n…and more.' if len(players) > 30 else ''}", ephemeral=True)
    except Exception as exc:
        await interaction.followup.send(f"ER:LC player lookup failed: {str(exc)[:1200]}", ephemeral=True)

bot.tree.add_command(erlc_group)


# ==================================================
# GLOBAL COMMAND ERROR HANDLER
# ==================================================

@bot.tree.error
async def on_app_command_error(
    interaction: discord.Interaction,
    error: app_commands.AppCommandError
):
    original_error = getattr(error, "original", error)

    print(
        f"Slash command error in {interaction.guild}: "
        f"{type(original_error).__name__}: {original_error}"
    )

    if isinstance(error, app_commands.MissingPermissions):
        message = "You do not have the Discord permissions required for this command."

    elif isinstance(error, app_commands.CommandOnCooldown):
        message = "This command is on cooldown. Please try again shortly."

    elif isinstance(error, app_commands.CheckFailure):
        message = "You do not have permission to use this command."

    else:
        message = (
            "Something went wrong while running that command. "
            "The error has been printed in the bot console."
        )

    try:
        await respond_error(interaction, message)
    except discord.HTTPException:
        pass
# YOUR OTHER SAFEGUARD CODE ABOVE

# ==================================================
# BOT RUN
# ==================================================

if not TOKEN:
    raise RuntimeError(
        "DISCORD_TOKEN is missing. Check your .env file."
    )

print(f"Starting Georgia Systems {VERSION}...")
bot.run(TOKEN)
