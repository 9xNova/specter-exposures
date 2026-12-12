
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
// CONFIGURATION
// ==========================================

const PREFIX = ".";

const PROTECTED_USERS = [
    "1444264639985619097",
    "1376692042654285864"
];

const TARGETED_USERS = [
    // Add Discord user IDs here
    // "123456789012345678",
];

const DEFAULT_BACKFIRE_CHANCE = 0.15;
const TARGETED_BACKFIRE_CHANCE = 0.50;

// ==========================================
// DISCORD CLIENT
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
        .setDescription("Find out who created Specter Exposures"),

    new SlashCommandBuilder()
        .setName("immortal")
        .setDescription("Find out who is immortal"),

    new SlashCommandBuilder()
        .setName("safeguard")
        .setDescription("Get the SafeGuard invite"),

    new SlashCommandBuilder()
        .setName("specter")
        .setDescription("Get the Specter invite"),

    new SlashCommandBuilder()
        .setName("kill")
        .setDescription("Challenge someone to a showdown")
        .addUserOption(option =>
            option
                .setName("target")
                .setDescription("The person you want to challenge")
                .setRequired(true)
        )
].map(command => command.toJSON());

// ==========================================
// COMMAND RESPONSES
// ==========================================

const COMMAND_RESPONSES = {
    furry: {
        content: "<@1376692042654285864> is a furry",
        users: ["1376692042654285864"]
    },

    cool: {
        content: "<@1209634701845725184> is cool",
        users: ["1209634701845725184"]
    },

    creator: {
        content: "<@1444264639985619097> is the creator of Specter Exposures",
        users: ["1444264639985619097"]
    },

    immortal: {
        content: "<@1058260162298781746> is immortal",
        users: ["1058260162298781746"]
    },

    safeguard: {
        content: "https://discord.gg/38aRRWrJ6S",
        users: []
    },

    specter: {
        content: "https://discord.gg/qgsuEMSZ6T",
        users: []
    }
};

// ==========================================
// BACKFIRE SYSTEM
// ==========================================

function shouldBackfire(attackerId, targetId) {
    const attackerProtected = PROTECTED_USERS.includes(attackerId);
    const targetProtected = PROTECTED_USERS.includes(targetId);

    // Protected targets always make the attacker lose
    if (targetProtected && !attackerProtected) {
        return true;
    }

    // Protected attackers always win
    if (attackerProtected) {
        return false;
    }

    // Targeted users have a 50% chance
    if (TARGETED_USERS.includes(attackerId)) {
        return Math.random() < TARGETED_BACKFIRE_CHANCE;
    }

    // Everyone else has a 15% chance
    return Math.random() < DEFAULT_BACKFIRE_CHANCE;
}

// ==========================================
// SHOWDOWN SYSTEM
// ==========================================

async function runShowdown(context, attacker, target) {
    if (attacker.id === target.id) {
        return context.reply({
            content: "You cannot challenge yourself!",
            allowedMentions: { parse: [] }
        });
    }

    const attackerProtected = PROTECTED_USERS.includes(attacker.id);
    const targetProtected = PROTECTED_USERS.includes(target.id);

    const backfired = shouldBackfire(attacker.id, target.id);

    console.log("========== SHOWDOWN DEBUG ==========");
    console.log("Attacker:", attacker.username, attacker.id);
    console.log("Target:", target.username, target.id);
    console.log("Attacker protected:", attackerProtected);
    console.log("Target protected:", targetProtected);
    console.log("Backfired:", backfired);
    console.log("====================================");

    const embed = new EmbedBuilder()
        .setTitle("SafeGuard Exposures | Showdown")
        .setTimestamp()
        .setFooter({
            text: "SafeGuard Exposures • Just a harmless joke"
        });

    if (backfired) {
        embed
            .setColor(0xE74C3C)
            .setDescription(
                `The showdown backfired!\n\n` +
                `${attacker} challenged ${target}, but it turned against ${attacker}!\n\n` +
                `**${attacker.username} lost the showdown!**`
            );
    } else {
        embed
            .setColor(0x3498DB)
            .setDescription(
                `${attacker} challenged ${target} and won!\n\n` +
                `**${target.username} lost the showdown!**`
            );
    }

    return context.reply({
        embeds: [embed],
        allowedMentions: { parse: [] }
    });
}

// ==========================================
// REGISTER SLASH COMMANDS
// ==========================================

async function registerCommands() {
    const rest = new REST({ version: "10" })
        .setToken(process.env.DISCORD_TOKEN);

    console.log("Registering slash commands...");

    // Clear old server-specific commands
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

    // Register current global commands
    await rest.put(
        Routes.applicationCommands(process.env.CLIENT_ID),
        { body: commands }
    );

    console.log("Slash commands registered successfully!");
}

// ==========================================
// BOT READY
// ==========================================

client.once("ready", () => {
    console.log(`Logged in as ${client.user.tag}`);
    console.log("SafeGuard Exposures is online!");
});

// ==========================================
// SLASH COMMAND HANDLER
// ==========================================

client.on("interactionCreate", async interaction => {
    if (!interaction.isChatInputCommand()) return;

    const commandName = interaction.commandName;

    try {
        if (commandName === "kill") {
            const target = interaction.options.getUser("target");

            return await runShowdown(
                interaction,
                interaction.user,
                target
            );
        }

        const response = COMMAND_RESPONSES[commandName];

        if (response) {
            return await interaction.reply({
                content: response.content,
                allowedMentions: {
                    users: response.users
                }
            });
        }
    } catch (error) {
        console.error("Slash command error:", error);

        const errorMessage = {
            content: "Something went wrong while running that command.",
            allowedMentions: { parse: [] }
        };

        if (interaction.replied || interaction.deferred) {
            await interaction.followUp(errorMessage).catch(() => {});
        } else {
            await interaction.reply(errorMessage).catch(() => {});
        }
    }
});

// ==========================================
// PREFIX COMMAND HANDLER
// ==========================================

client.on("messageCreate", async message => {
    if (message.author.bot) return;
    if (!message.content.startsWith(PREFIX)) return;

    const args = message.content
        .slice(PREFIX.length)
        .trim()
        .split(/\s+/);

    const commandName = args.shift()?.toLowerCase();

    if (!commandName) return;

    try {
        if (commandName === "kill") {
            const target = message.mentions.users.first();

            if (!target) {
                return message.reply({
                    content: "Usage: `.kill @user`",
                    allowedMentions: { parse: [] }
                });
            }

            return await runShowdown(
                message,
                message.author,
                target
            );
        }

        const response = COMMAND_RESPONSES[commandName];

        if (response) {
            return message.reply({
                content: response.content,
                allowedMentions: {
                    users: response.users
                }
            });
        }
    } catch (error) {
        console.error("Prefix command error:", error);

        await message.reply({
            content: "Something went wrong while running that command.",
            allowedMentions: { parse: [] }
        }).catch(() => {});
    }
});

// ==========================================
// START BOT
// ==========================================

async function startBot() {
    if (!process.env.DISCORD_TOKEN || !process.env.CLIENT_ID) {
        console.error("Missing DISCORD_TOKEN or CLIENT_ID.");
        process.exit(1);
    }

    try {
        await client.login(process.env.DISCORD_TOKEN);
        await registerCommands();
    } catch (error) {
        console.error("Bot startup error:", error);
        process.exit(1);
    }
}

startBot();
