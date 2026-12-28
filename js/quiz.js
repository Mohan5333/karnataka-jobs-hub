// Interactive quiz & mock test engine for Karnataka Jobs Hub.
// Supports bilingual EN/KN questions, optional countdown timer, instant review, and retry.
(function () {
  const esc = (s) =>
    String(s ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');

  function formatTime(sec) {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  }

  function shuffleQuiz(quizObj) {
    const qs = quizObj.questions.map((q) => {
      const idxs = q.options.map((_, i) => i);
      for (let i = idxs.length - 1; i > 0; i -= 1) {
        const j = Math.floor(Math.random() * (i + 1));
        [idxs[i], idxs[j]] = [idxs[j], idxs[i]];
      }
      return {
        ...q,
        options: idxs.map((i) => q.options[i]),
        answer: idxs.indexOf(q.answer),
      };
    });
    for (let i = qs.length - 1; i > 0; i -= 1) {
      const j = Math.floor(Math.random() * (i + 1));
      [qs[i], qs[j]] = [qs[j], qs[i]];
    }
    quizObj.questions = qs;
  }

  function renderQuizRunner(container, quizObj) {
    let idx = 0;
    let answers = new Array(quizObj.questions.length).fill(null);
    let submitted = false;
    let remaining = Math.max(60, (quizObj.duration_minutes || 10) * 60);
    let timerId = null;

    const stopTimer = () => {
      if (timerId) {
        clearInterval(timerId);
        timerId = null;
      }
    };

    const startTimer = () => {
      stopTimer();
      timerId = setInterval(() => {
        if (submitted) {
          stopTimer();
          return;
        }
        remaining -= 1;
        const el = container.querySelector('.quiz-timer');
        if (el) el.textContent = formatTime(Math.max(0, remaining));
        if (remaining <= 0) {
          submitted = true;
          stopTimer();
          draw();
        }
      }, 1000);
    };

    const draw = () => {
      const total = quizObj.questions.length;
      if (submitted) {
        let correct = 0;
        let attempted = 0;
        quizObj.questions.forEach((q, i) => {
          if (answers[i] !== null) attempted += 1;
          if (answers[i] === q.answer) correct += 1;
        });
        const pct = total ? Math.round((correct / total) * 100) : 0;
        const reviewHtml = quizObj.questions
          .map((q, i) => {
            const userAns = answers[i];
            const isOk = userAns === q.answer;
            const statusClass = isOk ? 'quiz-review-ok' : 'quiz-review-bad';
            const yourTxt = userAns === null ? 'Not answered' : q.options[userAns];
            return `
              <div class="quiz-review-item ${statusClass}">
                <div><strong>Q${i + 1}.</strong> ${esc(q.q)}</div>
                ${q.q_kn ? `<div class="quiz-kn">${esc(q.q_kn)}</div>` : ''}
                <div class="quiz-meta-line">
                  Your answer: <strong>${esc(yourTxt)}</strong> &bull;
                  Correct: <strong>${esc(q.options[q.answer])}</strong>
                </div>
                ${q.explanation ? `<p class="quiz-exp"><strong>Explanation:</strong> ${esc(q.explanation)}</p>` : ''}
              </div>
            `;
          })
          .join('');

        container.innerHTML = `
          <div class="quiz-summary">
            <h3>Result Summary</h3>
            <div class="quiz-score-grid">
              <div class="quiz-stat"><strong>${correct} / ${total}</strong><span>Score</span></div>
              <div class="quiz-stat"><strong>${pct}%</strong><span>Accuracy</span></div>
              <div class="quiz-stat"><strong>${attempted} / ${total}</strong><span>Attempted</span></div>
            </div>
            <div class="cta-buttons" style="justify-content:center;gap:10px;flex-wrap:wrap;margin-top:10px;">
              <button type="button" class="btn btn-primary" data-action="shuffle-retry">🔀 Shuffle &amp; New Order / ಹೊಸ ಕ್ರಮದಲ್ಲಿ ಪ್ರಯತ್ನಿಸಿ</button>
              <button type="button" class="btn btn-secondary" data-action="retry">↻ Retry Same / ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ</button>
              <a class="btn btn-secondary" href="/mock-tests">More Mock Tests &rarr;</a>
            </div>
          </div>
          <div class="quiz-review-list">${reviewHtml}</div>
        `;
        const resetRun = (doShuffle) => {
          if (doShuffle) shuffleQuiz(quizObj);
          idx = 0;
          answers = new Array(quizObj.questions.length).fill(null);
          submitted = false;
          remaining = Math.max(60, (quizObj.duration_minutes || 10) * 60);
          draw();
          startTimer();
        };
        container.querySelector('[data-action="shuffle-retry"]')?.addEventListener('click', () => resetRun(true));
        container.querySelector('[data-action="retry"]')?.addEventListener('click', () => resetRun(false));
        return;
      }

      const q = quizObj.questions[idx];
      const pct = Math.round(((idx + 1) / total) * 100);
      const optsHtml = q.options
        .map((opt, oi) => {
          const checked = answers[idx] === oi ? 'checked' : '';
          const activeClass = answers[idx] === oi ? 'is-selected' : '';
          return `
            <label class="quiz-option ${activeClass}">
              <input type="radio" name="quiz-opt" value="${oi}" ${checked} />
              <span><strong>${String.fromCharCode(65 + oi)}.</strong> ${esc(opt)}</span>
            </label>
          `;
        })
        .join('');

      container.innerHTML = `
        <div class="quiz-topbar">
          <span>Question <strong>${idx + 1}</strong> of <strong>${total}</strong></span>
          <span class="quiz-timer-badge">Time Left: <strong class="quiz-timer">${formatTime(remaining)}</strong></span>
        </div>
        <div class="quiz-progress"><div class="quiz-progress-bar" style="width:${pct}%"></div></div>
        <div class="quiz-question-box">
          <p class="quiz-q">${esc(q.q)}</p>
          ${q.q_kn ? `<p class="quiz-kn">${esc(q.q_kn)}</p>` : ''}
        </div>
        <div class="quiz-options">${optsHtml}</div>
        <div class="quiz-actions">
          <button type="button" class="btn btn-secondary" data-action="prev" ${idx === 0 ? 'disabled' : ''}>&larr; Previous</button>
          ${
            idx < total - 1
              ? '<button type="button" class="btn btn-primary" data-action="next">Next &rarr;</button>'
              : '<button type="button" class="btn btn-primary" data-action="submit">Submit &amp; Check Score</button>'
          }
          <button type="button" class="btn btn-secondary" data-action="submit-now">Finish Now</button>
        </div>
      `;

      container.querySelectorAll('input[name="quiz-opt"]').forEach((inp) => {
        inp.addEventListener('change', () => {
          answers[idx] = Number(inp.value);
          container.querySelectorAll('.quiz-option').forEach((lbl) => lbl.classList.remove('is-selected'));
          inp.closest('.quiz-option')?.classList.add('is-selected');
        });
      });
      container.querySelector('[data-action="prev"]')?.addEventListener('click', () => {
        if (idx > 0) {
          idx -= 1;
          draw();
        }
      });
      container.querySelector('[data-action="next"]')?.addEventListener('click', () => {
        if (idx < total - 1) {
          idx += 1;
          draw();
        }
      });
      const finish = () => {
        submitted = true;
        stopTimer();
        draw();
      };
      container.querySelector('[data-action="submit"]')?.addEventListener('click', finish);
      container.querySelector('[data-action="submit-now"]')?.addEventListener('click', finish);
    };

    draw();
    startTimer();
  }

  window.KJHQuiz = { renderQuizRunner, esc };
})();
