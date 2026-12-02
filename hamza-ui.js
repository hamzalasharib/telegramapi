/* HamzaEditz UI v8 — solid premium light theme (companion to hamza-ui.css v8),
   same design system as dhunn.me. The brand header lives ONLY on the tools
   page (home.html); tool pages get no injected header/hero/footer.
   Full-screen app pages get one tiny Home link. This script adds the
   theme fonts (Sora + Manrope + JetBrains Mono for mono accents). */
(() => {
  const root = document.documentElement;
  root.dataset.theme = 'light';

  const APP_PAGES = ['welcome.html', 'tvchannels.html', 'alltv.html', 'sulu', 'sulu.html', 'spotify'];

  function manifestLink() {
    if (!document.querySelector('link[rel="manifest"]')) {
      const l = document.createElement('link');
      l.rel = 'manifest'; l.href = 'manifest.webmanifest';
      document.head.appendChild(l);
    }
  }
  function fonts() {
    if (document.querySelector('link[data-hz-fonts]')) return;
    const p1 = document.createElement('link'); p1.rel = 'preconnect'; p1.href = 'https://fonts.googleapis.com';
    const p2 = document.createElement('link'); p2.rel = 'preconnect'; p2.href = 'https://fonts.gstatic.com'; p2.crossOrigin = '';
    const f = document.createElement('link');
    f.rel = 'stylesheet'; f.setAttribute('data-hz-fonts', '');
    f.href = 'https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&family=Manrope:wght@400;500;600;700;800&family=Sora:wght@600;700;800&display=swap';
    document.head.appendChild(p1); document.head.appendChild(p2); document.head.appendChild(f);
  }

  const ARROW = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 12H5"/><path d="m12 19-7-7 7-7"/></svg>';

  function addBack() {
    if (document.querySelector('.hz-backbtn')) return;
    const b = document.createElement('a');
    b.className = 'hz-backbtn'; b.href = '/';
    b.innerHTML = ARROW + '<span>Back</span>';
    b.addEventListener('click', (e) => {
      if (window.history.length > 1) { e.preventDefault(); window.history.back(); }
    });
    if (root.classList.contains('hz-app')) {
      document.body.appendChild(b); /* full-screen app pages: floating pill */
    } else {
      /* content pages: an in-flow row at the very top, so the button
         never overlaps a page header or title */
      const row = document.createElement('div');
      row.className = 'hz-backrow';
      row.appendChild(b);
      document.body.insertBefore(row, document.body.firstChild);
    }
    /* hide the page's own legacy "All tools" nav link so only one back shows */
    document.querySelectorAll('a.back').forEach((a) => {
      try {
        const p = new URL(a.href).pathname;
        if (p === '/' || p.endsWith('/midterm-notes-091')) a.style.display = 'none';
      } catch (err) {}
    });
  }

  function build() {
    if (!document.body) return;
    const file = (location.pathname.split('/').pop() || 'index.html').toLowerCase();
    if (APP_PAGES.indexOf(file) > -1) {
      root.classList.add('hz-app');
      addBack();
      return;
    }
    fonts();
    if (file === 'index.html' || file === 'index' || file === '') return; /* root serves the home page directly; its manifest is already in the head */
    manifestLink();
    addBack();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build); else build();
})();
