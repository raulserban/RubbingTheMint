# Rubbing the Mint | Românisme

Postări automate pentru `@rubbing.the.mint`: o **expresie** la 08:00 și o **amintire** la 20:00 (ora României), 1–31 decembrie 2026.

- `schedule.json` – 62 de postări (id, data, ora, imagine, caption)
- `posted.json` – jurnalul postărilor publicate (actualizat automat)
- `publish.py` – publică postarea scadentă (niciodată mai devreme, poate fi întârziată; minim 90 min între postări)
- `.github/workflows/publish.yml` – rulează la ~30 min; manual: *Actions → Run workflow* (`dry_run` implicit true)

Secret necesar: `IG_TOKEN`.
