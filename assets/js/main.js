/* DS Digital — advertisement page behaviour
   Kept deliberately small: sticky header, mobile nav, scroll reveals, stat counters. */

(() => {
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------- sticky header state ---------- */
  const head = document.querySelector('.site-head');
  const onScroll = () => {
    if (head) head.classList.toggle('is-stuck', window.scrollY > 12);
  };
  onScroll();
  window.addEventListener('scroll', onScroll, { passive: true });

  /* ---------- mobile navigation ---------- */
  const toggle = document.querySelector('.nav-toggle');
  const mobileNav = document.getElementById('mobile-nav');

  if (toggle && mobileNav) {
    const setOpen = (open) => {
      toggle.setAttribute('aria-expanded', String(open));
      toggle.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
      mobileNav.hidden = !open;
    };

    toggle.addEventListener('click', () => {
      setOpen(toggle.getAttribute('aria-expanded') !== 'true');
    });

    mobileNav.addEventListener('click', (e) => {
      if (e.target.closest('a')) setOpen(false);
    });

    window.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && toggle.getAttribute('aria-expanded') === 'true') {
        setOpen(false);
        toggle.focus();
      }
    });

    window.addEventListener('resize', () => {
      if (window.innerWidth > 860) setOpen(false);
    });
  }

  /* ---------- scroll reveals ---------- */
  const revealables = [...document.querySelectorAll('[data-reveal]')];

  if (reduceMotion || !('IntersectionObserver' in window)) {
    revealables.forEach((el) => el.classList.add('is-in'));
  } else {
    // stagger items that share a parent list so grids cascade
    revealables.forEach((el) => {
      const siblings = [...(el.parentElement?.children || [])].filter((c) =>
        c.hasAttribute('data-reveal')
      );
      const i = siblings.indexOf(el);
      if (i > 0) el.style.transitionDelay = `${Math.min(i * 70, 350)}ms`;
    });

    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add('is-in');
            io.unobserve(entry.target);
          }
        });
      },
      { rootMargin: '0px 0px -8% 0px', threshold: 0.12 }
    );

    revealables.forEach((el) => io.observe(el));
  }

  /* ---------- stat count-up ---------- */
  const counters = [...document.querySelectorAll('.stat__n')];

  const runCounter = (el) => {
    const suffix = el.querySelector('span');
    const suffixText = suffix ? suffix.textContent : '';
    const target = parseInt(el.textContent.replace(/[^\d]/g, ''), 10);
    if (!Number.isFinite(target) || target === 0) return;

    const duration = 1100;
    const start = performance.now();

    const tick = (now) => {
      const p = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - p, 3);
      el.firstChild.nodeValue = String(Math.round(target * eased));
      if (p < 1) requestAnimationFrame(tick);
      else el.firstChild.nodeValue = String(target);
    };

    el.firstChild.nodeValue = '0';
    requestAnimationFrame(tick);
    if (suffixText && suffix) suffix.textContent = suffixText;
  };

  if (!reduceMotion && 'IntersectionObserver' in window) {
    const co = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          // only animate nodes that begin with digits
          if (/^\d/.test(entry.target.textContent)) runCounter(entry.target);
          co.unobserve(entry.target);
        });
      },
      { threshold: 0.5 }
    );
    counters.forEach((el) => co.observe(el));
  }

  /* ---------- current year in footer meta (if a placeholder exists) ---------- */
  document.querySelectorAll('[data-year]').forEach((el) => {
    el.textContent = String(new Date().getFullYear());
  });
})();
