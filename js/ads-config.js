// Karnataka Jobs Hub — Monetization Configuration
// =================================================
// Paste your OWN Google AdSense and/or Adsterra codes below once approved.
// While disabled (empty strings), clean non-intrusive placeholder boxes
// are hidden automatically so visitors see a fast, clean website.

window.ADS_CONFIG = {
  // 1. Google AdSense (preferred for primary approval)
  adsense: {
    enabled: true,
    clientId: "ca-pub-8143447955968055", // Carried over from karnatakajobshub.blogspot.com
    slots: {
      headerBanner: "",   // Optional: paste specific Responsive Display Ad unit ID
      inArticleTop: "",   // Optional: paste In-article ad unit ID
      inArticleMid: "",   // Optional: paste In-article mid ad unit ID
      sidebarRect: "",    // Optional: paste 300x250 sidebar ad unit ID
      footerBanner: ""    // Optional: paste Footer responsive banner unit ID
    }
  },

  // 2. Adsterra (non-intrusive banner / native bar slots only)
  // NOTE: Keep aggressive popunders/redirects OFF during Google AdSense review.
  adsterra: {
    enabled: false, // Set to true after adding your Adsterra banner/native keys
    nativeBannerScript: "", // Paste Adsterra Native Banner invoke.js URL
    nativeBannerContainerId: "", // Container ID provided by Adsterra
    banner728x90Script: "", // Optional 728x90 desktop banner invoke script URL
    banner300x250Script: "" // Optional 300x250 sidebar banner invoke script URL
  }
};
