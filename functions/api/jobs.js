// Cloudflare Pages Function: GET /api/jobs?cat=&q=&edu=&page=1&limit=30
// Reads from D1 binding `env.DB` with edge caching to preserve the 5M rows/day Free Tier.
export async function onRequestGet(context) {
  const { request, env } = context;
  if (!env || !env.DB) {
    return new Response(
      JSON.stringify({ error: "D1 binding DB is not configured yet." }),
      { status: 503, headers: { "Content-Type": "application/json; charset=utf-8" } }
    );
  }

  const url = new URL(request.url);
  const cat = (url.searchParams.get("cat") || "").trim();
  const edu = (url.searchParams.get("edu") || "").trim();
  const q = (url.searchParams.get("q") || "").trim();
  const slug = (url.searchParams.get("slug") || "").trim();
  const page = Math.max(1, parseInt(url.searchParams.get("page") || "1", 10) || 1);
  const limit = Math.min(100, Math.max(1, parseInt(url.searchParams.get("limit") || "30", 10) || 30));
  const offset = (page - 1) * limit;

  const headers = {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "public, max-age=180, s-maxage=300",
  };

  try {
    if (slug) {
      const row = await env.DB.prepare("SELECT * FROM jobs WHERE slug = ? LIMIT 1").bind(slug).first();
      if (!row) {
        return new Response(JSON.stringify({ error: "Not found" }), { status: 404, headers });
      }
      return new Response(JSON.stringify(row), { status: 200, headers });
    }

    const where = [];
    const binds = [];
    if (cat && cat.toLowerCase() !== "all") {
      if (cat.toLowerCase() === "upcoming jobs") {
        where.push("(is_upcoming = 1 OR LOWER(category) = 'upcoming jobs')");
      } else {
        where.push("LOWER(category) = LOWER(?)");
        binds.push(cat);
      }
    }
    if (edu) {
      where.push("LOWER(education) LIKE LOWER(?)");
      binds.push(`%${edu}%`);
    }
    if (q) {
      where.push("(LOWER(title) LIKE LOWER(?) OR LOWER(organization) LIKE LOWER(?) OR LOWER(category) LIKE LOWER(?))");
      binds.push(`%${q}%`, `%${q}%`, `%${q}%`);
    }

    const whereSql = where.length ? `WHERE ${where.join(" AND ")}` : "";
    const stmt = env.DB.prepare(
      `SELECT slug, title, organization, category, state, education, vacancies, posted_date, last_date, summary, official_url, notification_pdf_url, apply_url, is_new, is_upcoming
       FROM jobs ${whereSql} ORDER BY posted_date DESC LIMIT ? OFFSET ?`
    ).bind(...binds, limit, offset);
    const { results } = await stmt.all();

    return new Response(JSON.stringify({ page, limit, count: results.length, jobs: results }), {
      status: 200,
      headers,
    });
  } catch (err) {
    return new Response(JSON.stringify({ error: String(err?.message || err) }), {
      status: 500,
      headers: { "Content-Type": "application/json; charset=utf-8" },
    });
  }
}
