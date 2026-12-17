# AutoCheck AI – starten en verkopen (eenvoudige uitleg)

## Wat zit er in de download?
- `backend/` – de server: leest papieren, zoekt fouten, maakt rapporten
- `frontend/` – de website voor de garages
- `docs/` – uitleg, testrapport (`SYNTHETIC_TEST_REPORT.md`) en checklists
- `backend/tests/synthetic_datasets/` – 40 nep-dossiers om te testen (niet echt, met watermerk)

## Starten op een computer (om te testen)
Volg `README.md`, stap 2 tot 5. Kort samengevat heb je nodig:
1. Python, Node.js, PostgreSQL en Tesseract (OCR)
2. Daarna start je drie programma's: de server, de worker en de website

Zonder AI-sleutel werkt de app met vaste regels. Met een sleutel van Anthropic of OpenAI leest ze nieuwe en slechte papieren beter.

## Wat nodig is voor je kan verkopen
| Wat | Wie |
|---|---|
| Een bedrijf (KBO-nummer, btw) | jij |
| Hosting in de EU (server + database + opslag) | jij kiest een provider, ik kan helpen met de instellingen |
| Domeinnaam en e-mail (SMTP) | jij |
| Stripe-account (betalingen) + sleutels | jij |
| AI-sleutel (Anthropic en/of OpenAI) + live test op nep-papieren | jij maakt de sleutel, de test kan ik doen |
| Belgische jurist: regels, contracten, algemene voorwaarden, privacyverklaring | jurist |
| Verwerkersovereenkomst (GDPR) voor garages | jurist |
| Pilot met 1–2 garages (gratis, met toestemming) | jij |
| Website/verkooptekst en prijzen (nu: €49 / €99 / €149 per maand) | jij |

Zie ook `docs/PRODUCTION_CHECKLIST.md` en `docs/PILOT_ONBOARDING.md`.
