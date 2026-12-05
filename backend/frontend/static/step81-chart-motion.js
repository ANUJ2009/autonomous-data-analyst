/* Step 81 chart replay bridge: replays embedded Plotly charts on page entry. */
(() => {
  const sendReplay = () => {
    const activePage = document.querySelector('.ui-page.active');
    if (!activePage || activePage.dataset.page !== 'analysis') return;
    activePage.querySelectorAll('iframe').forEach(frame => {
      try {
        frame.contentWindow?.postMessage({ type: 'autonomous-analyst:replay-chart' }, location.origin);
      } catch (_) { /* A chart may still be loading; its own initial animation will run. */ }
    });
  };

  // The UI shell switches pages by toggling the active class.
  const observer = new MutationObserver(records => {
    if (records.some(record => record.type === 'attributes')) {
      window.setTimeout(sendReplay, 220);
    }
  });
  document.querySelectorAll('.ui-page').forEach(page => {
    observer.observe(page, { attributes: true, attributeFilter: ['class'] });
  });
  document.addEventListener('DOMContentLoaded', sendReplay, { once: true });
  window.addEventListener('analysis:complete', () => window.setTimeout(sendReplay, 350));
  window.setTimeout(sendReplay, 700);
})();
