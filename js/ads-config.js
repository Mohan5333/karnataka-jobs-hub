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

  // 6. Automatic Category-Matched Study-Books Affiliate Widget (Amazon Associates India)
  // Paste your real Amazon Associates tracking tag (e.g. "karnatakajobs-21") and set enabled: true.
  // Every job article & category page automatically shows exam-matched study-book links with &tag=.
  affiliates: {
    enabled: true,
    amazonTag: "m078f-21",
    heading: "Recommended Study Books / ಶಿಫಾರಸು ಮಾಡಿದ ಪುಸ್ತಕಗಳು",
    byCategory: {
      KPSC: [
        { title: "KPSC KAS / FDA / SDA General Studies Books (Kannada & English)", query: "KPSC FDA SDA KAS books kannada english" },
        { title: "Karnataka History & Geography Competitive Exam Books", query: "Karnataka history geography competitive exam book" }
      ],
      KEA: [
        { title: "KEA Recruitment & KSET Study Guides", query: "KEA recruitment KSET exam book" },
        { title: "General Kannada & English Grammar for Govt Exams", query: "general kannada grammar competitive exam book" }
      ],
      Police: [
        { title: "Karnataka Police (KSP) PSI & Constable Books", query: "Karnataka police PSI constable book kannada" },
        { title: "General Knowledge & Mental Ability (Kannada)", query: "karnataka gk mental ability book kannada" }
      ],
      Railway: [
        { title: "Railway RRB NTPC & Group D Solved Papers", query: "RRB NTPC Group D book solved papers" },
        { title: "Quantitative Aptitude & Reasoning for RRB/SSC", query: "quantitative aptitude reasoning rrb ssc book" }
      ],
      Bank: [
        { title: "IBPS / SBI PO & Clerk Exam Preparation Books", query: "IBPS SBI PO clerk preparation book" },
        { title: "Quantitative Aptitude & English for Banking", query: "banking quantitative aptitude english book" }
      ],
      default: [
        { title: "Karnataka Govt Exams GK & Current Affairs Books", query: "karnataka government exam gk book" },
        { title: "Quantitative Aptitude & Reasoning Practice Books", query: "quantitative aptitude reasoning competitive exam book" }
      ]
    },
    items: []
  }
};
