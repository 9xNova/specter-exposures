const {
  SlashCommandBuilder, PermissionFlagsBits, ChannelType
} = require("discord.js");

const configure = new SlashCommandBuilder()
  .setName("configure")
  .setDescription("Open the ER:LC configuration panel (Discord server owner only).");

const link = new SlashCommandBuilder().setName("link").setDescription("Link your Discord account to your Roblox username.")
  .addStringOption(o => o.setName("roblox_username").setDescription("Your exact Roblox username").setRequired(true));
const unlink = new SlashCommandBuilder().setName("unlink").setDescription("Remove your Roblox account link.");
const status = new SlashCommandBuilder().setName("erlc").setDescription("ER:LC private server information.")
  .addSubcommand(s => s.setName("status").setDescription("Show server status and player count."))
  .addSubcommand(s => s.setName("players").setDescription("List players currently in the server."));
module.exports = [configure, link, unlink, status].map(c => c.toJSON());
