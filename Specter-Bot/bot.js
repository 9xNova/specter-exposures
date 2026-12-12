
require("dotenv").config();

const {
    Client,
    GatewayIntentBits,
    REST,
    Routes,
    SlashCommandBuilder,
    EmbedBuilder
} = require("discord.js");

// ==========================================
// SAFEGUARD EXPOSURES CONFIGURATION
// ==========================================

const PREFIX = ".";

// PROTECTED USERS: 100% BACKFIRE
const PROTECTED_USERS = [
    "1444264639985619097",
    "1376692042654285864"
];

// TARGETED USERS: 50% BACKFIRE
const TARGETED_USERS = [
    // Add user IDs here:
    // "123456789012345678",
];

// DEFAULT BACKFIRE CHANCES
const DEFAULT_BACKFIRE_CHANCE = 0.15;
const TARGETED_BACKFIRE_CHANCE = 0.50;
const PROTECTED_BACKFIRE_CHANCE = 1.00;

// ==========================================
// BOT SETUP
// ==========================================

const client = new Client({
    intents: [
        GatewayIntentBits.Guilds,
        GatewayIntentBits.GuildMessages,
        GatewayIntentBits.MessageContent
    ]
});

// ==========================================
// SLASH COMMANDS
// ==========================================

const commands = [
    new SlashCommandBuilder()
        .setName("furry")
        .setDescription("Find out who is a furry"),

    new SlashCommandBuilder()
        .setName("cool")
        .setDescription("Find out who is cool"),

    new SlashCommandBuilder()
        .setName("creator")
        .setDescription("Find out who created SafeGuard Exposures"),

    new SlashCommandBuilder()
        .setName("immortal")
        .setDescription("Find out who is immortal"),

    new SlashCommandBuilder()
        .setName("safeguard")
        .setDescription("Get the Safeguard Discord invite"),

    new SlashCommandBuilder()
        .setName("specter")
        .setDescription("Get the Specter Discord invite"),

    new SlashCommandBuilder()
        .setName("kill")
        .setDescription("Start a showdown")
        .addUserOption(option =>
            option
                .setName("target")
                .setDescription("Choose a user")
                .setRequired(true)
        )
].map(command => command.toJSON());

// ==========================================
// REGISTER COMMANDS
// ==========================================

async function registerCommands() {
    const rest = new REST({ version: "10" })
        .setToken(process.env.DISCORD_TOKEN);

    console.log("Registering commands...");

    await rest.put(
        Routes.applicationCommands(process.env.CLIENT_ID),
        { body: commands }
    );

    console.log("Clearing old server commands...");

    const guilds = await client.guilds.fetch();

    for (const [guildId] of guilds) {
        await rest.put(
            Routes.applicationGuildCommands(
                process.env.CLIENT_ID,
                guildId
            ),
            { body: [] }
        );
    }

    console.log("Commands successfully registered!");
}

// ==========================================
// BACKFIRE SYSTEM
// ==========================================

// IMPORTANT: Chance is based on the COMMAND USER,
// NOT the person being targeted.

function getBackfireChance(attackerId) {
    if (PROTECTED_USERS.includes(attackerId)) {
        return PROTECTED_BACKFIRE_CHANCE;
    }

    if (TARGETED_USERS.includes(attackerId)) {
        return TARGETED_BACKFIRE_CHANCE;
    }

    return DEFAULT_BACKFIRE_CHANCE;
}

// ==========================================
// SHOWDOWN EMBED
// ==========================================

async function runShowdown(message, attacker, target) {
    if (attacker.id === target.id) {
        return message.reply("You cannot challenge yourself!");
    }

    const chance = getBackfireChance(attacker.id);
    const backfired = Math.random() < chance;

    const embed = new EmbedBuilder()
        .setTitle("SafeGuard Exposures | Showdown")
        .setColor(backfired ? 0xE74C3C : 0x3498DB)
        .setTimestamp()
        .setFooter({
            text: "SafeGuard Exposures • Just a harmless joke"
        });

    if (backfired) {
        embed.setDescription(
            `⚠️ **The showdown backfired!**\n\n` +
            `${attacker} challenged ${target}, but the showdown turned against them!\n\n` +
            `**${attacker.username} lost the showdown!**`
        );
    } else {
        embed.setDescription(
            `⚔️ **Showdown successful!**\n\n` +
            `${attacker} challenged ${target} and won!\n\n` +
            `**${target.username} lost the showdown!**`
        );
    }

    embed.addFields({
        name: "Showdown Result",
        value: backfired ? "Backfired!" : "Successful!"
    });

    await message.reply({
        embeds: [embed],
        allowedMentions: { parse: [] }
    });
}

// ==========================================
// SLASH COMMAND HANDLER
// ==========================================

client.on("interactionCreate", async interaction => {
    if (!interaction.isChatInputCommand()) return;

    try {
        switch (interaction.commandName) {

            case "furry":
                await interaction.reply({
                    content: "<@1376692042654285864> is a furry",
                    allowedMentions: {
                        users: ["1376692042654285864"]
                    }
                });
                break;

            case "cool":
                await interaction.reply({
                    content: "<@1209634701845725184> is cool",
                    allowedMentions: {
                        users: ["1209634701845725184"]
                    }
                });
                break;

            case "creator":
                await interaction.reply({
                    content: "<@1444264639985619097> is the creator of SafeGuard Exposures",
                    allowedMentions: {
                        users: ["1444264639985619097"]
                    }
                });
                break;

            case "immortal":
                await interaction.reply({
                    content: "<@1058260162298781746> is immortal",
                    allowedMentions: {
                        users: ["1058260162298781746"]
                    }
                });
                break;

            case "safeguard":
                await interaction.reply(
                    "Join Safeguard: https://discord.gg/38aRRWrJ6S"
                );
                break;

            case "specter":
                await interaction.reply(
                    "Join Specter Exposures: https://discord.gg/qgsuEMSZ6T"
                );
                break;

            case "kill": {
                const target = interaction.options.getUser("target");

                await interaction.reply({
                    content: "Preparing showdown...",
                    allowedMentions: { parse: [] }
                });

                await runShowdown(
                    interaction,
                    interaction.user,
                    target
                );
                break;
            }
        }
    } catch (error) {
        console.error("Slash command error:", error);

        if (interaction.replied || interaction.deferred) {
            await interaction.followUp({
                content: "Something went wrong.",
                ephemeral: true
            }).catch(() => {});
        } else {
            await interaction.reply({
                content: "Something went wrong.",
                ephemeral: true
            }).catch(() => {});
        }
    }
});

// ==========================================
// PREFIX COMMAND HANDLER
// ==========================================

client.on("messageCreate", async message => {
    if (message.author.bot || !message.guild) return;
    if (!message.content.startsWith(PREFIX)) return;

    const args = message.content
        .slice(PREFIX.length)
        .trim()
        .split(/\s+/);

    const command = args.shift()?.toLowerCase();

    try {
        switch (command) {

            case "furry":
                await message.reply({
                    content: "<@1376692042654285864> is a furry",
                    allowedMentions: {
                        users: ["1376692042654285864"]
                    }
                });
                break;

            case "cool":
                await message.reply({
                    content: "<@1209634701845725184> is cool",
                    allowedMentions: {
                        users: ["1209634701845725184"]
                    }
                });
                break;

            case "creator":
                await message.reply({
                    content: "<@1444264639985619097> is the creator of SafeGuard Exposures",
                    allowedMentions: {
                        users: ["1444264639985619097"]
                    }
                });
                break;

            case "immortal":
                await message.reply({
                    content: "<@1058260162298781746> is immortal",
                    allowedMentions: {
                        users: ["1058260162298781746"]
                    }
                });
                break;

            case "safeguard":
                await message.reply(
                    "Join Safeguard: https://discord.gg/38aRRWrJ6S"
                );
                break;

            case "specter":
                await message.reply(
                    "Join Specter Exposures: https://discord.gg/qgsuEMSZ6T"
                );
                break;

            case "kill": {
                const target = message.mentions.users.first();

                if (!target) {
                    return message.reply("Usage: `.kill @user`");
                }

                await runShowdown(
                    message,
                    message.author,
                    target
                );
                break;
            }
        }
    } catch (error) {
        console.error("Prefix command error:", error);

        await message.reply(
            "Something went wrong."
        ).catch(() => {});
    }
});

// ==========================================
// START BOT
// ==========================================

async function start() {
    if (!process.env.DISCORD_TOKEN || !process.env.CLIENT_ID) {
        console.error("Missing DISCORD_TOKEN or CLIENT_ID.");
        process.exit(1);
    }

    try {
        await client.login(process.env.DISCORD_TOKEN);
        await registerCommands();
    } catch (error) {
        console.error("Failed to start SafeGuard Exposures:", error);
        process.exit(1);
    }
}

start();

