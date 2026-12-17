# AutoCheck AI online zetten (gratis, voor een demo)

Alleen voor een demo met **nep-papieren**. Echte klantgegevens pas na controle door een advocaat (zie STARTEN_EN_VERKOPEN.md).

Drie gratis diensten:

| Dienst | Waarvoor |
|---|---|
| **Supabase** | database + opslag van de papieren |
| **Render** | de server (controle van de papieren) |
| **Netlify** | de website die garages zien |

Let op: de gratis server van Render **slaapt** na 15 minuten zonder bezoek. Het eerste bezoek duurt dan ± 1 minuut.

## Stap 1 – Supabase
1. Maak een account op supabase.com. Nieuw project, regio **Frankfurt (eu-central-1)**.
2. Ga naar **SQL Editor**. Plak de inhoud van `deploy/supabase-setup.sql`.
   Vervang eerst het wachtwoord door een lang willekeurig wachtwoord. Klik **Run**.
3. Noteer (niet in een chat plakken!):
   - **Project URL** (Settings > API) → `SUPABASE_URL`
   - **service_role key** (Settings > API) → `SUPABASE_SERVICE_ROLE_KEY`
   - **Session pooler** adres (Connect > Session pooler). Maak daarmee:
     `postgresql+psycopg://autocheck_app.<project-ref>:<wachtwoord>@<pooler-host>:5432/postgres` → `DATABASE_URL`

## Stap 2 – Render
1. Maak een account op render.com en koppel GitHub.
2. **New > Blueprint**, kies deze repository. Render leest `render.yaml`.
3. Render vraagt de geheime waarden. Vul in: `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`,
   `FRONTEND_URL` (het Netlify-adres, stap 3), `PILOT_SIGNUP_CODES` (bv. `DEMO-7Q4X=Demo garage`),
   `PLATFORM_ADMIN_EMAILS` (jouw e-mail). `ANTHROPIC_API_KEY` mag leeg.
4. Wacht tot het groen is. Test: `https://<naam>.onrender.com/api/health` toont `{"status":"ok"}`.

## Stap 3 – Netlify
1. Nieuwe site vanuit deze GitHub-repository (Netlify leest `netlify.toml`).
2. Bij **Environment variables**: `API_URL` = `https://<naam>.onrender.com`.
3. Deploy. Zet het Netlify-adres terug in Render als `FRONTEND_URL`.

## Inloggen
Open het Netlify-adres, klik **Registreren** en gebruik je aanmeldcode.
Zonder code kan niemand een account maken.

## Huidige demo (december 2026)
- Website: https://autocheck-ai-9d515c.netlify.app
- Server: https://autocheck-api-hvgs.onrender.com (Render, Frankfurt, gratis)
- Database + opslag: Supabase project `autocheck-ai` (Frankfurt)
- Getest met nep-dossier D04: upload, opslag, controle (VIN-fout gevonden), rapport, inloggen via de website.

## Website opnieuw online zetten (technisch)
De Next.js-hulp van Netlify zet de bestanden tijdens de build tijdelijk om. Bij een aparte build + upload:
```
API_URL=https://autocheck-api-hvgs.onrender.com netlify build --offline --context production
netlify deploy --prod --no-build --dir frontend/.netlify/static
```
(Een build op Netlify zelf, gekoppeld aan GitHub, heeft dit niet nodig.)
