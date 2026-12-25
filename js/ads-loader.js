// Multi-network ad loader for Karnataka Jobs Hub.
// Safely reads window.ADS_CONFIG and only injects networks that are enabled with real IDs.
(function () {
  const cfg = window.ADS_CONFIG;
  if (!cfg) return;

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
        el.style.display = 'none';
      }
      // Collapse empty/unfilled slot after AdSense responds so zero dark blank boxes remain
      setTimeout(() => {
        const ins = el.querySelector('ins.adsbygoogle');
        if (ins && (ins.getAttribute('data-ad-status') === 'unfilled' || ins.clientHeight === 0)) {
          el.style.display = 'none';
        }
      }, 3500);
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
        mainEl.appendChild(target);
      }
    }
    if (target && !target.classList.contains('ad-active')) {
      target.classList.add('ad-active');
      target.innerHTML = `<span class="ad-label">Sponsored</span><div id="${cfg.adsterra.nativeBannerContainerId}"></div>`;
      const s = document.createElement('script');
      s.async = true;
      s.setAttribute('data-cfasync', 'false');
      s.src = cfg.adsterra.nativeBannerScript;
      target.appendChild(s);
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

  // 6. Optional Exam-Book Affiliate Widget
  if (cfg.affiliates && cfg.affiliates.enabled && Array.isArray(cfg.affiliates.items) && cfg.affiliates.items.length) {
    const sidebar = document.querySelector('.sidebar');
    if (sidebar) {
      const box = document.createElement('div');
      box.className = 'card sidebar-card';
      const esc = (v) => String(v || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
      box.innerHTML = `
        <h3>${esc(cfg.affiliates.heading || 'Recommended Books')}</h3>
        <ul class="sidebar-links">
          ${cfg.affiliates.items.map((it) => `<li><a href="${esc(it.url)}" target="_blank" rel="noopener noreferrer sponsored">${esc(it.title)} &rarr;</a></li>`).join('')}
        </ul>
      `;
      sidebar.appendChild(box);
    }
  }
})();
