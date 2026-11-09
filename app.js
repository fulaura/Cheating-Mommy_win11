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

  // 5. Procedural Random Multi-Side Branch Extrusions (Top & Bottom only, Natural Flow, Woody Bend + Pointed Leaf)
  function getTopEdgeY(x) {
    if (x < 100) return 9 - ((x - 50) / 50) * 3;
    if (x < 160) return 5.6;
    if (x < 245) return 6 + ((x - 160) / 85) * 3.5;
    if (x < 300) return 9.5 - ((x - 245) / 55) * 1.5;
    return 7.8;
  }

  function getBottomEdgeY(x) {
    if (x < 130) return 56.5 + ((x - 45) / 85) * 2;
    if (x < 165) return 57.5;
    if (x < 215) return 59.5;
    if (x < 265) return 57.5;
    if (x < 330) return 59.5;
    return 57.8;
  }

  function buildPointedLeaf(tx, ty, angleRad, leafLen = 13.5, halfWidth = 3.8) {
    const ux = Math.cos(angleRad);
    const uy = Math.sin(angleRad);
    const nx = -uy;
    const ny = ux;

    // Sharp pointed apex
    const lx = tx + ux * leafLen;
    const ly = ty + uy * leafLen;

    // Slightly asymmetric botanical belly (fuller near base, tapering sharply to tip)
    const c1x = tx + ux * (leafLen * 0.28) + nx * (halfWidth * 1.08);
    const c1y = ty + uy * (leafLen * 0.28) + ny * (halfWidth * 1.08);
    const c2x = tx + ux * (leafLen * 0.68) + nx * (halfWidth * 0.42);
    const c2y = ty + uy * (leafLen * 0.68) + ny * (halfWidth * 0.42);

    const c3x = tx + ux * (leafLen * 0.66) - nx * (halfWidth * 0.38);
    const c3y = ty + uy * (leafLen * 0.66) - ny * (halfWidth * 0.38);
    const c4x = tx + ux * (leafLen * 0.24) - nx * (halfWidth * 0.92);
    const c4y = ty + uy * (leafLen * 0.24) - ny * (halfWidth * 0.92);

    // Subtle midrib vein extending 58% into the leaf
    const vx = tx + ux * (leafLen * 0.58) + nx * 0.35;
    const vy = ty + uy * (leafLen * 0.58) + ny * 0.35;
    const vcx = tx + ux * (leafLen * 0.28) + nx * 0.55;
    const vcy = ty + uy * (leafLen * 0.28) + ny * 0.55;

    const r = (n) => n.toFixed(1);
    return {
      leafPath: `M ${r(tx)},${r(ty)} C ${r(c1x)},${r(c1y)} ${r(c2x)},${r(c2y)} ${r(lx)},${r(ly)} C ${r(c3x)},${r(c3y)} ${r(c4x)},${r(c4y)} ${r(tx)},${r(ty)} Z`,
      veinPath: `M ${r(tx)},${r(ty)} Q ${r(vcx)},${r(vcy)} ${r(vx)},${r(vy)}`,
    };
  }

  function randomizeBranchExtrusions() {
    // Curated per-card slot plans so cards never overcrowd or collide in the vertical gaps:
    // Each card gets 1 or 2 sprouts on top/bottom only, spaced into distinct horizontal zones.
    const layoutPlans = [
      [
        [{ side: 'top', minX: 70, maxX: 145, hasNodeBud: true }, { side: 'bottom', minX: 225, maxX: 300, hasNodeBud: false }],
        [{ side: 'bottom', minX: 90, maxX: 165, hasNodeBud: true }],
        [{ side: 'top', minX: 210, maxX: 285, hasNodeBud: false }, { side: 'bottom', minX: 135, maxX: 215, hasNodeBud: true }],
      ],
      [
        [{ side: 'bottom', minX: 110, maxX: 185, hasNodeBud: true }],
        [{ side: 'top', minX: 220, maxX: 295, hasNodeBud: true }, { side: 'bottom', minX: 80, maxX: 150, hasNodeBud: false }],
        [{ side: 'top', minX: 95, maxX: 170, hasNodeBud: false }, { side: 'bottom', minX: 230, maxX: 305, hasNodeBud: true }],
      ],
      [
        [{ side: 'top', minX: 185, maxX: 265, hasNodeBud: false }, { side: 'bottom', minX: 95, maxX: 165, hasNodeBud: true }],
        [{ side: 'top', minX: 75, maxX: 140, hasNodeBud: true }, { side: 'bottom', minX: 235, maxX: 305, hasNodeBud: false }],
        [{ side: 'bottom', minX: 140, maxX: 220, hasNodeBud: true }],
      ],
    ];

    const chosenPlan = layoutPlans[Math.floor(Math.random() * layoutPlans.length)];
    const r = (n) => n.toFixed(1);

    appCards.forEach((card, cardIdx) => {
      const stemEl = card.querySelector('.branch-extrusion-stem');
      const leafEl = card.querySelector('.branch-extrusion-leaf');
      if (!stemEl || !leafEl) return;

      const slots = chosenPlan[cardIdx] || chosenPlan[0];
      const stems = [];
      const leaves = [];

      slots.forEach(({ side, minX, maxX, hasNodeBud }) => {
        const sx = minX + Math.random() * (maxX - minX);
        const isTop = side === 'top';
        const sy = isTop ? getTopEdgeY(sx) : getBottomEdgeY(sx);
        const signY = isTop ? -1 : 1;

        // Always grow left-to-right (+x) with a shallow tangent peel-off and subtle woody kink
        const dx1 = 15 + Math.random() * 5;
        const dy1 = signY * (5.2 + Math.random() * 1.8);
        const kx = sx + dx1;
        const ky = sy + dy1;

        const dx2 = 16 + Math.random() * 6;
        const dy2 = signY * (3.2 + Math.random() * 1.8);
        const tx = kx + dx2;
        const ty = ky + dy2;

        // Segment 1: Shallow tangent split from main branch outline to woody node (kx, ky)
        const c1x = sx + dx1 * 0.55;
        const c1y = sy + dy1 * 0.18;
        const c2x = sx + dx1 * 0.82;
        const c2y = sy + dy1 * 0.88;

        // Segment 2: From woody node (kx, ky) leveling softly into leaf base (tx, ty)
        const c3x = kx + dx2 * 0.38;
        const c3y = ky + dy2 * 0.15;
        const c4x = kx + dx2 * 0.74;
        const c4y = ky + dy2 * 0.88;

        stems.push(
          `M ${r(sx)},${r(sy)} C ${r(c1x)},${r(c1y)} ${r(c2x)},${r(c2y)} ${r(kx)},${r(ky)} C ${r(c3x)},${r(c3y)} ${r(c4x)},${r(c4y)} ${r(tx)},${r(ty)}`
        );

        // Main pointed terminal leaf + inner midrib vein
        const tipAngle = Math.atan2(ty - c4y, tx - c4x) * 0.65;
        const mainLeaf = buildPointedLeaf(tx, ty, tipAngle, 13.5 + Math.random() * 1.8, 3.6 + Math.random() * 0.4);
        leaves.push(mainLeaf.leafPath);
        stems.push(mainLeaf.veinPath);

        // Optional tiny secondary side bud/leaflet at the woody node (kx, ky)
        if (hasNodeBud) {
          const budAngle = signY * (0.42 + Math.random() * 0.12);
          const bx = kx + Math.cos(budAngle) * 5.2;
          const by = ky + Math.sin(budAngle) * 5.2;
          stems.push(`M ${r(kx)},${r(ky)} Q ${r((kx + bx) / 2)},${r(ky)} ${r(bx)},${r(by)}`);
          const sideBud = buildPointedLeaf(bx, by, budAngle * 0.85, 7.6, 2.2);
          leaves.push(sideBud.leafPath);
        }
      });

      stemEl.setAttribute('d', stems.join(' '));
      leafEl.setAttribute('d', leaves.join(' '));
    });
  }

  randomizeBranchExtrusions();

  // 6. Application Cards Interaction + Precision Cursor Spotlight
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
