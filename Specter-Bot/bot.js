
require("dotenv").config();

const {
    Client,
    GatewayIntentBits,
    REST,
    Routes,
    SlashCommandBuilder
} = require("discord.js");

// ==========================================
// CONFIGURATION
// ==========================================

const PREFIX = ".";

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
        .setDescription("Get the Specter invite")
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
        const response = COMMAND_RESPONSES[commandName];

        if (!response) return;

        await interaction.reply({
            content: response.content,
            allowedMentions: {
                users: response.users
            }
        });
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
        const response = COMMAND_RESPONSES[commandName];

        if (!response) return;

        await message.reply({
            content: response.content,
            allowedMentions: {
                users: response.users
            }
        });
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
