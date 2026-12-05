/* Step 80 — progressive motion enhancements. No data/API behavior is changed. */
(() => {
  const root = document.documentElement;
  const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduced) return;

  // Ambient particles are decorative only and never intercept interaction.
  if (!document.querySelector('.motion-atmosphere')) {
    const atmosphere = document.createElement('div');
    atmosphere.className = 'motion-atmosphere';
    atmosphere.setAttribute('aria-hidden', 'true');
    for (let i = 0; i < 18; i++) {
      const particle = document.createElement('i');
      particle.className = 'motion-particle';
      particle.style.setProperty('--i', i);
      particle.style.setProperty('--x', `${(i * 37 + 11) % 100}%`);
      particle.style.setProperty('--delay', `${(i % 7) * -1.7}s`);
      particle.style.setProperty('--duration', `${12 + (i % 8) * 2}s`);
      atmosphere.appendChild(particle);
    }
    document.body.appendChild(atmosphere);
  }

  // Scroll progress rail.
  if (!document.querySelector('.motion-scroll-progress')) {
    const rail = document.createElement('div');
    rail.className = 'motion-scroll-progress';
    rail.setAttribute('aria-hidden', 'true');
    document.body.appendChild(rail);
  }
  let scrollQueued = false;
  const updateScroll = () => {
    const max = Math.max(1, document.documentElement.scrollHeight - innerHeight);
    root.style.setProperty('--scroll-progress', `${Math.min(100, (scrollY / max) * 100)}%`);
    scrollQueued = false;
  };
  addEventListener('scroll', () => {
    if (!scrollQueued) { requestAnimationFrame(updateScroll); scrollQueued = true; }
  }, { passive: true });
  updateScroll();

  // Soft pointer spotlight on interactive surfaces (desktop only).
  if (matchMedia('(pointer:fine)').matches) {
    document.addEventListener('pointermove', event => {
      const card = event.target.closest('.card, .kpi, .chart-card, .ask-answer-premium, .data-entry-tile');
      if (!card) return;
      const rect = card.getBoundingClientRect();
      card.style.setProperty('--spot-x', `${event.clientX - rect.left}px`);
      card.style.setProperty('--spot-y', `${event.clientY - rect.top}px`);
    }, { passive: true });
  }

  // Reveal content as it enters view. Re-observe newly rendered analysis results.
  const observed = new WeakSet();
  let observer;
  if ('IntersectionObserver' in window) {
    observer = new IntersectionObserver(entries => entries.forEach(entry => {
      if (entry.isIntersecting) {
        entry.target.classList.add('motion-visible');
        observer.unobserve(entry.target);
      }
    }), { threshold: 0.08, rootMargin: '0px 0px -24px 0px' });
  }
  const reveal = (scope = document) => {
    if (!observer) return;
    scope.querySelectorAll('.card, .kpi, .chart-card, .insight-premium, .recommendation-premium, .ask-answer-premium, .history-stat').forEach(el => {
      if (observed.has(el)) return;
      observed.add(el);
      el.classList.add('motion-reveal');
      observer.observe(el);
    });
  };
  reveal();
  const content = document.querySelector('.app-content') || document.querySelector('main') || document.body;
  new MutationObserver(records => {
    records.forEach(record => record.addedNodes.forEach(node => {
      if (node.nodeType === 1) reveal(node);
    }));
  }).observe(content, { childList: true, subtree: true });

  // Animate KPI values once per page activation without changing their final text.
  const animateKpis = scope => {
    scope.querySelectorAll('.kpi .value, .kpi strong, .history-stat b').forEach(el => {
      if (el.dataset.motionCounted) return;
      const raw = (el.textContent || '').trim();
      const match = raw.match(/^([^\d-]*)(-?\d[\d,]*(?:\.\d+)?)(.*)$/);
      if (!match) return;
      const value = Number(match[2].replace(/,/g, ''));
      if (!Number.isFinite(value) || Math.abs(value) > 1e12) return;
      el.dataset.motionCounted = '1';
      const prefix = match[1], suffix = match[3], decimals = (match[2].split('.')[1] || '').length;
      const start = performance.now(), duration = 850;
      const tick = now => {
        const t = Math.min(1, (now - start) / duration);
        const eased = 1 - Math.pow(1 - t, 3);
        const current = value * eased;
        el.textContent = prefix + current.toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) + suffix;
        if (t < 1) requestAnimationFrame(tick);
        else el.textContent = raw;
      };
      el.textContent = prefix + (0).toLocaleString() + suffix;
      requestAnimationFrame(tick);
    });
  };
  const runPageMotion = () => {
    const active = document.querySelector('.ui-page.active');
    if (!active) return;
    active.classList.remove('motion-page-enter');
    void active.offsetWidth;
    active.classList.add('motion-page-enter');
    reveal(active);
    animateKpis(active);
  };
  runPageMotion();
  const pageObserver = new MutationObserver(runPageMotion);
  const sidebar = document.getElementById('appSidebar');
  if (sidebar) pageObserver.observe(sidebar, { subtree: true, attributes: true, attributeFilter: ['class'] });

  // Subtle busy state for existing pipeline indicators; does not alter status text.
  const busyObserver = new MutationObserver(() => {
    document.querySelectorAll('.progress, [id$="Status"]').forEach(el => {
      if (/running|loading|building|analy[sz]ing|processing/i.test(el.textContent || '')) el.classList.add('motion-busy');
      else el.classList.remove('motion-busy');
    });
  });
  busyObserver.observe(document.body, { childList: true, subtree: true, characterData: true });
})();
