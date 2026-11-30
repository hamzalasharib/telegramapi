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

  /* Adsterra banner — container + invoke script, placed at the
     bottom of the page so it never disturbs the tool layout. */
  function hzBanner(){
    if (document.getElementById('container-ef13927eb5aa39333c7ff456d5c91939')) return;
    var wrap = document.createElement('div');
    wrap.style.cssText = 'max-width:728px;margin:26px auto 10px;padding:0 16px;text-align:center';
    var box = document.createElement('div');
    box.id = 'container-ef13927eb5aa39333c7ff456d5c91939';
    wrap.appendChild(box);
    document.body.appendChild(wrap);
    var s = document.createElement('script');
    s.async = true;
    s.setAttribute('data-cfasync', 'false');
    s.setAttribute('fetchpriority', 'high');
    s.src = 'https://bauval.org/21/ef13927eb5aa39333c7ff456d5c91939';
    document.body.appendChild(s);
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
