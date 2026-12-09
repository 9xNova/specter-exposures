const crypto = require("node:crypto");

function masterKey() {
  const raw = process.env.MASTER_KEY || "";
  let key;
  try { key = Buffer.from(raw, "base64"); } catch {}
  if (!key || key.length !== 32) throw new Error("MASTER_KEY must be a base64-encoded 32-byte key. See README.md.");
  return key;
}
function encrypt(plain) {
  const iv = crypto.randomBytes(12);
  const cipher = crypto.createCipheriv("aes-256-gcm", masterKey(), iv);
  const encrypted = Buffer.concat([cipher.update(plain, "utf8"), cipher.final()]);
  return [iv, cipher.getAuthTag(), encrypted].map(x => x.toString("base64")).join(".");
}
function decrypt(value) {
  if (!value) return null;
  const [ivB, tagB, dataB] = value.split(".");
  const decipher = crypto.createDecipheriv("aes-256-gcm", masterKey(), Buffer.from(ivB, "base64"));
  decipher.setAuthTag(Buffer.from(tagB, "base64"));
  return Buffer.concat([decipher.update(Buffer.from(dataB, "base64")), decipher.final()]).toString("utf8");
}
module.exports = { encrypt, decrypt };
