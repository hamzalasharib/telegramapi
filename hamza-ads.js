/* ============================================================
   HamzaEditz — ads (loaded on every page EXCEPT home)
   Monetag zone 12186361 — al5sm.com tag (added 2026-11-04)
   Adsterra banner — bauval.org key ef13927e… (added 2026-12-01
   on user order: banner on all tools, never on the homepage —
   the homepage does not load this file at all.)
   Copy-button Direct Link: paste the Monetag Direct Link URL
   into DIRECT_LINK below and Copy buttons will open it too.
   ============================================================ */
(() => {
  /* Monetag tag — exactly as provided by the user */
  (function(s){s.dataset.zone='12186361',s.src='https://al5sm.com/tag.min.js'})([document.documentElement, document.body].filter(Boolean).pop().appendChild(document.createElement('script')));

  /* Adsterra banner 320x50 (zone key 2c505c9a…, added 2026-12-01,
     replacing the native zone which never filled). The atOptions
     script and the invoke script go inside the wrapper so the ad
     iframe lands in the wrapper at the bottom of the page. */
  function hzBanner(){
    if (document.getElementById('hzAdBanner')) return;
    var wrap = document.createElement('div');
    wrap.id = 'hzAdBanner';
    wrap.style.cssText = 'max-width:340px;margin:26px auto 10px;padding:0 8px;text-align:center';
    document.body.appendChild(wrap);
    var cfg = document.createElement('script');
    cfg.textContent = "atOptions={'key':'2c505c9a99740d1040a6c617b7ceb494','format':'iframe','height':50,'width':320,'params':{}};";
    wrap.appendChild(cfg);
    var s = document.createElement('script');
    s.setAttribute('data-cfasync', 'false');
    s.src = 'https://bauval.org/22/2c505c9a99740d1040a6c617b7ceb494';
    wrap.appendChild(s);
  }
  if (document.body) hzBanner();
  else document.addEventListener('DOMContentLoaded', hzBanner);

  const DIRECT_LINK = ""; // Monetag Direct Link for Copy buttons (optional)

  /* Called by Copy buttons (e.g. on the RDP code page): opens the
     Direct Link ad in a new tab when one is configured. */
  window.hzOnCopyAction = function () {
    if (DIRECT_LINK && /^https:\/\//.test(DIRECT_LINK)) {
      window.open(DIRECT_LINK, '_blank', 'noopener');
    }
  };
})();
