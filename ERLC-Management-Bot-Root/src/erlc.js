const BASE = "https://api.erlc.gg";

async function request(path, key, options = {}) {
  const response = await fetch(`${BASE}${path}`, {
    ...options,
    headers: {
      "server-key": key,
      "content-type": "application/json",
      ...(options.headers || {})
    },
    signal: AbortSignal.timeout(15000)
  });
  const body = await response.text();
  let data;
  try { data = body ? JSON.parse(body) : {}; } catch { data = { message: body }; }
  if (!response.ok) {
    const error = new Error(data.message || data.error || `ER:LC API returned HTTP ${response.status}`);
    error.status = response.status;
    throw error;
  }
  return data;
}
async function getServer(key, players = false) {
  return request(`/v2/server${players ? "?Players=true" : ""}`, key);
}
async function runCommand(key, command) {
  return request("/v2/server/command", key, {
    method: "POST",
    body: JSON.stringify({ command })
  });
}
module.exports = { getServer, runCommand };
