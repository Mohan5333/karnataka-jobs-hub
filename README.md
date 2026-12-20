# Karnataka Jobs Hub (ಉದ್ಯೋಗ ಕೇಂದ್ರ Jobs Hub)

A free, zero-touch automated government job portal hosted on **GitHub Pages** and automatically updated via **GitHub Actions**.

## Features
- **FreeJobAlert-style fast layout**: Live counters, colored quick-update cards, searchable notifications table, Jobs by Education grid, Admit Cards & Results dual boxes.
- **Dedicated Article Pages**: Every notification gets its own static SEO-friendly page (`jobs/<slug>.html`) with JSON-LD structured data, overview table, and official source link.
- **Zero-Touch Automation**: `.github/workflows/update-jobs.yml` runs every 6 hours via GitHub Actions, executes `scripts/update_jobs.py` to fetch public RSS feeds from `data/sources.json`, creates original structured summaries, updates `data/jobs.json`, and rebuilds `sitemap.xml`.
- **AdSense & Adsterra Ready**: All monetization settings live in `js/ads-config.js` (plus `ads.txt` and required `about.html`, `contact.html`, `privacy.html`, `disclaimer.html` pages).

## Adding Google AdSense or Adsterra Later
1. Open `js/ads-config.js`.
2. For **Google AdSense**: set `adsense.enabled = true`, enter your `ca-pub-...` ID and slot IDs, and update `ads.txt`.
3. For **Adsterra**: set `adsterra.enabled = true` and add your non-intrusive banner/native script URL and container ID. (Keep popunders/redirects off during Google AdSense review.)
4. Commit and push — GitHub Pages updates automatically.

## Live URL
`https://mohan5333.github.io/karnataka-jobs-hub/`
