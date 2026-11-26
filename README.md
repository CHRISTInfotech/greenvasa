# GreenVasa

GreenVasa is a mobile-first neighbourhood marketplace for buying and selling pre-loved items. Lavasa is the initial city; additional cities can be activated by adding `City` records. Listings use city-, category- and item-specific URLs such as `/lavasa/vehicles/honda-activa-2019-1/`.

## Run locally

1. Use Python 3.10+ and install packages: `python -m pip install -r requirements.txt`
2. Copy `.env.example` to `.env` and set `SECRET_KEY`. For local development, `DEBUG=True` prints login-code emails to the runserver console.
3. Apply migrations: `python manage.py migrate`
4. Create an admin login: `python manage.py createsuperuser`
5. Start the server: `python manage.py runserver`

The local default database is SQLite for easy setup. Set `DATABASE_URL` to a PostgreSQL connection URL to use PostgreSQL. Lavasa and the starter categories are created by the initial data migration. Add/manage cities and categories at `/admin/`.

## Demo data and CSS

- `python manage.py seed_demo` creates sample listings and dashboard activity for the demo seller, including active, sold, hidden and expiring items plus saved/contacted examples (DEBUG only; `--clear` resets the demo seller's listings, `--force` overrides). To sign in as the sample seller locally, set a password with `python manage.py changepassword demo-seller@greenvasa.local`.
- Tailwind is prebuilt into `static/css/tailwind.css` (committed). After adding new utility classes run `npm install` then `npm run build:css`.
- Rate limits need a shared cache in production: set `REDIS_URL`, or set `CACHE_DATABASE_TABLE=gv_cache` and run `python manage.py createcachetable`.

## Free hosting, zero cost (Render + Neon + Brevo + R2)

1. Push this folder to a GitHub repo (`.env`, `db.sqlite3`, `node_modules/` are git-ignored).
2. Database: create a free project at neon.tech and copy its connection string (`postgresql://...`). It does not expire.
3. Email (password-reset and alert emails): create a free Brevo account, then SMTP & API > SMTP. Use host `smtp-relay.brevo.com`, port 587, and your SMTP login/key. Verify a sender address in Brevo and use it as `DEFAULT_FROM_EMAIL`.
4. Photos: create a free Cloudflare R2 bucket and an API token; note the bucket name, S3 endpoint URL and keys.
5. On render.com: New > Blueprint > select the repo. When asked, fill `DATABASE_URL` (Neon), `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` and the `AWS_*` R2 values. Migrations and the shared rate-limit cache table are created on every start.
6. Open the Render Shell and run `python manage.py createsuperuser`. Optional demo data: `python manage.py seed_demo --force`.
7. Free limits: the site sleeps after 15 min idle (first load ~50s). Use a free UptimeRobot monitor on the site URL to ping it every 5 minutes. The address is `yourapp.onrender.com` until you buy a domain.

## Photo storage, backups and moderators

- Photos (Cloudflare R2 or any S3 service): create a bucket, then set `AWS_STORAGE_BUCKET_NAME`, `AWS_S3_ENDPOINT_URL` (R2: `https://<account>.r2.cloudflarestorage.com`), `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`. Leave unset to use local disk.
- Backups: Render paid Postgres has daily backups; on the free plan run `pg_dump "$DATABASE_URL" > backup.sql` weekly and keep it off-server. Back up the photo bucket too.
- Admins: run `python manage.py createsuperuser`, then use Django's default admin at `/admin/`. The separate moderation and reports queues are available at `/admin/moderation-queue/` and `/admin/reports-queue/`.
- Monitoring: add a free UptimeRobot check on your site URL.

## Production settings

- Set a unique `SECRET_KEY`, `DEBUG=False`, and comma-separated `ALLOWED_HOSTS`.
- Set `DATABASE_URL` to a PostgreSQL connection URL.
- Configure SMTP with `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` and `DEFAULT_FROM_EMAIL` (Brevo, Amazon SES, Gmail app password, etc.) so password-reset and alert emails are delivered.
- Set `AWS_STORAGE_BUCKET_NAME` and S3-compatible credentials/endpoint to enable S3 image storage. Without it, uploaded images use local `MEDIA_ROOT`.
- Run `python manage.py collectstatic`; serve the app with a WSGI server such as Gunicorn behind HTTPS.

Uploads require 1-5 JPG/PNG/WebP images per listing, at 8 MB each; images are EXIF-corrected, resized to at most 1600×1600, and recompressed as JPEG. Vehicle listings include brand, model, year, kilometres, fuel type and owner count.

## Deployment

Common to all hosts: set `SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS` (your domain), `CSRF_TRUSTED_ORIGINS` (e.g. `https://greenvasa.example`), `DATABASE_URL`, SMTP email settings (`EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL`), and S3 variables for image storage (local disk is lost on Render/Railway restarts). Static files are served by WhiteNoise after `collectstatic`. Create the first admin with `python manage.py createsuperuser` (run in the host shell). Check settings with `python manage.py check --deploy`.

**Render:** push the repo, choose New > Blueprint; `render.yaml` provisions the web service only; use an external free PostgreSQL (e.g. Neon) via `DATABASE_URL`. Add SMTP and S3 variables in the dashboard.

**Railway:** add a PostgreSQL service and a service from the repo. `Procfile` runs migrations and Gunicorn. Reference the database as `DATABASE_URL=${{Postgres.DATABASE_URL}}`, set the common variables above, and run `python manage.py collectstatic --noinput` as part of the build command.

**VPS (Ubuntu):**
1. `sudo apt install python3-venv postgresql nginx`; create a database and user in PostgreSQL.
2. Clone the repo, create a virtualenv, `pip install -r requirements.txt`, and write a `.env` with the variables above.
3. `python manage.py migrate; python manage.py collectstatic --noinput`.
4. Run Gunicorn under systemd: `ExecStart=/path/venv/bin/gunicorn greenvasa.wsgi --bind 127.0.0.1:8000 --workers 3` with `EnvironmentFile=/path/.env`.
5. Nginx: proxy to `127.0.0.1:8000`, send `X-Forwarded-Proto $scheme`, set `client_max_body_size 10m`, and serve `/media/` from `MEDIA_ROOT` if not using S3. Enable HTTPS with `certbot --nginx`.

## Main flows

- Browse latest listings by city, category, keyword, price, area and condition; save favourites.
- Sign up or log in with an email and password (forgot-password link sends a reset email), then complete a name, mobile number, city and area/society profile. The mobile number is only used for Call/WhatsApp buttons and is required before posting.
- Post, edit, hide, mark sold and delete your own listings from My Listings.
- Open `/dashboard/` for your listings, saved items, contacted sellers, reports and profile. The profile's “After login, open” preference defaults to the home page; a safe `next` destination takes priority.
- Logged-in neighbours can see seller phone numbers and call or WhatsApp them. Listing pages can be shared on WhatsApp.
- Block emails and numbers from `/admin/` using Blocked emails / Blocked phones; blocked contacts cannot request a code or sign in. Blocking a user from moderation bans both their email and phone.
- Listings mentioning configured safety terms remain live but are flagged in the admin listing review queue. Edit terms in `/admin/marketplace/listingflagterm/`.
- The first-week listing cap is controlled by `NEW_SELLER_LISTING_LIMIT` and `NEW_SELLER_LISTING_WINDOW_DAYS`; the report auto-hide threshold defaults to three distinct reporters.
- Report evidence accepts private JPG/PNG/WebP proof images. It is stored outside the public media path locally; when using S3, keep the bucket private. Downloads are available only to staff with report-view permission.
- Install the site as a PWA; its service worker caches static assets only.

## Email alerts
Users can set alerts (category + optional keyword) at /alerts/. New matching listings trigger an email (max 50 per listing) with a stop link. Uses the same free Brevo SMTP quota as password-reset emails.
