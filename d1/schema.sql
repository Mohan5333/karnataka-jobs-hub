-- Cloudflare D1 SQLite schema for Karnataka Jobs Hub (scales to 200K–400K+ posts per 500 MB DB)
CREATE TABLE IF NOT EXISTS jobs (
  slug TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  organization TEXT DEFAULT '',
  category TEXT DEFAULT 'Karnataka Jobs',
  state TEXT DEFAULT 'Karnataka',
  education TEXT DEFAULT 'Check Notification',
  vacancies TEXT DEFAULT 'Check Notification',
  posted_date TEXT NOT NULL,
  last_date TEXT DEFAULT 'Check Official Notice',
  summary TEXT DEFAULT '',
  official_url TEXT DEFAULT '',
  notification_pdf_url TEXT DEFAULT '',
  apply_url TEXT DEFAULT '',
  source_article_url TEXT DEFAULT '',
  source TEXT DEFAULT '',
  is_new INTEGER DEFAULT 0,
  is_upcoming INTEGER DEFAULT 0,
  raw_json TEXT
);

CREATE INDEX IF NOT EXISTS idx_jobs_posted_date ON jobs (posted_date DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_category_date ON jobs (category, posted_date DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_state_date ON jobs (state, posted_date DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_upcoming_date ON jobs (is_upcoming, posted_date DESC);
