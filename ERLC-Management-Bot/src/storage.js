const fs = require("node:fs");
const path = require("node:path");

const DATA_DIR = path.join(process.cwd(), "data");
const FILE = path.join(DATA_DIR, "guilds.json");

function ensure() {
  fs.mkdirSync(DATA_DIR, { recursive: true });
  if (!fs.existsSync(FILE)) fs.writeFileSync(FILE, "{}\n", { mode: 0o600 });
}
function readAll() {
  ensure();
  try { return JSON.parse(fs.readFileSync(FILE, "utf8")); }
  catch { throw new Error("data/guilds.json is invalid JSON. Restore a backup before continuing."); }
}
function writeAll(data) {
  ensure();
  const temp = `${FILE}.tmp`;
  fs.writeFileSync(temp, JSON.stringify(data, null, 2) + "\n", { mode: 0o600 });
  fs.renameSync(temp, FILE);
}
function defaults() {
  return {
    encryptedApiKey: null,
    logs: { promotions: null, demotions: null, infractions: null, bans: null },
    permissions: { promote: [], massPromote: [], demote: [], infraction: [], ban: [] },
    ranks: [],
    links: {},
    cases: [],
    nextCaseId: 1,
    tempBans: [],
    tempBanHours: 24
  };
}
function getGuild(id) {
  const all = readAll();
  if (!all[id]) { all[id] = defaults(); writeAll(all); }
  return all[id];
}
function updateGuild(id, mutator) {
  const all = readAll();
  all[id] ||= defaults();
  mutator(all[id]);
  writeAll(all);
  return all[id];
}
module.exports = { getGuild, updateGuild };
