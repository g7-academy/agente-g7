// PM2: programas separados. Si uno se cae, los otros siguen.
//   pm2 start ecosystem.config.js   ·   pm2 logs   ·   pm2 restart agente-api
// El puerto y el modo de Telegram salen de .env (PUERTO, TELEGRAM_MODO).
const fs = require("fs");
const path = require("path");

const env = {};
const archivo = path.join(__dirname, ".env");
if (fs.existsSync(archivo)) {
  for (const linea of fs.readFileSync(archivo, "utf8").split(/\r?\n/)) {
    const m = linea.match(/^\s*([A-Z_]+)\s*=\s*(.*?)\s*$/);
    if (m) env[m[1]] = m[2].replace(/^["']|["']$/g, "");
  }
}
const puerto = env.PUERTO || "8000";

const apps = [
  {
    name: "agente-api",
    cwd: __dirname,
    script: ".venv/bin/uvicorn",
    args: `app.main:app --host 127.0.0.1 --port ${puerto}`,
    interpreter: "none",
    max_memory_restart: "400M",
  },
  {
    name: "agente-programador",
    cwd: __dirname,
    script: ".venv/bin/python",
    args: "-u -m app.programador",
    interpreter: "none",
  },
];

// Telegram sin dominio: un programa que pregunta si hay mensajes nuevos.
if (env.TELEGRAM_TOKEN && (env.TELEGRAM_MODO || "polling") === "polling") {
  apps.push({
    name: "agente-telegram",
    cwd: __dirname,
    script: ".venv/bin/python",
    args: "-u scripts/telegram_polling.py",
    interpreter: "none",
    max_memory_restart: "400M",
    restart_delay: 5000,
  });
}

module.exports = { apps };
