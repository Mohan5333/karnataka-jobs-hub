// Powers Karnataka Jobs Hub homepage: live stats, quick boxes, tables, and search.
(function () {
  const esc = (s) =>
    String(s ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');

  const jobHref = (job) => `jobs/${encodeURIComponent(job.slug)}.html`;

  async function init() {
    let jobs = [];
    try {
      const res = await fetch('data/jobs.json', { cache: 'no-store' });
      jobs = await res.json();
    } catch (err) {
      console.error('Failed to load jobs.json', err);
      const tbody = document.getElementById('latest-jobs-body');
      if (tbody) tbody.innerHTML = '<tr><td colspan="4" class="empty-state">Unable to load job listings right now.</td></tr>';
      return;
    }

    // Live stats counts
    const totalEl = document.getElementById('stat-total');
    const kaEl = document.getElementById('stat-ka');
    const upcomingEl = document.getElementById('stat-upcoming');
    const admitEl = document.getElementById('stat-admit');
    const resultEl = document.getElementById('stat-results');

    const isUpcoming = (j) => {
      const catLow = String(j.category || '').toLowerCase();
      if (['results', 'admit card', 'answer key', 'syllabus'].includes(catLow)) return false;
      const tLow = String(j.title || '').toLowerCase();
      if (/(notification out|notification released|released for|out for|apply online|registration open|link active|apply before|closes today|last chance|last date to apply|ends today|extended|result|merit list|score ?card|cutoff|cut off|answer key|admit card|hall ticket|call letter|city intimation|scam|protest|strike|controversy|resign|quota|bill:|proposes|rules:|finalises|highlights more than|what athletes|shortage|under scanner|minister|revises recruitment rules|paused|steps down|row:|hurdles)/.test(tLow)) return false;
      if (j.is_upcoming === true) return true;
      const hay = `${j.title || ''} ${j.vacancies || ''} ${j.last_date || ''}`.toLowerCase();
      return /(upcoming|expected|notification soon|soon\?|to be released|to be announced|shortly|approved|aims to|fast-track|may release|likely to|next month|tentative|activates|exam calendar|calendar 2027|recruitment soon)/.test(hay);
    };

    const isCentralOnly = (j) => {
      const hay = `${j.category || ''} ${j.organization || ''} ${j.title || ''}`.toLowerCase();
      if (/\b(rrb|rrc|railway|ntpc|ssc|upsc|ibps|sbi|rbi|nabard|crpf|bsf|cisf|army|navy|air force|agniveer|ntpc limited)\b/.test(hay)) return true;
      if (!hay.includes('karnataka') && /\b(telangana|jkssb|assam|wbp|west bengal|tnusrb|tamil nadu|appsc|tspsc|mpsc|bpsc|uppsc|upessc|kerala psc|rpsc|hpsc|odisha|gujarat|rajasthan|maharashtra|punjab police|bihar)\b/.test(hay)) return true;
      return false;
    };
    const kaJobs = jobs.filter((j) => !isCentralOnly(j) && (j.state === 'Karnataka' || ['KPSC', 'KEA', 'Karnataka Jobs', 'Teacher', 'Police'].includes(j.category)));
    const upcomingJobs = jobs.filter(isUpcoming);
    const admitJobs = jobs.filter((j) => {
      const hay = `${j.category || ''} ${j.title || ''}`.toLowerCase();
      return String(j.category || '').toLowerCase() === 'admit card' || /(admit card|hall ticket|call letter|city intimation)/.test(hay);
    });
    const resultJobs = jobs.filter((j) => {
      const hay = `${j.category || ''} ${j.title || ''}`.toLowerCase();
      return String(j.category || '').toLowerCase() === 'results' || /(result|merit list|selection list|score ?card|cutoff|cut off)/.test(hay);
    });

    // Real-time IST date (YYYY-MM-DD) so "Today's Updates" resets every midnight India time!
    const nowIST = new Date(new Date().toLocaleString('en-US', { timeZone: 'Asia/Kolkata' }));
    const todayIST = `${nowIST.getFullYear()}-${String(nowIST.getMonth() + 1).padStart(2, '0')}-${String(nowIST.getDate()).padStart(2, '0')}`;
    const todaysJobs = jobs.filter((j) => String(j.posted_date || '').slice(0, 10) === todayIST);

    // Lifetime total includes archived monthly posts so the total never stops climbing
    let archivedCount = 0;
    try {
      const archRes = await fetch('data/archive-index.json', { cache: 'no-store' });
      if (archRes.ok) {
        const archData = await archRes.json();
        archivedCount = (archData.months || []).reduce((sum, m) => sum + (Number(m.count) || 0), 0);
      }
    } catch (e) {}

    const isToday = (j) => String(j.posted_date || '').slice(0, 10) === todayIST;
    const todayKa = kaJobs.filter(isToday);
    const todayUpcoming = upcomingJobs.filter(isToday);
    const todayAdmit = admitJobs.filter(isToday);
    const todayResult = resultJobs.filter(isToday);

    if (totalEl) totalEl.textContent = todaysJobs.length;
    if (kaEl) kaEl.textContent = todayKa.length;
    if (upcomingEl) upcomingEl.textContent = todayUpcoming.length;
    if (admitEl) admitEl.textContent = todayAdmit.length;
    if (resultEl) resultEl.textContent = todayResult.length;

    const lifeEl = document.getElementById('stat-lifetime');
    const kaTotEl = document.getElementById('stat-ka-total');
    const upTotEl = document.getElementById('stat-upcoming-total');
    const adTotEl = document.getElementById('stat-admit-total');
    const reTotEl = document.getElementById('stat-results-total');
    if (lifeEl) lifeEl.textContent = `Total: ${jobs.length + archivedCount}`;
    if (kaTotEl) kaTotEl.textContent = `Total: ${kaJobs.length}`;
    if (upTotEl) upTotEl.textContent = `Total: ${upcomingJobs.length}`;
    if (adTotEl) adTotEl.textContent = `Total: ${admitJobs.length}`;
    if (reTotEl) reTotEl.textContent = `Total: ${resultJobs.length}`;

    // Closing Soon strip (FreeJobAlert style)
    const closingSec = document.getElementById('closing-soon-section');
    const closingGrid = document.getElementById('closing-soon-grid');
    if (closingSec && closingGrid) {
      const closingJobs = jobs.filter((j) => {
        const hay = `${j.title || ''} ${j.last_date || ''}`.toLowerCase();
        return /(tomorrow|today|last chance|closes|january|december|2027|2026)/.test(hay) &&
          !/(check official|analysis|olympic|protest|scam)/.test(hay);
      }).slice(0, 6);
      if (closingJobs.length) {
        closingSec.style.display = 'block';
        closingGrid.innerHTML = closingJobs.map((j) => `
          <a class="closing-item" href="${jobHref(j)}">
            <span class="closing-tag">⏳ ${esc(j.last_date || 'Apply Soon')}</span>
            <div class="closing-title">${esc(j.title)}</div>
          </a>
        `).join('');
      }
    }

    // Quick Highlight Boxes (FreeJobAlert style)
    const boxesEl = document.getElementById('quick-boxes');
    if (boxesEl) {
      const colors = ['bg-blue', 'bg-green', 'bg-orange', 'bg-purple', 'bg-teal', 'bg-red'];
      boxesEl.innerHTML = jobs.slice(0, 6).map((j, i) => `
        <a class="quick-box ${colors[i % colors.length]}" href="${jobHref(j)}">
          ${esc(j.title)}
          <small>${esc(j.category)} &bull; ${esc(j.posted_date)}</small>
        </a>
      `).join('');
    }

    // Latest Notifications Table
    const statTotal = document.getElementById('stat-total-jobs');
    const statKa = document.getElementById('stat-ka-jobs');
    const statCentral = document.getElementById('stat-central-jobs');
    if (statTotal) statTotal.textContent = String(jobs.length);
    if (statKa) statKa.textContent = String(jobs.filter((j) => (j.state || '').toLowerCase() === 'karnataka').length);
    if (statCentral) statCentral.textContent = String(jobs.filter((j) => (j.state || '').toLowerCase() !== 'karnataka').length);

    const renderTable = (list) => {
      const tbody = document.getElementById('latest-jobs-body');
      if (!tbody) return;
      if (!list.length) {
        tbody.innerHTML = '<tr><td colspan="6" class="empty-state">No matching notifications found.</td></tr>';
        return;
      }
      tbody.innerHTML = list.slice(0, 20).map((j) => `
        <tr>
          <td style="white-space:nowrap;font-size:0.8rem;color:#475569;">${esc(j.posted_date)}</td>
          <td>
            <div style="font-weight:600;color:#0f172a;font-size:0.84rem;">${esc(j.organization)}</div>
            <div style="font-size:0.74rem;color:#64748b;">${esc(j.category)}</div>
          </td>
          <td>
            <div class="job-row-flex">
              <a href="${jobHref(j)}"><img class="job-thumb" src="images/${encodeURIComponent(j.slug)}.svg" alt="" loading="lazy" /></a>
              <div>
                <a class="job-link" href="${jobHref(j)}">${esc(j.title)}</a>
                ${j.is_new ? '<span class="badge-new">New</span>' : ''}
                ${isUpcoming(j) ? '<span class="badge badge-upcoming">Upcoming</span>' : ''}
                <div style="font-size:0.76rem;color:#0b4f8c;font-weight:600;">${esc(j.vacancies || 'Check Notification')}</div>
              </div>
            </div>
          </td>
          <td style="font-size:0.82rem;">${esc(j.education)}</td>
          <td style="white-space:nowrap;"><strong>${esc(j.last_date)}</strong></td>
          <td style="white-space:nowrap;">
            <a class="pill" style="padding:4px 8px;font-size:0.74rem;background:#0b4f8c;color:#fff;border-color:#0b4f8c;display:inline-block;" href="${jobHref(j)}">Get Details &rarr;</a>
            ${j.notification_pdf_url && String(j.notification_pdf_url).toLowerCase().includes('.pdf') ? `<div style="margin-top:4px;"><a style="font-size:0.72rem;color:#dc2626;font-weight:700;" href="${esc(j.notification_pdf_url)}" target="_blank" rel="noopener noreferrer">Official PDF</a></div>` : ''}
          </td>
        </tr>
      `).join('');
    };

    renderTable(jobs);

    // Admit Card & Results dual boxes
    const renderCompact = (id, list, emptyMsg) => {
      const el = document.getElementById(id);
      if (!el) return;
      if (!list.length) {
        el.innerHTML = `<li class="empty-state">${esc(emptyMsg)}</li>`;
        return;
      }
      el.innerHTML = list.slice(0, 6).map((j) => `
        <li>
          <a href="${jobHref(j)}"><strong>${esc(j.title)}</strong></a>
          <span class="meta">${esc(j.organization)} &bull; ${esc(j.posted_date)}</span>
        </li>
      `).join('');
    };

    const answerKeyJobs = jobs.filter((j) => {
      const hay = `${j.category || ''} ${j.title || ''}`.toLowerCase();
      return String(j.category || '').toLowerCase() === 'answer key' || /(answer key|key answer|response sheet)/.test(hay);
    });
    const syllabusJobs = jobs.filter((j) => {
      const hay = `${j.category || ''} ${j.title || ''}`.toLowerCase();
      return String(j.category || '').toLowerCase() === 'syllabus' || /(syllabus|exam pattern)/.test(hay);
    });

    renderCompact('upcoming-jobs-list', upcomingJobs, 'Check back soon for Upcoming Karnataka Job Notifications.');
    renderCompact('admit-card-list', admitJobs, 'Check back soon for new Admit Cards.');
    renderCompact('results-list', resultJobs, 'Check back soon for new Exam Results.');
    renderCompact('answer-key-list', answerKeyJobs, 'Official Answer Keys will appear here as soon as released.');
    renderCompact('syllabus-list', syllabusJobs, 'Check Exam Strategy & Study Guides under Current Affairs.');

    // Search form handling
    const form = document.getElementById('search-form');
    const input = document.getElementById('search-input');
    if (form && input) {
      form.addEventListener('submit', (e) => {
        e.preventDefault();
        const q = input.value.trim();
        if (!q) {
          renderTable(jobs);
          return;
        }
        window.location.href = `category.html?q=${encodeURIComponent(q)}`;
      });

      // Live filter preview while typing
      input.addEventListener('input', () => {
        const q = input.value.trim().toLowerCase();
        if (!q) {
          renderTable(jobs);
          return;
        }
        const filtered = jobs.filter((j) =>
          [j.title, j.organization, j.category, j.education, j.state].some((f) =>
            String(f || '').toLowerCase().includes(q)
          )
        );
        renderTable(filtered);
      });
    }

    // Updated timestamp
    const updEl = document.getElementById('last-updated');
    if (updEl && jobs.length) {
      updEl.textContent = `Last updated: ${jobs[0].posted_date}`;
    }
  }

  init();
  // Auto-refresh live IST daily counts & job listings every 60 seconds
  setInterval(init, 60 * 1000);
})();
