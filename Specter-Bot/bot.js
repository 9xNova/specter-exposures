require("dotenv").config();

const {
    Client,
    GatewayIntentBits,
    REST,
    Routes,
    SlashCommandBuilder
} = require("discord.js");

const client = new Client({
    intents: [GatewayIntentBits.Guilds]
});

const commands = [
    new SlashCommandBuilder()
        .setName("furry")
        .setDescription("Find out who is a furry"),
    new SlashCommandBuilder()
        .setName("cool")
        .setDescription("Find out who is cool"),
    new SlashCommandBuilder()
        .setName("creator")
        .setDescription("Find out who created Specter Exposures")
].map(command => command.toJSON());

async function registerCommands() {
    const rest = new REST({ version: "10" }).setToken(process.env.DISCORD_TOKEN);

    console.log("Registering slash commands...");
    await rest.put(
        Routes.applicationCommands(process.env.CLIENT_ID),
        { body: commands }
    );
    console.log("Successfully registered slash commands!");
}

client.once("ready", () => {
    console.log(`${client.user.tag} is online!`);
});

client.on("interactionCreate", async interaction => {
    if (!interaction.isChatInputCommand()) return;

    switch (interaction.commandName) {
        case "furry":
            await interaction.reply({
                content: "<@1376692042654285864> is a furry",
                allowedMentions: { users: ["1376692042654285864"] }
            });
            break;

        case "cool":
            await interaction.reply({
                content: "<@1209634701845725184> is cool",
                allowedMentions: { users: ["1209634701845725184"] }
            });
            break;

        case "creator":
            await interaction.reply({
                content: "<@1444264639985619097> is the creator of Specter Exposures",
                allowedMentions: { users: ["1444264639985619097"] }
            });
            break;
    }
});

async function start() {
    if (!process.env.DISCORD_TOKEN || !process.env.CLIENT_ID) {
        console.error("Missing DISCORD_TOKEN or CLIENT_ID in your .env file.");
        process.exit(1);
    }

    try {
        await registerCommands();
        await client.login(process.env.DISCORD_TOKEN);
    } catch (error) {
        console.error("Failed to start the bot:", error);
        process.exit(1);
    }
}

start();
