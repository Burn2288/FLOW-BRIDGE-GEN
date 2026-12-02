/* Shared presentation only; scope and authorization remain in each entry point. */
'use strict';
(() => {
  const telegram = window.Telegram?.WebApp;
  const root = document.documentElement;
  function safeAreas() {
    for (const side of ['top','bottom','left','right']) {
      const values = [telegram?.safeAreaInset?.[side],telegram?.contentSafeAreaInset?.[side]].filter(Number.isFinite);
      root.style.setProperty('--telegram-safe-'+side, Math.max(0,...values)+'px');
    }
  }
  for (const event of ['safeAreaChanged','contentSafeAreaChanged','viewportChanged']) telegram?.onEvent?.(event,safeAreas);
  safeAreas();
  const footer = document.querySelector('nav');
  const resizeFooter = () => root.style.setProperty('--footer-height',Math.ceil(footer?.getBoundingClientRect().height ?? 72)+'px');
  if (footer && typeof ResizeObserver !== 'undefined') new ResizeObserver(resizeFooter).observe(footer);
  window.addEventListener('resize',resizeFooter);
  resizeFooter();
  const paths = {
    studio:'m12 3 2.7 6.3L21 12l-6.3 2.7L12 21l-2.7-6.3L3 12l6.3-2.7Z',
    account:'M20 21v-2a7 7 0 0 0-14 0v2 M17 7a5 5 0 1 1-10 0 5 5 0 0 1 10 0',
    referral:'M7 17 17 7 M7 7h10v10',
    support:'M5 17H3V8a9 9 0 0 1 18 0v9h-2 M5 10v9H2v-9Z M19 10v9h3v-9Z M19 19c0 2-3 3-6 3',
    information:'M12 11v6 M12 7h.01 M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0',
    access:'M20 21v-2a7 7 0 0 0-14 0v2 M17 7a5 5 0 1 1-10 0 5 5 0 0 1 10 0'
  };
  for (const icon of document.querySelectorAll('.section-icon')) {
    const key = icon.closest('button')?.dataset.panel ?? icon.closest('button')?.dataset.route;
    if (!paths[key]) continue;
    const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('width','24');svg.setAttribute('height','24');svg.setAttribute('fill','none');svg.setAttribute('stroke','currentColor');svg.setAttribute('stroke-width','1.75');svg.setAttribute('stroke-linecap','round');svg.setAttribute('stroke-linejoin','round');svg.setAttribute('aria-hidden','true');
    const path = document.createElementNS('http://www.w3.org/2000/svg','path');path.setAttribute('d',paths[key]);svg.append(path);icon.replaceChildren(svg);
  }
})();
