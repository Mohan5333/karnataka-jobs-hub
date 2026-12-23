// Powers category.html: filters data/jobs.json by ?cat=, ?edu=, ?state=, or ?q=
(function () {
  const esc = (s) =>
    String(s ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');

  const params = new URLSearchParams(window.location.search);
  const cat = (params.get('cat') || '').trim();
  const edu = (params.get('edu') || '').trim();
  const state = (params.get('state') || '').trim();
  const q = (params.get('q') || '').trim();

  async function init() {
    const titleEl = document.getElementById('category-title');
    const subEl = document.getElementById('category-subtitle');
    const tbody = document.getElementById('category-jobs-body');

    let heading = 'All Government Jobs & Updates';
    if (cat) heading = `${cat} Notifications`;
    else if (edu) heading = `${edu} Qualified Jobs`;
    else if (state) heading = `${state} Govt Jobs`;
    else if (q) heading = `Search Results for "${q}"`;

    if (titleEl) titleEl.textContent = heading;
    document.title = `${heading} | Karnataka Jobs Hub`;

    let jobs = [];
    try {
      const res = await fetch('data/jobs.json', { cache: 'no-store' });
      jobs = await res.json();
    } catch (e) {
      if (tbody) tbody.innerHTML = '<tr><td colspan="4" class="empty-state">Unable to load job listings.</td></tr>';
      return;
    }

    const isUpcoming = (j) => {
      if (j.is_upcoming === true) return true;
      if (String(j.category || '').toLowerCase() === 'upcoming jobs') return true;
      const hay = `${j.title || ''} ${j.vacancies || ''} ${j.last_date || ''} ${j.summary || ''}`.toLowerCase();
      return /(upcoming|expected soon|notification soon|tentative|shortly)/.test(hay);
    };

    const filtered = jobs.filter((j) => {
      if (cat && cat.toLowerCase() !== 'all') {
        const cLow = cat.toLowerCase();
        const catStr = String(j.category || '').toLowerCase();
        const hay = `${j.title || ''} ${j.organization || ''} ${j.category || ''} ${j.source || ''}`.toLowerCase();
        if (cLow === 'upcoming jobs' || cLow === 'upcoming') {
          if (!isUpcoming(j)) return false;
        } else if (cLow === 'karnataka jobs') {
          if (j.state !== 'Karnataka' && !['KPSC', 'KEA', 'Teacher', 'Police', 'Upcoming Jobs'].includes(j.category)) return false;
        } else if (cLow === 'kea') {
          if (!(catStr === 'kea' || /\b(kea|kset|pgcet|kcet|karnataka examinations authority)\b/.test(hay))) return false;
        } else if (cLow === 'kpsc') {
          if (!(catStr === 'kpsc' || /\b(kpsc|karnataka public service commission)\b/.test(hay))) return false;
        } else if (cLow === 'central board' || cLow === 'central jobs') {
          if (!(catStr === 'central jobs' || catStr === 'central board' || j.state === 'All India' || /\b(ssc|upsc|drdo|isro|central)\b/.test(hay))) return false;
        } else if (!catStr.includes(cLow)) {
          return false;
        }
      }
      if (edu && !String(j.education || '').toLowerCase().includes(edu.toLowerCase())) return false;
      if (state && !String(j.state || '').toLowerCase().includes(state.toLowerCase())) return false;
      if (q) {
        const ql = q.toLowerCase();
        const hay = `${j.title} ${j.organization} ${j.category} ${j.education} ${j.state} ${j.summary}`.toLowerCase();
        if (!hay.includes(ql)) return false;
      }
      return true;
    });

    if (subEl) subEl.textContent = `Showing ${filtered.length} notification(s)`;

    if (!tbody) return;
    if (!filtered.length) {
      tbody.innerHTML = '<tr><td colspan="4" class="empty-state">No notifications matched this filter. <a href="index.html">View all jobs &rarr;</a></td></tr>';
      return;
    }

    tbody.innerHTML = filtered.map((j) => `
      <tr>
        <td>
          <div class="job-row-flex">
            <a href="jobs/${encodeURIComponent(j.slug)}.html"><img class="job-thumb" src="images/${encodeURIComponent(j.slug)}.svg" alt="" loading="lazy" /></a>
            <div>
              <a class="job-link" href="jobs/${encodeURIComponent(j.slug)}.html">${esc(j.title)}</a>
              ${j.is_new ? '<span class="badge-new">New</span>' : ''}
              ${isUpcoming(j) ? '<span class="badge badge-upcoming">Upcoming</span>' : ''}
              <div style="font-size:0.78rem;color:#526071;">${esc(j.organization)}</div>
            </div>
          </div>
        </td>
        <td>${esc(j.category)}</td>
        <td>${esc(j.education)}</td>
        <td>
          <strong>${esc(j.last_date)}</strong>
          <div style="font-size:0.76rem;color:#64748b;">Posted: ${esc(j.posted_date)}</div>
        </td>
      </tr>
    `).join('');
  }

  init();
})();
