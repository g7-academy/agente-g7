// PM2: dos programas separados. Si uno se cae, el otro sigue.
//   pm2 start ecosystem.config.js   ·   pm2 logs   ·   pm2 restart agente-api
module.exports = {
  apps: [
    {
      name: "agente-api",
      script: ".venv/bin/uvicorn",
      args: "app.main:app --host 127.0.0.1 --port 8000",
      interpreter: "none",
      max_memory_restart: "400M",
    },
    {
      name: "agente-programador",
      script: ".venv/bin/python",
      args: "-m app.programador",
      interpreter: "none",
    },
  ],
};
