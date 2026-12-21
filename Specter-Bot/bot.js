
require("dotenv").config();

const fs = require("fs");
const path = require("path");

const {
    Client,
    GatewayIntentBits,
    REST,
    Routes,
    SlashCommandBuilder,
    EmbedBuilder,
    ButtonBuilder,
    ButtonStyle,
    ActionRowBuilder
} = require("discord.js");

// ==========================================
// CONFIGURATION
// ==========================================

const PREFIX = ".";
const XP_MIN = 5;
const XP_MAX = 10;
const XP_COOLDOWN = 60_000;
const TRIVIA_REWARD = 25;
const TRIVIA_TIME = 30_000;

// ==========================================
// DATA STORAGE
// ==========================================

const DATA_FILE = path.join(__dirname, "data.json");

let database = {
    guilds: {}
};

if (fs.existsSync(DATA_FILE)) {
    try {
        database = JSON.parse(fs.readFileSync(DATA_FILE, "utf8"));

        if (!database.guilds) {
            database.guilds = {};
        }
    } catch (error) {
        console.error("Could not load data.json:", error);
    }
}

function saveDatabase() {
    fs.writeFileSync(
        DATA_FILE,
        JSON.stringify(database, null, 2)
    );
}

function getUserData(guildId, userId) {
    if (!database.guilds[guildId]) {
        database.guilds[guildId] = {};
    }

    if (!database.guilds[guildId][userId]) {
        database.guilds[guildId][userId] = {
            xp: 0
        };
    }

    return database.guilds[guildId][userId];
}

// ==========================================
// XP AND LEVEL SYSTEM
// ==========================================

function getLevelInfo(totalXP) {
    let level = 1;
    let remainingXP = totalXP;
    let neededXP = 100;

    while (remainingXP >= neededXP) {
        remainingXP -= neededXP;
        level++;
        neededXP = 100 + ((level - 1) * 50);
    }

    return {
        level,
        currentXP: remainingXP,
        neededXP
    };
}

function addXP(guildId, userId, amount) {
    const user = getUserData(guildId, userId);

    const oldLevel = getLevelInfo(user.xp).level;

    user.xp += amount;

    const newLevel = getLevelInfo(user.xp).level;

    saveDatabase();

    return {
        amount,
        oldLevel,
        newLevel,
        leveledUp: newLevel > oldLevel
    };
}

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
// TRIVIA QUESTIONS
// ==========================================

const TRIVIA_QUESTIONS = [
    {
        question: "Which planet is known as the Red Planet?",
        answers: ["Venus", "Mars", "Jupiter", "Mercury"],
        correct: 1
    },
    {
        question: "What is the largest ocean on Earth?",
        answers: ["Atlantic", "Indian", "Pacific", "Arctic"],
        correct: 2
    },
    {
        question: "How many sides does a hexagon have?",
        answers: ["Five", "Six", "Seven", "Eight"],
        correct: 1
    },
    {
        question: "What is the capital of Japan?",
        answers: ["Seoul", "Beijing", "Tokyo", "Bangkok"],
        correct: 2
    },
    {
        question: "Which animal is the largest mammal?",
        answers: ["Elephant", "Blue whale", "Giraffe", "Shark"],
        correct: 1
    },
    {
        question: "How many continents are there?",
        answers: ["Five", "Six", "Seven", "Eight"],
        correct: 2
    },
    {
        question: "What gas do plants absorb?",
        answers: ["Oxygen", "Carbon dioxide", "Nitrogen", "Hydrogen"],
        correct: 1
    },
    {
        question: "Which country invented pizza as we know it today?",
        answers: ["France", "Italy", "Spain", "Greece"],
        correct: 1
    },
    {
        question: "What is the fastest land animal?",
        answers: ["Lion", "Horse", "Cheetah", "Leopard"],
        correct: 2
    },
    {
        question: "How many minutes are in two hours?",
        answers: ["100", "110", "120", "130"],
        correct: 2
    }
];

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
        content: "<@1444264639985619097> is the creator of Safeguard Exposures",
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
// SLASH COMMANDS
// ==========================================

const commands = [
    ...Object.keys(COMMAND_RESPONSES).map(name =>
        new SlashCommandBuilder()
            .setName(name)
            .setDescription(`Run the ${name} command`)
            .toJSON()
    ),

    new SlashCommandBuilder()
        .setName("trivia")
        .setDescription("Answer a random trivia question")
        .toJSON(),

    new SlashCommandBuilder()
        .setName("rank")
        .setDescription("View your XP and level")
        .addUserOption(option =>
            option
                .setName("user")
                .setDescription("The user whose rank you want to view")
                .setRequired(false)
        )
        .toJSON(),

    new SlashCommandBuilder()
        .setName("leaderboard")
        .setDescription("View the server XP leaderboard")
        .toJSON()
];

// ==========================================
// RANK COMMAND
// ==========================================

async function showRank(context, guildId, user) {
    const data = getUserData(guildId, user.id);
    const info = getLevelInfo(data.xp);

    const progress = Math.floor(
        (info.currentXP / info.neededXP) * 100
    );

    const embed = new EmbedBuilder()
        .setColor(0x3498DB)
        .setTitle(`${user.username}'s Rank`)
        .setThumbnail(user.displayAvatarURL())
        .addFields(
            {
                name: "Level",
                value: `${info.level}`,
                inline: true
            },
            {
                name: "Total XP",
                value: `${data.xp}`,
                inline: true
            },
            {
                name: "Progress",
                value: `${info.currentXP}/${info.neededXP} XP (${progress}%)`
            }
        )
        .setFooter({
            text: "SafeGuard Exposures"
        })
        .setTimestamp();

    return context.reply({
        embeds: [embed],
        allowedMentions: { parse: [] }
    });
}

// ==========================================
// LEADERBOARD COMMAND
// ==========================================

async function showLeaderboard(context, guildId) {
    const guildData = database.guilds[guildId] || {};

    const entries = Object.entries(guildData)
        .sort((a, b) => b[1].xp - a[1].xp)
        .slice(0, 10);

    if (entries.length === 0) {
        return context.reply({
            content: "Nobody has earned XP yet. Start chatting to get on the leaderboard!",
            allowedMentions: { parse: [] }
        });
    }

    const lines = await Promise.all(
        entries.map(async ([userId, data], index) => {
            let username = `<@${userId}>`;

            try {
                const user = await client.users.fetch(userId);
                username = user.username;
            } catch {}

            const level = getLevelInfo(data.xp).level;

            return `**${index + 1}.** ${username} — Level ${level} • ${data.xp} XP`;
        })
    );

    const embed = new EmbedBuilder()
        .setColor(0xF1C40F)
        .setTitle("SafeGuard Exposures | XP Leaderboard")
        .setDescription(lines.join("\n"))
        .setFooter({
            text: "Server leaderboard • Top 10"
        })
        .setTimestamp();

    return context.reply({
        embeds: [embed],
        allowedMentions: { parse: [] }
    });
}

// ==========================================
// TRIVIA GAME
// ==========================================

async function startTrivia(context) {
    const question = TRIVIA_QUESTIONS[
        Math.floor(Math.random() * TRIVIA_QUESTIONS.length)
    ];

    const gameId = context.id || context.author.id;

    const buttons = question.answers.map((answer, index) =>
        new ButtonBuilder()
            .setCustomId(`trivia_${gameId}_${index}`)
            .setLabel(`${String.fromCharCode(65 + index)}. ${answer}`)
            .setStyle(ButtonStyle.Primary)
    );

    const row = new ActionRowBuilder().addComponents(buttons);

    const embed = new EmbedBuilder()
        .setColor(0x5865F2)
        .setTitle("SafeGuard Exposures | Trivia")
        .setDescription(
            `**${question.question}**\n\n` +
            "Choose your answer below!\n" +
            "You have 30 seconds."
        )
        .setFooter({
            text: `Correct answers earn ${TRIVIA_REWARD} XP`
        });

    let gameMessage;

    if (context.isChatInputCommand?.()) {
        await context.reply({
            embeds: [embed],
            components: [row]
        });

        gameMessage = await context.fetchReply();
    } else {
        gameMessage = await context.reply({
            embeds: [embed],
            components: [row]
        });
    }

    const answeredUsers = new Set();

    const collector = gameMessage.createMessageComponentCollector({
        time: TRIVIA_TIME
    });

    collector.on("collect", async buttonInteraction => {
        if (!buttonInteraction.customId.startsWith(`trivia_${gameId}_`)) {
            return;
        }

        if (answeredUsers.has(buttonInteraction.user.id)) {
            return buttonInteraction.reply({
                content: "You've already answered this question!",
                ephemeral: true
            });
        }

        answeredUsers.add(buttonInteraction.user.id);

        const selectedAnswer = Number(
            buttonInteraction.customId.split("_").pop()
        );

        if (selectedAnswer === question.correct) {
            const result = addXP(
                buttonInteraction.guildId,
                buttonInteraction.user.id,
                TRIVIA_REWARD
            );

            await buttonInteraction.update({
                embeds: [
                    EmbedBuilder.from(embed)
                        .setColor(0x2ECC71)
                        .setDescription(
                            `**${question.question}**\n\n` +
                            `Correct answer: **${question.answers[question.correct]}**\n\n` +
                            `${buttonInteraction.user} answered correctly and earned **${TRIVIA_REWARD} XP**!`
                        )
                ],
                components: []
            });

            if (result.leveledUp) {
                await buttonInteraction.followUp({
                    content: `Congratulations ${buttonInteraction.user}! You reached **Level ${result.newLevel}**!`,
                    allowedMentions: { users: [buttonInteraction.user.id] }
                });
            }

            collector.stop("answered");
        } else {
            await buttonInteraction.reply({
                content: "Not quite! Try another answer.",
                ephemeral: true
            });
        }
    });

    collector.on("end", async (_, reason) => {
        if (reason === "answered") return;

        const disabledRow = new ActionRowBuilder().addComponents(
            buttons.map(button => ButtonBuilder.from(button).setDisabled(true))
        );

        const updatedEmbed = EmbedBuilder.from(embed)
            .setColor(0x95A5A6)
            .setDescription(
                `**${question.question}**\n\n` +
                `Time is up! The correct answer was **${question.answers[question.correct]}**.`
            );

        await gameMessage.edit({
            embeds: [updatedEmbed],
            components: [disabledRow]
        }).catch(() => {});
    });
}

// ==========================================
// MESSAGE XP SYSTEM
// ==========================================

const xpCooldowns = new Map();

function awardMessageXP(message) {
    if (!message.guild) return;

    const key = `${message.guild.id}:${message.author.id}`;
    const now = Date.now();

    const lastEarned = xpCooldowns.get(key) || 0;

    if (now - lastEarned < XP_COOLDOWN) return;

    xpCooldowns.set(key, now);

    const amount = Math.floor(
        Math.random() * (XP_MAX - XP_MIN + 1)
    ) + XP_MIN;

    const result = addXP(
        message.guild.id,
        message.author.id,
        amount
    );

    if (result.leveledUp) {
        const embed = new EmbedBuilder()
            .setColor(0x2ECC71)
            .setTitle("Level Up!")
            .setDescription(
                `${message.author} reached **Level ${result.newLevel}**!\n\n` +
                `Keep chatting to earn more XP!`
            )
            .setTimestamp();

        message.channel.send({
            embeds: [embed],
            allowedMentions: { parse: [] }
        }).catch(() => {});
    }
}

// ==========================================
// REGISTER SLASH COMMANDS
// ==========================================

async function registerCommands() {
    const rest = new REST({ version: "10" })
        .setToken(process.env.DISCORD_TOKEN);

    // Remove an old server-specific kill command, if one exists.
    const guilds = await client.guilds.fetch();

    for (const [guildId] of guilds) {
        try {
            const existing = await rest.get(
                Routes.applicationGuildCommands(
                    process.env.CLIENT_ID,
                    guildId
                )
            );

            const remaining = existing.filter(
                command => command.name !== "kill"
            );

            if (remaining.length !== existing.length) {
                await rest.put(
                    Routes.applicationGuildCommands(
                        process.env.CLIENT_ID,
                        guildId
                    ),
                    { body: remaining }
                );
            }
        } catch (error) {
            console.error(`Could not clean commands in guild ${guildId}:`, error);
        }
    }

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
    if (interaction.isButton()) return;

    if (!interaction.isChatInputCommand()) return;

    try {
        const commandName = interaction.commandName;

        if (COMMAND_RESPONSES[commandName]) {
            const response = COMMAND_RESPONSES[commandName];

            return interaction.reply({
                content: response.content,
                allowedMentions: {
                    users: response.users
                }
            });
        }

        if (commandName === "trivia") {
            return startTrivia(interaction);
        }

        if (commandName === "rank") {
            const user =
                interaction.options.getUser("user") ||
                interaction.user;

            return showRank(
                interaction,
                interaction.guildId,
                user
            );
        }

        if (commandName === "leaderboard") {
            return showLeaderboard(
                interaction,
                interaction.guildId
            );
        }
    } catch (error) {
        console.error("Slash command error:", error);

        const response = {
            content: "Something went wrong while running that command.",
            ephemeral: true
        };

        if (interaction.replied || interaction.deferred) {
            await interaction.followUp(response).catch(() => {});
        } else {
            await interaction.reply(response).catch(() => {});
        }
    }
});

// ==========================================
// PREFIX COMMAND HANDLER
// ==========================================

client.on("messageCreate", async message => {
    if (message.author.bot || !message.guild) return;

    awardMessageXP(message);

    if (!message.content.startsWith(PREFIX)) return;

    const args = message.content
        .slice(PREFIX.length)
        .trim()
        .split(/\s+/);

    const commandName = args.shift()?.toLowerCase();

    if (!commandName) return;

    try {
        if (COMMAND_RESPONSES[commandName]) {
            const response = COMMAND_RESPONSES[commandName];

            return message.reply({
                content: response.content,
                allowedMentions: {
                    users: response.users
                }
            });
        }

        if (commandName === "trivia") {
            return startTrivia(message);
        }

        if (commandName === "rank") {
            const target = message.mentions.users.first() || message.author;

            return showRank(
                message,
                message.guild.id,
                target
            );
        }

        if (commandName === "leaderboard") {
            return showLeaderboard(
                message,
                message.guild.id
            );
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
