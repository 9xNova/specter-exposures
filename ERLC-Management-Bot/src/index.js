require("dotenv").config();
const {
  Client, GatewayIntentBits, Partials, EmbedBuilder, Events
} = require("discord.js");
const { getGuild, updateGuild } = require("./storage");
const { encrypt, decrypt } = require("./crypto");
const erlc = require("./erlc");

const required = ["DISCORD_TOKEN", "CLIENT_ID", "MASTER_KEY"];
for (const name of required) if (!process.env[name]) throw new Error(`Missing ${name} in .env`);

const client = new Client({
  intents: [GatewayIntentBits.Guilds, GatewayIntentBits.GuildMembers, GatewayIntentBits.GuildMessages, GatewayIntentBits.MessageContent],
  partials: [Partials.Channel]
});

const clean = s => String(s || "").trim();
const safe = s => clean(s).replace(/[\r\n`]/g, "").slice(0, 500);
const logNames = { promotions: "promotions", demotions: "demotions", infractions: "infractions", bans: "bans" };

function isOwner(interaction) {
  return interaction.guild && interaction.guild.ownerId === interaction.user.id;
}
function hasAnyRole(member, ids = []) {
  return ids.some(id => member.roles.cache.has(id));
}
function apiKey(guildId) {
  const cfg = getGuild(guildId);
  if (!cfg.encryptedApiKey) throw new Error("ER:LC is not configured. Ask the Discord server owner to run /configure api-key.");
  return decrypt(cfg.encryptedApiKey);
}
async function sendLog(guild, type, title, fields) {
  const cfg = getGuild(guild.id);
  const channelId = cfg.logs[type];
  if (!channelId) return;
  const channel = await guild.channels.fetch(channelId).catch(() => null);
  if (!channel || !channel.isTextBased()) return;
  const embed = new EmbedBuilder().setColor(0x2767c7).setTitle(title).addFields(fields).setTimestamp();
  await channel.send({ embeds: [embed] }).catch(console.error);
}
function roleList(cfg, key) { return cfg.permissions[key] || []; }
function parseDuration(input) {
  const m = /^(\d+)(m|h|d)$/i.exec(input || "");
  if (!m) return null;
  const n = Number(m[1]);
  const factor = { m: 60_000, h: 3_600_000, d: 86_400_000 }[m[2].toLowerCase()];
  const ms = n * factor;
  return ms > 0 && ms <= 30 * 86_400_000 ? ms : null;
}
function parseInfraction(rest, defaultTempBanHours = 24) {
  const match = /^(Warn|Warning|Strike|Kick|Ban|Temp\s+Ban)\s+(.+)$/i.exec(rest);
  if (!match) return null;
  const type = match[1].toLowerCase().replace(/\s+/g, " ");
  let tail = match[2].trim();
  let duration = null;
  if (type === "temp ban") {
    const dm = /^(\d+[mhd])\s+(.+)$/i.exec(tail);
    if (dm) { duration = parseDuration(dm[1]); tail = dm[2]; }
    else duration = defaultTempBanHours * 60 * 60 * 1000;
    if (!duration) return null;
  }
  return { type, reason: tail, duration };
}
async function findLinkedMember(guild, robloxName) {
  const cfg = getGuild(guild.id);
  const target = clean(robloxName).toLowerCase();
  const entry = Object.entries(cfg.links).find(([, name]) => name.toLowerCase() === target);
  if (!entry) return null;
  return guild.members.fetch(entry[0]).catch(() => null);
}
function sortedRanks(cfg) { return [...cfg.ranks].sort((a, b) => a.position - b.position); }
async function setMappedRank(guild, member, newIndex) {
  const cfg = getGuild(guild.id);
  const ranks = sortedRanks(cfg);
  if (!ranks.length) throw new Error("No promotion ranks configured. The owner must use /configure rank-add first.");
  if (newIndex < 0 || newIndex >= ranks.length) throw new Error("That member is already at the highest/lowest configured rank.");
  const mappedIds = ranks.map(r => r.roleId);
  await member.roles.remove(mappedIds, "Safeguard ER:LC staff rank synchronization");
  await member.roles.add(ranks[newIndex].roleId, "Safeguard ER:LC staff rank synchronization");
  return ranks[newIndex];
}
async function currentRankIndex(member, cfg) {
  const ranks = sortedRanks(cfg);
  return ranks.findIndex(r => member.roles.cache.has(r.roleId));
}
async function logPromotion(guild, actor, member, robloxName, oldRank, newRank, reason, mass = false) {
  await sendLog(guild, "promotions", mass ? "Mass promotion" : "Promotion", [
    { name: "Roblox username", value: robloxName, inline: true },
    { name: "Discord member", value: `${member}`, inline: true },
    { name: "Rank", value: `${oldRank} → ${newRank}` },
    { name: "Reason", value: reason },
    { name: "Issued by", value: `${actor.tag} (${actor.id})` }
  ]);
}
async function doPromote(message, args) {
  const guild = message.guild, cfg = getGuild(guild.id);
  const isMass = args[0]?.toLowerCase() === "all";
  const permissionKey = isMass ? "massPromote" : "promote";
  if (!hasAnyRole(message.member, roleList(cfg, permissionKey))) {
    return message.reply(`You do not have the Discord role required for ${isMass ? "mass" : "individual"} promotions.`);
  }
  let steps = 1, reason, targets = [];
  if (isMass) {
    let index = 1;
    const multiplier = /^(\d{1,2})x$/i.exec(args[index] || "");
    if (multiplier) { steps = Number(multiplier[1]); index++; }
    if (steps < 1 || steps > 20) return message.reply("Mass promotions must be between 1x and 20x.");
    reason = args.slice(index).join(" ");
    if (!reason) return message.reply("Usage: `:promote all [3x] Reason` — a reason is required.");
    const linkedIds = Object.keys(cfg.links);
    for (const id of linkedIds) {
      const member = await guild.members.fetch(id).catch(() => null);
      if (!member) continue;
      const rankIndex = await currentRankIndex(member, cfg);
      if (rankIndex >= 0) targets.push({ member, roblox: cfg.links[id], rankIndex });
    }
  } else {
    const roblox = args[0];
    if (!roblox) return message.reply("Usage: `:promote RobloxUsername Reason`");
    reason = args.slice(1).join(" ");
    if (!reason) return message.reply("A reason is required. Usage: `:promote RobloxUsername Reason`");
    const member = await findLinkedMember(guild, roblox);
    if (!member) return message.reply("That Roblox username is not linked to a Discord member. They must run `/link` first.");
    const rankIndex = await currentRankIndex(member, cfg);
    targets.push({ member, roblox, rankIndex });
  }
  if (!targets.length) return message.reply("No linked members with a configured rank were found.");
  const ranks = sortedRanks(cfg);
  let done = 0, skipped = 0;
  for (const t of targets) {
    const next = t.rankIndex + steps;
    if (next >= ranks.length) { skipped++; continue; }
    try {
      const nextRank = await setMappedRank(guild, t.member, next);
      const oldName = t.rankIndex >= 0 ? ranks[t.rankIndex].name : "Unranked";
      await logPromotion(guild, message.author, t.member, t.roblox, oldName, nextRank.name, reason, isMass);
      done++;
    } catch (e) { console.error(e); skipped++; }
  }
  return message.reply(`Promotion complete: **${done}** updated${skipped ? `, **${skipped}** skipped` : ""}. ${isMass ? `Requested: ${steps}x. ` : ""}Reason: ${reason}`);
}
async function doDemote(message, args) {
  const cfg = getGuild(message.guild.id);
  if (!hasAnyRole(message.member, roleList(cfg, "demote"))) return message.reply("You do not have the Discord role required to demote staff.");
  const roblox = args[0], reason = args.slice(1).join(" ");
  if (!roblox || !reason) return message.reply("Usage: `:demote RobloxUsername Reason` — a reason is required.");
  const member = await findLinkedMember(message.guild, roblox);
  if (!member) return message.reply("That Roblox username is not linked. They must run `/link` first.");
  const ranks = sortedRanks(cfg), oldIndex = await currentRankIndex(member, cfg);
  if (oldIndex <= 0) return message.reply("That member has no configured rank to demote.");
  const oldName = ranks[oldIndex].name;
  const newRank = await setMappedRank(message.guild, member, oldIndex - 1);
  await sendLog(message.guild, "demotions", "Demotion", [
    { name: "Roblox username", value: roblox, inline: true },
    { name: "Discord member", value: `${member}`, inline: true },
    { name: "Rank", value: `${oldName} → ${newRank.name}` },
    { name: "Reason", value: reason },
    { name: "Issued by", value: `${message.author.tag} (${message.author.id})` }
  ]);
  return message.reply(`${roblox} was demoted to **${newRank.name}**. Reason: ${reason}`);
}
async function doInfraction(message, args) {
  const cfg = getGuild(message.guild.id);
  const roblox = args.shift();
  if (!roblox) return message.reply("Usage: `:infraction issue RobloxUsername Warn|Strike|Kick|Ban|Temp Ban [7d] Reason`");
  const parsed = parseInfraction(args.join(" "), cfg.tempBanHours || 24);
  if (!parsed || !parsed.reason) return message.reply("Invalid format. Examples: `:infraction issue Alex Warn Spamming` or `:infraction issue Alex Temp Ban 7d Repeated rule violations`.");
  const key = parsed.type === "ban" || parsed.type === "temp ban" || parsed.type === "kick" ? "ban" : "infraction";
  if (!hasAnyRole(message.member, roleList(cfg, key))) return message.reply("You do not have the Discord role required for this infraction type.");
  const caseData = {
    id: cfg.nextCaseId, roblox, type: parsed.type, reason: parsed.reason,
    issuerId: message.author.id, issuerTag: message.author.tag,
    createdAt: Date.now(), expiresAt: parsed.type === "temp ban" ? Date.now() + parsed.duration : null
  };
  updateGuild(message.guild.id, c => { c.cases.push(caseData); c.nextCaseId++; if (parsed.type === "temp ban") c.tempBans.push({ roblox, expiresAt: caseData.expiresAt, caseId: caseData.id }); });
  let apiResult = "Not sent to ER:LC";
  try {
    if (parsed.type === "kick") { await erlc.runCommand(apiKey(message.guild.id), `:kick ${safe(roblox)}`); apiResult = "ER:LC kick command accepted"; }
    if (parsed.type === "ban" || parsed.type === "temp ban") { await erlc.runCommand(apiKey(message.guild.id), `:ban ${safe(roblox)}`); apiResult = "ER:LC ban command accepted"; }
  } catch (e) { apiResult = `ER:LC action failed: ${e.message}`; }
  const logType = parsed.type === "ban" || parsed.type === "temp ban" ? "bans" : "infractions";
  await sendLog(message.guild, logType, `Infraction #${caseData.id}`, [
    { name: "Roblox username", value: roblox, inline: true },
    { name: "Type", value: parsed.type, inline: true },
    { name: "Reason", value: parsed.reason },
    { name: "Issued by", value: `${message.author.tag} (${message.author.id})` },
    { name: "ER:LC API", value: apiResult },
    ...(caseData.expiresAt ? [{ name: "Temporary ban expires", value: `<t:${Math.floor(caseData.expiresAt / 1000)}:F>` }] : [])
  ]);
  return message.reply(`Infraction **#${caseData.id}** recorded for **${roblox}**. ${apiResult}.`);
}
async function processExpiredTempBans() {
  const all = require("./storage").getAll?.();
  // Guild data is scanned from the JSON file to survive restarts.
  const fs = require("node:fs"), path = require("node:path");
  const file = path.join(process.cwd(), "data", "guilds.json");
  if (!fs.existsSync(file)) return;
  const data = JSON.parse(fs.readFileSync(file, "utf8"));
  for (const [guildId, cfg] of Object.entries(data)) {
    const due = (cfg.tempBans || []).filter(x => x.expiresAt <= Date.now());
    for (const item of due) {
      try {
        await erlc.runCommand(decrypt(cfg.encryptedApiKey), `:unban ${safe(item.roblox)}`);
      } catch (e) { console.error(`Temp-ban expiry failed for ${guildId}/${item.roblox}:`, e.message); continue; }
      updateGuild(guildId, c => { c.tempBans = c.tempBans.filter(x => x.caseId !== item.caseId); });
    }
  }
}
client.once(Events.ClientReady, async c => {
  console.log(`Logged in as ${c.user.tag}`);
  await processExpiredTempBans().catch(console.error);
  setInterval(() => processExpiredTempBans().catch(console.error), 60_000);
});
client.on(Events.InteractionCreate, async interaction => {
  try {
    if (!interaction.inGuild()) return;
    if (interaction.commandName === "configure") {
      if (!isOwner(interaction)) return interaction.reply({ content: "Only this Discord server's owner can use /configure.", ephemeral: true });
      const sub = interaction.options.getSubcommand();
      if (sub === "api-key") {
        const key = interaction.options.getString("key", true).trim();
        if (key.length < 8 || key.length > 500) return interaction.reply({ content: "That API key does not look valid.", ephemeral: true });
        const result = await erlc.getServer(key);
        updateGuild(interaction.guildId, c => { c.encryptedApiKey = encrypt(key); });
        return interaction.reply({ content: `ER:LC connected to **${result.Name || "your private server"}**. The key is encrypted in local storage.`, ephemeral: true });
      }
      if (sub === "logs") {
        const values = {};
        for (const name of Object.keys(logNames)) {
          const channel = interaction.options.getChannel(name);
          if (channel) values[name] = channel.id;
        }
        updateGuild(interaction.guildId, c => { Object.assign(c.logs, values); });
        return interaction.reply({ content: `Updated log channels: ${Object.keys(values).map(k => `${k}: <#${values[k]}>`).join(", ") || "no changes"}.`, ephemeral: true });
      }
      if (sub === "permissions") {
        const key = interaction.options.getString("command", true);
        const role = interaction.options.getRole("role", true);
        updateGuild(interaction.guildId, c => { c.permissions[key] = [...new Set([...(c.permissions[key] || []), role.id])]; });
        return interaction.reply({ content: `Added ${role} to the **${key}** permission list.`, ephemeral: true });
      }
      if (sub === "rank-add") {
        const name = interaction.options.getString("name", true).trim().slice(0, 50);
        const role = interaction.options.getRole("role", true);
        const position = interaction.options.getInteger("position", true);
        updateGuild(interaction.guildId, c => {
          c.ranks = c.ranks.filter(r => r.name.toLowerCase() !== name.toLowerCase() && r.roleId !== role.id);
          c.ranks.push({ name, roleId: role.id, position });
        });
        return interaction.reply({ content: `Mapped rank **${name}** to ${role} at position ${position}.`, ephemeral: true });
      }
      if (sub === "rank-remove") {
        const name = interaction.options.getString("name", true);
        updateGuild(interaction.guildId, c => { c.ranks = c.ranks.filter(r => r.name.toLowerCase() !== name.toLowerCase()); });
        return interaction.reply({ content: `Removed rank mapping **${name}**.`, ephemeral: true });
      }
      if (sub === "tempban-hours") {
        const hours = interaction.options.getInteger("hours", true);
        updateGuild(interaction.guildId, c => { c.tempBanHours = hours; });
        return interaction.reply({ content: `Default temp-ban length set to ${hours} hours. Note: use an explicit duration such as \`7d\` in the prefix command to override the default.`, ephemeral: true });
      }
    }
    if (interaction.commandName === "link") {
      const username = interaction.options.getString("roblox_username", true).trim();
      if (!/^[A-Za-z0-9_]{3,20}$/.test(username)) return interaction.reply({ content: "Enter a valid Roblox username (3–20 letters, numbers or underscores).", ephemeral: true });
      updateGuild(interaction.guildId, c => {
        for (const [id, name] of Object.entries(c.links)) if (name.toLowerCase() === username.toLowerCase()) delete c.links[id];
        c.links[interaction.user.id] = username;
      });
      return interaction.reply({ content: `Linked your Discord account to Roblox username **${username}**.`, ephemeral: true });
    }
    if (interaction.commandName === "unlink") {
      updateGuild(interaction.guildId, c => { delete c.links[interaction.user.id]; });
      return interaction.reply({ content: "Your Roblox link was removed.", ephemeral: true });
    }
    if (interaction.commandName === "erlc") {
      const key = apiKey(interaction.guildId);
      const sub = interaction.options.getSubcommand();
      const data = await erlc.getServer(key, sub === "players");
      if (sub === "status") return interaction.reply({ content: `**${data.Name}**\nPlayers: **${data.CurrentPlayers}/${data.MaxPlayers}**\nJoin code: \`${data.JoinKey || "Unavailable"}\``, ephemeral: true });
      const players = data.Players || [];
      const output = players.slice(0, 30).map(p => `• ${p.Player || p.Name || "Unknown"} — ${p.Team || "Unknown team"}`).join("\n") || "No players currently online.";
      return interaction.reply({ content: `**Players (${players.length})**\n${output}${players.length > 30 ? "\n…and more." : ""}`, ephemeral: true });
    }
  } catch (e) {
    console.error(e);
    const content = `Error: ${e.message}`;
    if (interaction.replied || interaction.deferred) await interaction.followUp({ content, ephemeral: true }).catch(() => {});
    else await interaction.reply({ content, ephemeral: true }).catch(() => {});
  }
});
client.on(Events.MessageCreate, async message => {
  if (!message.guild || message.author.bot || !message.content.startsWith(":")) return;
  const match = /^:([a-z]+)\s+([\s\S]*)$/i.exec(message.content.trim());
  if (!match) return;
  const command = match[1].toLowerCase(), rest = match[2].trim();
  try {
    if (command === "promote") await doPromote(message, rest.split(/\s+/));
    else if (command === "demote") await doDemote(message, rest.split(/\s+/));
    else if (command === "infraction") {
      const issue = /^issue\s+([\s\S]+)$/i.exec(rest);
      if (!issue) return message.reply("Usage: `:infraction issue RobloxUsername Type Reason`");
      await doInfraction(message, issue[1].trim().split(/\s+/));
    }
  } catch (e) {
    console.error(e);
    await message.reply(`Command failed: ${e.message}`).catch(() => {});
  }
});
client.login(process.env.DISCORD_TOKEN);
