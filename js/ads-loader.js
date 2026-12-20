// Loads Google AdSense and/or Adsterra non-intrusive ad slots from window.ADS_CONFIG.
(function () {
  const cfg = window.ADS_CONFIG;
  if (!cfg) return;

  const slots = document.querySelectorAll('.ad-slot[data-ad-slot]');
  if (!slots.length) return;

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

      el.classList.add('ad-active');
      el.innerHTML = `
        <span class="ad-label">Advertisement</span>
        <ins class="adsbygoogle"
             style="display:block"
             data-ad-client="${cfg.adsense.clientId}"
             data-ad-slot="${slotId}"
             data-ad-format="auto"
             data-full-width-responsive="true"></ins>
      `;
      try {
        (window.adsbygoogle = window.adsbygoogle || []).push({});
      } catch (e) {
        // Ignore preview errors when offline or blocked
      }
    });
    return;
  }

  // 2. Adsterra fallback (native/banner only — no popunders)
  if (cfg.adsterra && cfg.adsterra.enabled && cfg.adsterra.nativeBannerScript) {
    slots.forEach((el) => {
      const slotName = el.getAttribute('data-ad-slot');
      if (slotName === 'inArticleMid' && cfg.adsterra.nativeBannerContainerId) {
        el.classList.add('ad-active');
        el.innerHTML = `<span class="ad-label">Sponsored</span><div id="${cfg.adsterra.nativeBannerContainerId}"></div>`;
        const s = document.createElement('script');
        s.async = true;
        s.setAttribute('data-cfasync', 'false');
        s.src = cfg.adsterra.nativeBannerScript;
        el.appendChild(s);
      }
    });
  }
})();
