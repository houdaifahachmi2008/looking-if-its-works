# Synthetic dossier datasets

**Everything in this folder is fictional.** Every page carries the watermark
"SYNTHETIC TEST DOCUMENT – NOT VALID FOR OFFICIAL USE". Never upload these files to a production system.
`scripts/run_synthetic_e2e.py` refuses any host other than localhost.

| Path | Content |
|---|---|
| `Dxx_<scenario>/` | D-set: 20 dossiers with 27 deliberate errors (`generate.py`) |
| `holdout/Hxx_<scenario>/` | Holdout set: 20 dossiers with 24 errors, with other wording and formats (`generate_holdout.py`) |
| `expected_results/`, `holdout/expected_results/` | One JSON per dossier: correct vehicle data, every deliberate error (document, expected finding, severity, confirmed/possible/unverifiable) and the values each document prints. **Never edit these to make the application pass.** |
| `results/<run>/` | Raw API responses, downloaded PDF reports, and `comparison.json`/`comparison.md` per run |
| `*_ORIGINAL_reference.pdf` | Legible original of a degraded scan. Kept for reference only; it is not uploaded. |

The expected results assume that "today" is **2026-12-17**: inspection validity and Car-Pass age depend on it.

Full results and method: [docs/SYNTHETIC_TEST_REPORT.md](../../../docs/SYNTHETIC_TEST_REPORT.md).
