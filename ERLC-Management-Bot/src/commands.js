const {
  SlashCommandBuilder, PermissionFlagsBits, ChannelType
} = require("discord.js");

const configure = new SlashCommandBuilder()
  .setName("configure")
  .setDescription("Configure this server's ER:LC bot settings (Discord owner only).")
  .addSubcommand(s => s.setName("api-key").setDescription("Connect this Discord server to an ER:LC private server.")
    .addStringOption(o => o.setName("key").setDescription("ER:LC private server API key").setRequired(true)))
  .addSubcommand(s => s.setName("logs").setDescription("Set the log channels.")
    .addChannelOption(o => o.setName("promotions").setDescription("Promotion logs").addChannelTypes(ChannelType.GuildText))
    .addChannelOption(o => o.setName("demotions").setDescription("Demotion logs").addChannelTypes(ChannelType.GuildText))
    .addChannelOption(o => o.setName("infractions").setDescription("Infraction logs").addChannelTypes(ChannelType.GuildText))
    .addChannelOption(o => o.setName("bans").setDescription("Ban logs").addChannelTypes(ChannelType.GuildText)))
  .addSubcommand(s => s.setName("permissions").setDescription("Set the Discord role allowed to run a command.")
    .addStringOption(o => o.setName("command").setDescription("Command category").setRequired(true)
      .addChoices(
        { name: "Individual promotion", value: "promote" },
        { name: "Mass promotion", value: "massPromote" },
        { name: "Demotion", value: "demote" },
        { name: "Warnings and strikes", value: "infraction" },
        { name: "Kick, ban and temp ban", value: "ban" }
      ))
    .addRoleOption(o => o.setName("role").setDescription("Role to add to this permission category").setRequired(true)))
  .addSubcommand(s => s.setName("rank-add").setDescription("Add a promotion level mapped to a Discord role.")
    .addStringOption(o => o.setName("name").setDescription("Rank name").setRequired(true))
    .addRoleOption(o => o.setName("role").setDescription("Discord role for this rank").setRequired(true))
    .addIntegerOption(o => o.setName("position").setDescription("Order; 1 is the lowest rank").setRequired(true).setMinValue(1).setMaxValue(100)))
  .addSubcommand(s => s.setName("rank-remove").setDescription("Remove a rank mapping.")
    .addStringOption(o => o.setName("name").setDescription("Rank name to remove").setRequired(true)))
  .addSubcommand(s => s.setName("tempban-hours").setDescription("Set the default temporary ban length.")
    .addIntegerOption(o => o.setName("hours").setDescription("Length in hours (1-720)").setRequired(true).setMinValue(1).setMaxValue(720)));

const link = new SlashCommandBuilder().setName("link").setDescription("Link your Discord account to your Roblox username.")
  .addStringOption(o => o.setName("roblox_username").setDescription("Your exact Roblox username").setRequired(true));
const unlink = new SlashCommandBuilder().setName("unlink").setDescription("Remove your Roblox account link.");
const status = new SlashCommandBuilder().setName("erlc").setDescription("ER:LC private server information.")
  .addSubcommand(s => s.setName("status").setDescription("Show server status and player count."))
  .addSubcommand(s => s.setName("players").setDescription("List players currently in the server."));
module.exports = [configure, link, unlink, status].map(c => c.toJSON());
