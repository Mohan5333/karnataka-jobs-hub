// Karnataka Jobs Hub — Multi-Network Monetization Configuration
// Migrated directly from live https://karnatakajobshub.blogspot.com/
// NOTE: Avoid popunders/redirects to stay compliant with Google AdSense.

window.ADS_CONFIG = {
  // 1. Google AdSense (existing approved account — do NOT create a second account!)
  adsense: {
    enabled: true,
    clientId: "ca-pub-8143447955968055",
    slots: {
      headerBanner: "9136497253",   // Top Content (responsive auto)
      inArticleTop: "8816787263",   // Main Blog / In-Article Top
      inArticleMid: "5999052234",   // Below Post / In-Article Fluid
      sidebarRect: "9136497253",    // Sidebar responsive display
      footerBanner: "4122863784"    // Footer / Autorelaxed multiplex
    }
  },

  // 2. Adsterra (working HTTP 200 non-intrusive native banner only)
  // Timed-out highperformanceformat.com scripts & popunders intentionally omitted.
  adsterra: {
    enabled: true,
    nativeBannerScript: "https://pl29462383.effectivecpmnetwork.com/963921074b6ca25420ef2d3d5bbe76a8/invoke.js",
    nativeBannerContainerId: "container-963921074b6ca25420ef2d3d5bbe76a8",
    banner728x90Script: "",
    banner300x250Script: ""
  },

  // 3. Media.net (Yahoo/Bing contextual ads — optional on custom domain)
  medianet: {
    enabled: false,
    cid: "",
    crid: "",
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
    items: []
  }
};
