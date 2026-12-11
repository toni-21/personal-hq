# VPS deployment

This is a **reference procedure**, not an executed environment. Personal HQ is
built local-first; a VPS deployment should be treated as a separate, reviewed
change. The goal is the same stack behind HTTPS, with only the reverse proxy
reachable from the internet.

If you only need remote access for yourself, a private Tailscale network or a
WireGuard tunnel is simpler and safer than publishing the app. Use this guide
when you specifically need a public HTTPS endpoint.

## Target shape

```text
Internet
   :80/:443  Caddy
               ├── hq.example.com  → 127.0.0.1:3100  (Next.js)
               └── ai.example.com  → 127.0.0.1:3000  (Open WebUI, optional)

Loopback only:
   127.0.0.1:8000   FastAPI (never proxied directly)
   127.0.0.1:5678   n8n (admin only; Tailscale preferred)

Private Docker networks:
   web ── api ── db
   open-webui ── api
   n8n ── api/db
```

All browser traffic goes to Next.js. The Next.js route handlers proxy `/api/*`
to FastAPI inside the Docker network. Do **not** expose FastAPI on
`/api/*` at Caddy: that would bypass the session proxy and the browser cookie
policy.

## Sizing

A small VPS is enough: 2 vCPU, 4 GB RAM and 40–60 GB SSD for the core stack plus
Open WebUI and backups. Add disk for photos, notes and long retention. The
running containers use roughly 1.3 GB; builds need more headroom. Do not
oversubscribe memory below 4 GB with Open WebUI enabled.

## 1. Provision the host

1. Create an Ubuntu LTS VPS. Add your SSH key during creation.
2. Point `hq.example.com` and `ai.example.com` at the VPS (A/AAAA).
3. SSH in and update:

   ```sh
   sudo apt update && sudo apt upgrade -y
   sudo timedatectl set-timezone Europe/London
   ```

4. Create a non-root admin user if the provider did not, add your key, and
   disable password SSH.
5. Firewall:

   ```sh
   sudo ufw default deny incoming
   sudo ufw default allow outgoing
   sudo ufw allow 22/tcp
   sudo ufw allow 80/tcp
   sudo ufw allow 443/tcp
   sudo ufw enable
   ```

6. Install Docker Engine and the Compose plugin from Docker's official
   repository. Add your admin user to the `docker` group only if you accept
   that Docker access is root-equivalent.

7. Optional but recommended: install Tailscale for SSH and n8n admin access.
   Keep the tailnet private.

## 2. Get the code and secrets

```sh
git clone https://github.com/toni-21/personal-hq.git /srv/personal-hq
cd /srv/personal-hq
make init-env
```

Edit `.env` for the public host:

```dotenv
HQ_WEB_ORIGIN=https://hq.example.com
HQ_ALLOWED_HOSTS=localhost,127.0.0.1,api,hq.example.com
NEXT_PUBLIC_HQ_AI_URL=https://ai.example.com
HQ_WEB_PORT=3100
HQ_API_PORT=8000
HQ_N8N_PORT=5678
```

`NEXT_PUBLIC_HQ_AI_URL` is baked into the Next.js build. Rebuild the web image
when it changes (`make up` does this). Leave it empty for a loopback-only
install.

Generate independent values with `make init-env`; do not copy a laptop `.env`.
Store `N8N_ENCRYPTION_KEY`, the database passwords and the backup passphrase in
a password manager. Back up `.env` only inside an encrypted archive.

## 3. Start the core stack

```sh
make backup   # if restoring or updating
make up
make smoke
```

`make up` builds, migrates and waits for readiness. The API and n8n ports are
bound to `127.0.0.1`; they are not public. The web port is also loopback; Caddy
is the only public listener.

Create the owner:

```sh
make setup-code
```

Open `https://hq.example.com` **after** Caddy is configured, not before. The
setup code expires in 15 minutes.

## 4. Install Caddy

```sh
sudo apt install -y debian-keyring debian-archive-keyring apt-transport-https curl
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
  | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
  | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt update && sudo apt install -y caddy
```

`/etc/caddy/Caddyfile`:

```caddyfile
hq.example.com {
	encode zstd gzip
	header {
		Strict-Transport-Security "max-age=31536000; includeSubDomains"
		X-Content-Type-Options "nosniff"
		Referrer-Policy "strict-origin-when-cross-origin"
		X-Frame-Options "DENY"
		Permissions-Policy "camera=(), microphone=(self \"https://ai.example.com\"), geolocation=()"
	}
	reverse_proxy 127.0.0.1:3100
}

ai.example.com {
	encode zstd gzip
	header {
		Strict-Transport-Security "max-age=31536000; includeSubDomains"
		X-Content-Type-Options "nosniff"
		Referrer-Policy "strict-origin-when-cross-origin"
		Content-Security-Policy "frame-ancestors https://hq.example.com"
	}
	reverse_proxy 127.0.0.1:3000
}
```

Replace `ai.example.com` in the microphone allowlist with the exact
`NEXT_PUBLIC_HQ_AI_URL` origin. The HQ iframe also delegates `microphone` in
`apps/web/app/ai-panel.tsx`; both the header and the iframe must allow it for
voice input to work.

Validate and reload:

```sh
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
sudo journalctl -u caddy -f
```

Caddy obtains and renews certificates automatically. If DNS is not ready, fix it
before reloading; repeated failures can hit Let's Encrypt rate limits.

For n8n, prefer `tailscale serve` or an SSH tunnel rather than a public
`n8n.example.com`:

```sh
ssh -L 5678:127.0.0.1:5678 admin@vps
```

## 5. Start Open WebUI (optional)

```sh
make openwebui
```

Open WebUI joins `personal-hq_default` and reaches the API at
`http://api:8000`. Set `HQ_WEB_ORIGIN=https://hq.example.com` in the Open WebUI
container as well, and confirm the tool's `HQ_ORIGIN` is the public HTTPS
origin. Restrict Open WebUI's own sign-up after the owner account exists. If
Open WebUI is not exposed at `ai.example.com`, leave `NEXT_PUBLIC_HQ_AI_URL`
empty and use a Tailscale-only URL instead.

Open WebUI sessions are separate from Personal HQ sessions. Use a long password
and keep the instance patched. If the AI panel is embedded, the `ai.example.com`
Caddy policy must allow `https://hq.example.com` as a frame ancestor; the
example above does that.

## 6. Enable automation (optional)

```sh
make n8n-import
```

Activate `hq-daily`, `hq-weekly` and `hq-reminder`. Do not activate
`hq-failure`; it is an Error Trigger and is referenced as the error workflow.
Keep n8n on loopback and reach it through SSH or Tailscale.

Set the same `HQ_AI_TOKEN` in `.env`, Open WebUI and n8n. The token is a
service credential; rotate it by changing `.env` and restarting all three.

## 7. Back up and restore

Back up together:

- `personal_hq` and `n8n` PostgreSQL dumps.
- `personal-hq_pgdata` and `personal-hq_n8n_data` (or dumps).
- The `open-webui` volume (chats, memories, knowledge).
- The notes vault (`HQ_NOTES_DIR`).
- `.env` and `N8N_ENCRYPTION_KEY` in a password manager.
- The Caddyfile and any deployment override.

The macOS scripts in `infra/scripts/` are a reference, not a Linux backup
product. On a VPS, use a systemd timer or cron job that:

1. Dumps both databases.
2. Archives the notes vault and Open WebUI volume.
3. Encrypts with a key stored outside the archive.
4. Copies to an off-site bucket or a second host.
5. Prunes old archives.
6. Runs a restore rehearsal monthly.

Example dump commands:

```sh
docker compose --env-file .env -f infra/docker-compose.yml exec -T db \
  pg_dump -U postgres -d personal_hq -Fc > personal_hq.dump
docker compose --env-file .env -f infra/docker-compose.yml exec -T db \
  pg_dump -U postgres -d n8n -Fc > n8n.dump
```

Restore only into a clean stack. Decrypt, restore both databases, restore the
volumes, start the stack and verify login, notes, reports and automation. A
backup that has not been restored is a hypothesis, not a backup.

## 8. Security and operations

- Keep 8000, 3100, 3000 and 5678 on loopback. Only Caddy binds 80/443.
- Use HTTPS only and `Secure` cookies. `HQ_WEB_ORIGIN=https://...` makes the API
  issue secure cookies and accept the public origin.
- Set `HQ_ALLOWED_HOSTS` to the public web host plus loopback and `api`.
- Do not expose PostgreSQL, the API or n8n to the internet.
- Keep the host and images patched; pin image versions and review upgrades.
- Add fail2ban or provider-level protection for SSH. Caddy rate limiting needs a
  plugin or an upstream proxy; document whichever you choose.
- Rotate the AI token and database passwords after any suspected exposure.
- Back up `N8N_ENCRYPTION_KEY`; without it, stored n8n credentials are lost.
- Monitor disk, container health, certificate renewal, backup age and the
  OpenRouter spend limit.
- Run `make check`, `make test-db` and `make smoke` after changes. Run the
  browser proof against a disposable stack, not the live one.

## 9. Acceptance checklist

- [ ] `https://hq.example.com` loads with a valid certificate and HSTS.
- [ ] The owner can sign in; cookies are `Secure`, HttpOnly and SameSite=Lax.
- [ ] `/api/*` works through Next.js; FastAPI is not directly reachable.
- [ ] Notes create and edit against the mounted vault.
- [ ] Reports generate and the Reports page lists failures.
- [ ] Open WebUI loads in the panel and its tool calls the API.
- [ ] n8n is reachable only through SSH/Tailscale; scheduled workflows run.
- [ ] Telegram reminders reach the owner chat.
- [ ] A backup restores on a clean VPS.
- [ ] No secret appears in Git, logs, Compose output or the browser.

## Rollback

Keep the previous image tags and a pre-change database dump. To roll back:

```sh
make backup
docker compose --env-file .env -f infra/docker-compose.yml down
# restore the previous checkout and environment
make up
```

Do not delete the `pgdata` volume. If a migration is not reversible, restore the
dump instead of forcing a downgrade.
