# Ponerlo en línea (VPS con Linux)

Pide confirmación al alumno antes de cada paso que toque su servidor. Los comandos son para Ubuntu.

## 1. El código en GitHub (privado)
```bash
git init && git add . && git commit -m "Mi agente"
gh repo create mi-agente --private --source . --push
```
Antes de subir, revisa que `.env`, `datos/` y `logs/` no aparezcan en `git status`.

## 2. Preparar el servidor (una vez)
```bash
ssh usuario@IP
sudo apt update && sudo apt install -y python3-venv redis-server git
sudo npm install -g pm2          # si no hay npm: sudo apt install -y nodejs npm
git clone https://github.com/USUARIO/mi-agente.git && cd mi-agente
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
nano .env                        # pega aquí tus llaves; REDIS_URL=redis://localhost:6379/0 ; CHAT_WEB_HABILITADO=0 ; PUERTO
chmod 600 .env
.venv/bin/python scripts/verificar_config.py
.venv/bin/python -m pytest -q
```

## 3. Arrancar con PM2
```bash
pm2 start ecosystem.config.js    # agente-api, agente-programador y agente-telegram (si hay TELEGRAM_TOKEN)
pm2 save && pm2 startup          # pm2 startup imprime un comando con sudo: hay que correrlo
curl -s localhost:8000/health    # usa el PUERTO de tu .env
```

### Servidor compartido (el del curso)
Varias personas, un mismo servidor. Antes de instalar:
- Entra con **tu usuario**, nunca como root, y trabaja solo dentro de tu carpeta (`~/mi-agente`).
- Redis, Node y PM2 se instalan una sola vez para todos: revisa con `command -v redis-server pm2` antes de instalar.
- Cada agente lleva **su propio `PUERTO`** en `.env`. Para ver cuáles están ocupados: `ss -ltn`.
- `REDIS_PREFIJO` se deja vacío: cada carpeta usa el suyo y las pláticas no se mezclan.
- PM2 es de cada usuario: `pm2 list` solo enseña tus programas. No uses `sudo pm2`.
- No reinicies el servidor, Redis ni los programas de otra persona sin avisar.
- Quien tiene sudo puede leer el `.env` de los demás: usa llaves con límite de gasto y cámbialas al terminar.

## 4. HTTPS (necesario para WhatsApp y webhooks)
El agente escucha en `127.0.0.1:8000` (o el `PUERTO` de tu `.env`). Pon delante un servidor web con certificado. Con Caddy es lo más corto:
```bash
sudo apt install -y caddy
echo 'agente.TU-DOMINIO.com {
  reverse_proxy 127.0.0.1:8000
}' | sudo tee /etc/caddy/Caddyfile
sudo systemctl reload caddy
```
El dominio debe apuntar (registro A) a la IP del servidor. Si el servidor ya tiene Nginx o Traefik,
usa ese en lugar de Caddy.

## 5. Publicar mejoras
```bash
# en tu computadora
git add . && git commit -m "qué cambió" && git push
# en el servidor
cd mi-agente && git pull
.venv/bin/pip install -r requirements.txt        # si cambió
.venv/bin/python scripts/publicar_prompt.py --notas "..."   # si cambió el prompt (no requiere reinicio)
pm2 restart agente-api agente-programador        # si cambió código o agente.yaml
curl -s localhost:8000/health
```

## 6. Revisar
- `pm2 logs agente-api` · `tail -f logs/agente.jsonl` (un evento por línea, con su turno).
- `/health`: versión del prompt, memoria, CRM, modelo.
- `python scripts/ver_datos.py`: personas, citas y seguimientos.
- Respaldo: copia `datos/agente.db` con regularidad (es la libreta del agente).
