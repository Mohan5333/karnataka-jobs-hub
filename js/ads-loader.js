// Multi-network ad loader for Karnataka Jobs Hub.
// Safely reads window.ADS_CONFIG and only displays ad slots when real ad creative renders.
// Unfilled or blocked slots stay completely collapsed (no empty boxes or stray labels).
(function () {
  const cfg = window.ADS_CONFIG;
  if (!cfg) return;

  function hasVisibleCreative(el) {
    const ins = el.querySelector('ins.adsbygoogle');
    if (ins) {
      const status = ins.getAttribute('data-ad-status');
      if (status === 'unfilled') return 'unfilled';
      if (status === 'filled' && ins.offsetHeight > 20) return 'filled';
    }
    const nodes = el.querySelectorAll('iframe, img, a > img, div[id^="container-"] > *');
    for (let i = 0; i < nodes.length; i++) {
      const n = nodes[i];
      if (n.tagName === 'SCRIPT' || n.tagName === 'STYLE') continue;
      if (n.offsetHeight >= 24 && n.offsetWidth >= 24) return 'filled';
    }
    return 'pending';
  }

  function watchSlot(el, timeoutMs) {
    const update = () => {
      const state = hasVisibleCreative(el);
      if (state === 'filled') {
        el.classList.add('ad-filled');
        el.classList.remove('ad-unfilled');
        return true;
      }
      if (state === 'unfilled') {
        el.classList.remove('ad-filled');
        el.classList.add('ad-unfilled');
        return true;
      }
      return false;
    };

    if (update()) return;

    const observer = new MutationObserver(() => {
      if (update()) {
        observer.disconnect();
        clearInterval(poller);
        clearTimeout(timer);
      }
    });
    observer.observe(el, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ['data-ad-status', 'style', 'height']
    });

    const poller = setInterval(() => {
      if (update()) {
        observer.disconnect();
        clearInterval(poller);
        clearTimeout(timer);
      }
    }, 500);

    const timer = setTimeout(() => {
      observer.disconnect();
      clearInterval(poller);
      if (hasVisibleCreative(el) !== 'filled') {
        el.classList.remove('ad-filled');
        el.classList.add('ad-unfilled');
      }
    }, timeoutMs);
  }

  const slots = document.querySelectorAll('.ad-slot[data-ad-slot]');

  // 1. Google AdSense
  if (cfg.adsense && cfg.adsense.enabled && cfg.adsense.clientId) {
    const script = document.createElement('script');
    script.async = true;
    script.src = `https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=${encodeURIComponent(cfg.adsense.clientId)}`;
    script.crossOrigin = 'anonymous';
    document.head.appendChild(script);

    slots.forEach((el) => {
      const slotName = el.getAttribute('data-ad-slot');
      const slotId = cfg.adsense.slots && cfg.adsense.slots[slotName];
      if (!slotId) return;
      const isMultiplex = slotName === 'footerBanner';
      const isInArticle = slotName === 'inArticleMid';
      const formatAttrs = isMultiplex
        ? 'data-ad-format="autorelaxed"'
        : isInArticle
          ? 'data-ad-layout="in-article" data-ad-format="fluid"'
          : 'data-ad-format="auto" data-full-width-responsive="true"';
      el.classList.add('ad-active');
      el.innerHTML = `
        <span class="ad-label">Advertisement</span>
        <ins class="adsbygoogle"
             style="display:block;max-width:100%;overflow:hidden${isInArticle ? ';text-align:center;' : ''}"
             data-ad-client="${cfg.adsense.clientId}"
             data-ad-slot="${slotId}"
             ${formatAttrs}></ins>
      `;
      try {
        (window.adsbygoogle = window.adsbygoogle || []).push({});
      } catch (e) {
        el.classList.add('ad-unfilled');
        return;
      }
      watchSlot(el, 6000);
    });
  }

  // 2. Adsterra (non-intrusive native banner only, separate container so it doesn't collide with AdSense)
  if (cfg.adsterra && cfg.adsterra.enabled && cfg.adsterra.nativeBannerScript && cfg.adsterra.nativeBannerContainerId) {
    let target = document.querySelector('.ad-slot[data-ad-slot="inArticleMid"]');
    if (!target || target.classList.contains('ad-active')) {
      const mainEl = document.querySelector('main');
      if (mainEl) {
        target = document.createElement('div');
        target.className = 'ad-slot';
        target.setAttribute('data-ad-slot', 'adsterraNative');
        const footerSlot = mainEl.querySelector('.ad-slot[data-ad-slot="footerBanner"]');
        if (footerSlot && footerSlot.parentNode === mainEl) {
          mainEl.insertBefore(target, footerSlot);
        } else {
          mainEl.appendChild(target);
        }
      }
    }
    if (target && !target.classList.contains('ad-active')) {
      target.classList.add('ad-active');
      target.innerHTML = `<span class="ad-label">Sponsored</span><div id="${cfg.adsterra.nativeBannerContainerId}"></div>`;
      // Defer third-party native ad script slightly so core content & tabs load instantly
      setTimeout(() => {
        const s = document.createElement('script');
        s.async = true;
        s.setAttribute('data-cfasync', 'false');
        s.src = cfg.adsterra.nativeBannerScript;
        s.onerror = () => {
          target.classList.remove('ad-filled');
          target.classList.add('ad-unfilled');
        };
        target.appendChild(s);
        watchSlot(target, 8000);
      }, 900);
    }
  }

  // 3. Media.net contextual ad
  if (cfg.medianet && cfg.medianet.enabled && cfg.medianet.cid && cfg.medianet.crid) {
    const target = document.querySelector('.ad-slot[data-ad-slot="sidebarRect"]');
    if (target && !target.classList.contains('ad-active')) {
      target.classList.add('ad-active');
      const divId = `medianet-${cfg.medianet.crid}`;
      target.innerHTML = `<span class="ad-label">Advertisement</span><div id="${divId}"></div>`;
      window._mNHandle = window._mNHandle || {};
      window._mNHandle.queue = window._mNHandle.queue || [];
      window.medianet_width = (cfg.medianet.size || '300x250').split('x')[0];
      window.medianet_height = (cfg.medianet.size || '300x250').split('x')[1];
      window.medianet_crid = cfg.medianet.crid;
      const s = document.createElement('script');
      s.async = true;
      s.src = `https://contextual.media.net/dmedianet.js?cid=${encodeURIComponent(cfg.medianet.cid)}`;
      document.head.appendChild(s);
      watchSlot(target, 6000);
    }
  }

  // 4. Monetag (non-intrusive script tag)
  if (cfg.monetag && cfg.monetag.enabled && cfg.monetag.scriptUrl) {
    const s = document.createElement('script');
    s.async = true;
    s.setAttribute('data-cfasync', 'false');
    if (cfg.monetag.zoneId) s.setAttribute('data-zone', cfg.monetag.zoneId);
    s.src = cfg.monetag.scriptUrl;
    document.head.appendChild(s);
  }

  // 5. Ezoic
  if (cfg.ezoic && cfg.ezoic.enabled && cfg.ezoic.scriptUrl) {
    const s = document.createElement('script');
    s.async = true;
    s.src = cfg.ezoic.scriptUrl;
    document.head.appendChild(s);
  }

  // 6. Automatic Category-Matched Study-Books Affiliate Widget (activates when enabled + tag/items provided)
  if (cfg.affiliates && cfg.affiliates.enabled) {
    const sidebar = document.querySelector('.sidebar');
    const esc = (v) => String(v || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
    const tag = String(cfg.affiliates.amazonTag || '').trim();
    const pageText = `${document.title} ${location.search}`.toLowerCase();
    let list = Array.isArray(cfg.affiliates.items) && cfg.affiliates.items.length ? cfg.affiliates.items.slice() : [];

    if (!list.length && cfg.affiliates.byCategory && tag) {
      const map = cfg.affiliates.byCategory;
      const key =
        /kpsc|fda|sda|kas/.test(pageText) ? 'KPSC' :
        /kea|kset/.test(pageText) ? 'KEA' :
        /police|ksp|psi|constable/.test(pageText) ? 'Police' :
        /railway|rrb|rrc|ssc/.test(pageText) ? 'Railway' :
        /bank|ibps|sbi|rbi/.test(pageText) ? 'Bank' :
        'default';
      const chosen = map[key] || map.default || [];
      list = chosen.map((it) => ({
        title: it.title,
        url: `https://www.amazon.in/s?k=${encodeURIComponent(it.query)}&tag=${encodeURIComponent(tag)}`
      }));
    }

    if (sidebar && list.length) {
      const box = document.createElement('div');
      box.className = 'card sidebar-card';
      box.style.borderLeft = '4px solid #f59e0b';
      box.innerHTML = `
        <h3>${esc(cfg.affiliates.heading || 'Recommended Study Books')}</h3>
        <div style="display:flex;flex-direction:column;gap:8px;">
          ${list.map((it) => `
            <div style="background:#fffbeb;border:1px solid #fde68a;border-radius:6px;padding:8px 10px;">
              <div style="font-size:0.84rem;font-weight:600;color:#1e293b;margin-bottom:6px;">${esc(it.title)}</div>
              <a href="${esc(it.url)}" target="_blank" rel="noopener noreferrer sponsored nofollow" style="display:inline-block;background:#f59e0b;color:#111827;font-size:0.80rem;font-weight:700;padding:6px 14px;border-radius:5px;text-decoration:none;">Click Here &rarr;</a>
            </div>
          `).join('')}
        </div>
        <p style="font-size:0.70rem;color:#64748b;margin:8px 0 0;">As an Amazon Associate, we may earn from qualifying purchases.</p>
      `;
      // Place prominently near top of sidebar (after the ad slot if present) so visitors see the button immediately!
      const firstCard = sidebar.querySelector('.sidebar-card');
      if (firstCard) {
        sidebar.insertBefore(box, firstCard);
      } else {
        sidebar.prepend(box);
      }
    }
  }
})();
