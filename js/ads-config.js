// Karnataka Jobs Hub — Multi-Network Monetization Configuration
// ===============================================================
// Paste your OWN Publisher IDs / Zone scripts below after approval.
// Keep enabled: false until you add your real ID so the site stays clean and fast.
// NOTE: Avoid popunders/redirects while applying for Google AdSense review.

window.ADS_CONFIG = {
  // 1. Google AdSense (primary network)
  adsense: {
    enabled: true,
    clientId: "ca-pub-8143447955968055", // Carried over from karnatakajobshub.blogspot.com
    slots: {
      headerBanner: "",
      inArticleTop: "",
      inArticleMid: "",
      sidebarRect: "",
      footerBanner: ""
    }
  },

  // 2. Adsterra (non-intrusive banner / native bar only)
  adsterra: {
    enabled: false,
    nativeBannerScript: "",
    nativeBannerContainerId: "",
    banner728x90Script: "",
    banner300x250Script: ""
  },

  // 3. Media.net (Yahoo/Bing contextual ads — best on custom domain)
  medianet: {
    enabled: false,
    cid: "",      // Your Media.net Customer ID
    crid: "",     // Ad unit crid
    size: "300x250"
  },

  // 4. Monetag (non-intrusive vignette / in-page banner)
  monetag: {
    enabled: false,
    scriptUrl: "",
    zoneId: ""
  },

  // 5. Ezoic (enable after connecting custom domain & DNS)
  ezoic: {
    enabled: false,
    scriptUrl: ""
  },

  // 6. Optional Exam-Book Affiliate Box (Amazon / Flipkart affiliate links)
  affiliates: {
    enabled: false,
    heading: "Recommended Study Books (KPSC / KEA / RRB / PSI)",
    items: [
      // { title: "KPSC FDA / SDA Guide", url: "https://your-affiliate-link" }
    ]
  }
};
