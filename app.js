document.addEventListener('DOMContentLoaded', () => {
  const htmlEl = document.documentElement;
  const screensaver = document.getElementById('screensaver');
  const launcher = document.getElementById('launcher');

  const btnHome = document.getElementById('btnHome');
  const pageButtons = document.querySelectorAll('[data-page-target]');
  const pageViews = document.querySelectorAll('.page-view');
  const btnThemeToggle = document.getElementById('btnThemeToggle');

  const appCards = document.querySelectorAll('.app-card');
  const btnMinimize = document.getElementById('btnMinimize');
  const btnMaximize = document.getElementById('btnMaximize');
  const btnClose = document.getElementById('btnClose');

  const chkSplash = document.getElementById('chkSplash');
  const chkFramed = document.getElementById('chkFramed');
  const titleInput = document.getElementById('titleInput');
  const mainDisplayTitle = document.getElementById('mainDisplayTitle');
  const screensaverVideo = document.getElementById('screensaverVideo');

  // 1. 1-Second Video Screensaver -> Smooth Cross-Fade + Blur Transition
  let splashTimer = null;

  function runScreensaver() {
    if (!screensaver || !launcher) return;
    clearTimeout(splashTimer);

    screensaver.classList.remove('exiting');
    launcher.classList.remove('entered');

    if (screensaverVideo) {
      screensaverVideo.currentTime = 0;
      screensaverVideo.playbackRate = 1.65;
      screensaverVideo.play().catch(() => {});
    }

    splashTimer = setTimeout(() => {
      requestAnimationFrame(() => {
        screensaver.classList.add('exiting');
        launcher.classList.add('entered');
      });
    }, 1000);
  }

  runScreensaver();

  // 2. Direct Dark / Light Theme Toggle Button
  btnThemeToggle?.addEventListener('click', () => {
    const current = htmlEl.getAttribute('data-theme') || 'dark';
    const next = current === 'dark' ? 'light' : 'dark';
    htmlEl.setAttribute('data-theme', next);
  });

  // 3. Page Navigation: Home Launcher <-> Settings Page / Config Page
  let currentPage = 'home';

  function navigateTo(pageId) {
    currentPage = pageId;

    pageViews.forEach((view) => {
      view.classList.toggle('active', view.id === `page-${pageId}`);
    });

    pageButtons.forEach((btn) => {
      btn.classList.toggle('active', btn.getAttribute('data-page-target') === pageId);
    });

    if (btnHome) {
      btnHome.classList.toggle('hidden', pageId === 'home');
    }
  }

  pageButtons.forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = btn.getAttribute('data-page-target');
      if (!target) return;
      if (currentPage === target) {
        navigateTo('home');
      } else {
        navigateTo(target);
      }
    });
  });

  btnHome?.addEventListener('click', () => navigateTo('home'));

  // 4. Config & Settings Controls
  titleInput?.addEventListener('input', (e) => {
    const val = e.target.value.trim() || 'Cheating Mommy';
    if (mainDisplayTitle) mainDisplayTitle.textContent = val;
  });

  chkFramed?.addEventListener('change', (e) => {
    document.body.classList.toggle('framed-preview', e.target.checked);
  });

  // 5. Application Cards Interaction + Precision Cursor Spotlight
  function toggleCard(card) {
    if (!card) return;
    const isActive = card.classList.toggle('active');
    const statusEl = card.querySelector('.card-status');
    if (statusEl) {
      statusEl.textContent = isActive ? 'Running' : 'Ready';
    }
  }

  appCards.forEach((card) => {
    card.addEventListener('click', () => toggleCard(card));

    card.addEventListener('mousemove', (e) => {
      const rect = card.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;
      card.style.setProperty('--mouse-x', `${x}px`);
      card.style.setProperty('--mouse-y', `${y}px`);
    });
  });

  // 6. Windows Titlebar Controls
  btnMaximize?.addEventListener('click', () => {
    const isFramed = document.body.classList.toggle('framed-preview');
    if (chkFramed) chkFramed.checked = isFramed;
  });

  btnMinimize?.addEventListener('click', () => {
    document.body.classList.add('minimized');
    setTimeout(() => {
      document.body.classList.remove('minimized');
    }, 900);
  });

  btnClose?.addEventListener('click', () => {
    appCards.forEach((c) => {
      c.classList.remove('active');
      const statusEl = c.querySelector('.card-status');
      if (statusEl) statusEl.textContent = 'Ready';
    });
    navigateTo('home');
    if (!chkSplash || chkSplash.checked) {
      runScreensaver();
    }
  });

  // 7. Keyboard Shortcuts (⌘1, ⌘2, ⌘3, Escape)
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && currentPage !== 'home') {
      navigateTo('home');
    } else if ((e.metaKey || e.ctrlKey) && e.key === '1') {
      e.preventDefault();
      navigateTo('home');
      toggleCard(document.querySelector('[data-app="cheating-mommy"]'));
    } else if ((e.metaKey || e.ctrlKey) && e.key === '2') {
      e.preventDefault();
      navigateTo('home');
      toggleCard(document.querySelector('[data-app="cheating-mommy-console"]'));
    } else if ((e.metaKey || e.ctrlKey) && e.key === '3') {
      e.preventDefault();
      navigateTo('home');
      toggleCard(document.querySelector('[data-app="mommy-tool"]'));
    }
  });
});
