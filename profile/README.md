# Profile SVG Card Engine

Automated SVG profile card generator powering [abdulsamiuthwal-eng](https://github.com/abdulsamiuthwal-eng).

## Architecture

- [`render.py`](render.py) — Queries live GitHub GraphQL stats, contribution calendar, Credly digital badges, and GitHub Achievements, then outputs standalone animated SVG cards to `cards/`.
- [`icons.json`](icons.json) — Embedded SVG path registry for stack, social, and tool badges.
- [`logos/`](logos/) — Pre-cropped official organization icon badges embedded as data URIs inside the internships card.
- [`fonts/`](fonts/) — Local WOFF fonts subsetted via `fontTools` at render time so typography works cleanly inside GitHub's Camo `<img>` sandbox.
- [`../.github/workflows/profile-cards.yml`](../.github/workflows/profile-cards.yml) — Daily scheduled rebuild (`01:17 UTC` / `06:17 PKT`) and push trigger on `profile/**`.

## Local Usage

```bash
# Live render (uses GITHUB_TOKEN / GH_TOKEN)
python profile/render.py

# Static final-frame preview
STATIC=1 python profile/render.py
```
