# Moving Castor to www.castor-advisory.com

Prepared 2026-11-25. Nothing here is applied yet: the product runs at
app.castor-advisory.com, and www.castor-advisory.com still serves the old talent site from
Cloudflare. The bare domain (castor-advisory.com) has no DNS record.

## What is already in place

- The app answers on any of the site's names; a request addressed to www returns the
  product today (checked from this machine).
- `CASTOR_CANONICAL_HOST` (api.py, `canonical_redirect`): when set, a page asked for under
  another name in the domain (app., the bare domain) is sent with a 301 to the same path on
  the canonical name. POSTs are answered where they land, so the Stripe webhook and sign-in
  forms are not broken by a redirect. Unset, it does nothing. Tested in
  test_the_site_answers_on_one_address.py.
- `config/cloudflared/config.www.yml`: the tunnel config with www and the bare domain
  added. Validated with `cloudflared tunnel ingress validate`. Not in use.

## Before going live (decisions and checks)

1. Claude credit: check the balance at platform.claude.com/settings/billing. A report
   costs about $1 to $1.50 and each visitor gets 3 free reports a day
   (`CASTOR_DAILY_RUNS`); consider 1 a day for a public link.
2. Email: send yourself a password reset and one message from the home page's contact
   form, and check both arrive and are not in spam.
3. DMARC: add a TXT record `_dmarc.castor-advisory.com` with
   `v=DMARC1; p=none; rua=mailto:education.castor.llc@gmail.com` in Cloudflare.
4. The old talent site: save anything you want from it; www will stop serving it.
5. Hosting: the site runs on this Mac through the tunnel. A restart, a closed lid or a
   lost network takes it down. Fine for a beta; move to proper hosting (Dockerfile and
   fly.toml are in the repo) before promoting it widely.

## Cutover, in order (about an hour)

1. Tunnel (on this Mac; a few seconds of downtime for app. too):

   ```bash
   cp ~/.cloudflared/config.yml ~/.cloudflared/config.yml.bak-before-www
   cp config/cloudflared/config.www.yml ~/.cloudflared/config.yml
   launchctl kickstart -k gui/$(id -u)/com.castor.tunnel
   ```

2. Cloudflare dashboard, zone castor-advisory.com:
   - Remove www.castor-advisory.com from the old site (Workers and Pages, the project's
     Custom domains), or delete its DNS record.
   - DNS: `www` CNAME `ba0a84dd-22a9-490a-976a-7da757de8c0f.cfargotunnel.com`, proxied.
   - DNS: `@` (the bare domain) CNAME to the same target, proxied (Cloudflare flattens it).
   - The tunnel's own `cloudflared tunnel route dns` cannot do this: its certificate is
     scoped to another zone (see the tunnel memory notes).

3. Google Cloud console, the OAuth client: add the authorized redirect URI
   `https://www.castor-advisory.com/auth/google/callback`. Keep the app. one until the
   redirect is on.

4. `.env` on this Mac (back it up first), then restart the server:

   ```text
   CASTOR_PUBLIC_URL=https://www.castor-advisory.com
   GOOGLE_REDIRECT_URI=https://www.castor-advisory.com/auth/google/callback
   CASTOR_CANONICAL_HOST=www.castor-advisory.com
   ```

   ```bash
   launchctl kickstart -k gui/$(id -u)/com.castor.server
   ```

5. Stripe (only matters once payments are on): set the webhook endpoint to
   `https://www.castor-advisory.com/billing/webhook`. It points at the site root now.

## After the switch, check

- https://www.castor-advisory.com/ shows the product's home page; /sample, /login and
  /library load.
- https://app.castor-advisory.com/survey and https://castor-advisory.com/ redirect to the
  same path on www.
- Sign in with email and with Google on www.
- `.venv/bin/python scripts/live_smoke.py https://www.castor-advisory.com`
- People signed in on app. sign in once more on www: sign-in cookies belong to one name.

## Rolling back

Put back `~/.cloudflared/config.yml.bak-before-www` and restart the tunnel, remove
`CASTOR_CANONICAL_HOST` and restore the two URLs in `.env`, restart the server, and point
www back at the old site in Cloudflare. app.castor-advisory.com keeps working throughout.
