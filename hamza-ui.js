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

  function build() {
    if (!document.body) return;
    const file = (location.pathname.split('/').pop() || 'index.html').toLowerCase();
    if (APP_PAGES.indexOf(file) > -1) {
      root.classList.add('hz-app');
      if (!document.querySelector('.hz-backlink')) {
        const back = document.createElement('a');
        back.className = 'hz-backlink'; back.href = '/';
        back.textContent = '\u2190 HamzaEditz Home';
        document.body.appendChild(back);
      }
      return;
    }
    fonts();
    if (file === 'index.html' || file === '') return; /* root serves the home page directly; its manifest is already in the head */
    manifestLink();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build); else build();
})();
