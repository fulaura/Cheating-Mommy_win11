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
  const apiSeedInput = document.getElementById('apiSeedInput');
  const btnSimulateApi = document.getElementById('btnSimulateApi');
  const btnRestoreDefaultSeed = document.getElementById('btnRestoreDefaultSeed');
  const seedHashDisplay = document.getElementById('seedHashDisplay');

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

  // 5. API-to-Seed Deterministic Branch Distribution Engine (with Preserved Default Preset)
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

  // Deterministic 32-bit FNV-1a hash from any API payload, token, or string -> unsigned 32-bit seed
  function deriveSeedFromApi(apiPayload) {
    const raw =
      typeof apiPayload === 'string'
        ? apiPayload.trim()
        : JSON.stringify(apiPayload ?? 'default');
    let hash = 0x811c9dc5;
    for (let i = 0; i < raw.length; i++) {
      hash ^= raw.charCodeAt(i);
      hash = Math.imul(hash, 0x01000193);
    }
    const uint32 = hash >>> 0;
    const hex = uint32.toString(16).toUpperCase().padStart(8, '0');
    return {
      raw,
      uint32,
      code: `CM-${hex.slice(0, 4)}-${hex.slice(4, 8)}`,
    };
  }

  // Deterministic Mulberry32 PRNG driven by the 32-bit API seed
  function createSeededRng(seedUint32) {
    let a = seedUint32 >>> 0;
    return function nextFloat() {
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function buildPointedLeaf(tx, ty, angleRad, leafLen = 13.5, halfWidth = 3.8) {
    const ux = Math.cos(angleRad);
    const uy = Math.sin(angleRad);
    const nx = -uy;
    const ny = ux;

    const lx = tx + ux * leafLen;
    const ly = ty + uy * leafLen;

    const c1x = tx + ux * (leafLen * 0.28) + nx * (halfWidth * 1.08);
    const c1y = ty + uy * (leafLen * 0.28) + ny * (halfWidth * 1.08);
    const c2x = tx + ux * (leafLen * 0.68) + nx * (halfWidth * 0.42);
    const c2y = ty + uy * (leafLen * 0.68) + ny * (halfWidth * 0.42);

    const c3x = tx + ux * (leafLen * 0.66) - nx * (halfWidth * 0.38);
    const c3y = ty + uy * (leafLen * 0.66) - ny * (halfWidth * 0.38);
    const c4x = tx + ux * (leafLen * 0.24) - nx * (halfWidth * 0.92);
    const c4y = ty + uy * (leafLen * 0.24) - ny * (halfWidth * 0.92);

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

  function renderSproutSpec({ side, sx, dx1, dy1Mag, dx2, dy2Mag, leafLen, halfWidth, hasNodeBud, budTilt }) {
    const r = (n) => n.toFixed(1);
    const isTop = side === 'top';
    const sy = isTop ? getTopEdgeY(sx) : getBottomEdgeY(sx);
    const signY = isTop ? -1 : 1;

    const dy1 = signY * dy1Mag;
    const kx = sx + dx1;
    const ky = sy + dy1;

    const dy2 = signY * dy2Mag;
    const tx = kx + dx2;
    const ty = ky + dy2;

    const c1x = sx + dx1 * 0.55;
    const c1y = sy + dy1 * 0.18;
    const c2x = sx + dx1 * 0.82;
    const c2y = sy + dy1 * 0.88;

    const c3x = kx + dx2 * 0.38;
    const c3y = ky + dy2 * 0.15;
    const c4x = kx + dx2 * 0.74;
    const c4y = ky + dy2 * 0.88;

    const stems = [
      `M ${r(sx)},${r(sy)} C ${r(c1x)},${r(c1y)} ${r(c2x)},${r(c2y)} ${r(kx)},${r(ky)} C ${r(c3x)},${r(c3y)} ${r(c4x)},${r(c4y)} ${r(tx)},${r(ty)}`,
    ];
    const leaves = [];

    const tipAngle = Math.atan2(ty - c4y, tx - c4x) * 0.65;
    const mainLeaf = buildPointedLeaf(tx, ty, tipAngle, leafLen, halfWidth);
    leaves.push(mainLeaf.leafPath);
    stems.push(mainLeaf.veinPath);

    if (hasNodeBud) {
      const budAngle = signY * budTilt;
      const bx = kx + Math.cos(budAngle) * 5.2;
      const by = ky + Math.sin(budAngle) * 5.2;
      stems.push(`M ${r(kx)},${r(ky)} Q ${r((kx + bx) / 2)},${r(ky)} ${r(bx)},${r(by)}`);
      const sideBud = buildPointedLeaf(bx, by, budAngle * 0.85, 7.6, 2.2);
      leaves.push(sideBud.leafPath);
    }

    return { stems, leaves };
  }

  // Preserved Favorite Default Branch Distribution (locked when source is 'default')
  const SAVED_DEFAULT_DISTRIBUTION = [
    // Card 1: Cheating Mommy — Top-left shoot (with node bud) + Bottom-right shoot
    [
      { side: 'top', sx: 108, dx1: 17.2, dy1Mag: 5.9, dx2: 18.4, dy2Mag: 3.9, leafLen: 14.3, halfWidth: 3.8, hasNodeBud: true, budTilt: 0.47 },
      { side: 'bottom', sx: 256, dx1: 16.8, dy1Mag: 5.7, dx2: 17.8, dy2Mag: 3.7, leafLen: 14.0, halfWidth: 3.7, hasNodeBud: false, budTilt: 0.45 },
    ],
    // Card 2: Cheating Mommy Console — Single Bottom-left shoot (with node bud)
    [
      { side: 'bottom', sx: 128, dx1: 17.5, dy1Mag: 6.0, dx2: 18.6, dy2Mag: 4.0, leafLen: 14.4, halfWidth: 3.8, hasNodeBud: true, budTilt: 0.48 },
    ],
    // Card 3: Mommy Tool — Top-right shoot + Bottom-center shoot (with node bud)
    [
      { side: 'top', sx: 238, dx1: 16.9, dy1Mag: 5.8, dx2: 18.0, dy2Mag: 3.8, leafLen: 14.1, halfWidth: 3.7, hasNodeBud: false, budTilt: 0.45 },
      { side: 'bottom', sx: 172, dx1: 17.4, dy1Mag: 5.9, dx2: 18.5, dy2Mag: 3.9, leafLen: 14.3, halfWidth: 3.8, hasNodeBud: true, budTilt: 0.47 },
    ],
  ];

  const SEED_LAYOUT_PLANS = [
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
    [
      [{ side: 'top', minX: 85, maxX: 155, hasNodeBud: false }],
      [{ side: 'top', minX: 195, maxX: 275, hasNodeBud: false }, { side: 'bottom', minX: 115, maxX: 190, hasNodeBud: true }],
      [{ side: 'top', minX: 80, maxX: 145, hasNodeBud: true }, { side: 'bottom', minX: 235, maxX: 305, hasNodeBud: false }],
    ],
  ];

  let activeSeedInfo = {
    source: 'default',
    code: 'CM-DEFAULT (Saved)',
    isDefaultPreset: true,
  };

  function distributeBranchesByApiSeed(apiInput = 'default') {
    const normalized =
      typeof apiInput === 'string' ? apiInput.trim() : JSON.stringify(apiInput ?? 'default');
    const isDefault =
      !normalized ||
      normalized.toLowerCase() === 'default' ||
      normalized.toUpperCase() === 'CM-DEFAULT';

    if (isDefault) {
      appCards.forEach((card, cardIdx) => {
        const stemEl = card.querySelector('.branch-extrusion-stem');
        const leafEl = card.querySelector('.branch-extrusion-leaf');
        if (!stemEl || !leafEl) return;

        const specs = SAVED_DEFAULT_DISTRIBUTION[cardIdx] || SAVED_DEFAULT_DISTRIBUTION[0];
        const allStems = [];
        const allLeaves = [];
        specs.forEach((spec) => {
          const { stems, leaves } = renderSproutSpec(spec);
          allStems.push(...stems);
          allLeaves.push(...leaves);
        });
        stemEl.setAttribute('d', allStems.join(' '));
        leafEl.setAttribute('d', allLeaves.join(' '));
      });

      activeSeedInfo = {
        source: 'default',
        code: 'CM-DEFAULT (Saved)',
        isDefaultPreset: true,
      };
    } else {
      const derived = deriveSeedFromApi(normalized);
      const rng = createSeededRng(derived.uint32);
      const chosenPlan = SEED_LAYOUT_PLANS[Math.floor(rng() * SEED_LAYOUT_PLANS.length)];

      appCards.forEach((card, cardIdx) => {
        const stemEl = card.querySelector('.branch-extrusion-stem');
        const leafEl = card.querySelector('.branch-extrusion-leaf');
        if (!stemEl || !leafEl) return;

        const slots = chosenPlan[cardIdx] || chosenPlan[0];
        const allStems = [];
        const allLeaves = [];

        slots.forEach(({ side, minX, maxX, hasNodeBud }) => {
          const spec = {
            side,
            sx: minX + rng() * (maxX - minX),
            dx1: 15 + rng() * 5,
            dy1Mag: 5.2 + rng() * 1.8,
            dx2: 16 + rng() * 6,
            dy2Mag: 3.2 + rng() * 1.8,
            leafLen: 13.5 + rng() * 1.8,
            halfWidth: 3.6 + rng() * 0.4,
            hasNodeBud: rng() < 0.25 ? !hasNodeBud : hasNodeBud,
            budTilt: 0.42 + rng() * 0.12,
          };
          const { stems, leaves } = renderSproutSpec(spec);
          allStems.push(...stems);
          allLeaves.push(...leaves);
        });

        stemEl.setAttribute('d', allStems.join(' '));
        leafEl.setAttribute('d', allLeaves.join(' '));
      });

      activeSeedInfo = {
        source: normalized,
        uint32: derived.uint32,
        code: derived.code,
        isDefaultPreset: false,
      };
    }

    if (seedHashDisplay) {
      seedHashDisplay.textContent = activeSeedInfo.code;
    }
    if (btnRestoreDefaultSeed) {
      btnRestoreDefaultSeed.classList.toggle('active-preset', activeSeedInfo.isDefaultPreset);
    }
    return activeSeedInfo;
  }

  // Initialize with the user's saved favorite branch distribution
  distributeBranchesByApiSeed('default');

  // Wire Config Page Seed Controls
  apiSeedInput?.addEventListener('input', (e) => {
    distributeBranchesByApiSeed(e.target.value);
  });

  let sampleApiCounter = 1;
  btnSimulateApi?.addEventListener('click', () => {
    const samplePayload = `api_v2:session_${1040 + sampleApiCounter++}`;
    if (apiSeedInput) apiSeedInput.value = samplePayload;
    distributeBranchesByApiSeed(samplePayload);
  });

  btnRestoreDefaultSeed?.addEventListener('click', () => {
    if (apiSeedInput) apiSeedInput.value = 'default';
    distributeBranchesByApiSeed('default');
  });

  // Expose Public API Hook for Future App Backend Integration
  window.CheatingMommyLauncher = {
    applyApiSeed(apiResponseOrKey) {
      if (apiSeedInput) {
        apiSeedInput.value =
          typeof apiResponseOrKey === 'string'
            ? apiResponseOrKey
            : JSON.stringify(apiResponseOrKey);
      }
      return distributeBranchesByApiSeed(apiResponseOrKey);
    },
    async syncSeedFromApi(endpointUrl, fetchOptions = {}) {
      const response = await fetch(endpointUrl, fetchOptions);
      const text = await response.text();
      return this.applyApiSeed(text);
    },
    restoreSavedDefault() {
      if (apiSeedInput) apiSeedInput.value = 'default';
      return distributeBranchesByApiSeed('default');
    },
    getSeedState() {
      return { ...activeSeedInfo };
    },
  };

  // 6. Application Cards Interaction + Precision Cursor Spotlight
  function getIdleStatusLabel(card, statusEl) {
    if (statusEl?.dataset?.idleLabel) return statusEl.dataset.idleLabel;
    const app = card?.getAttribute('data-app');
    if (app === 'cheating-mommy') return 'invisible';
    if (app === 'cheating-mommy-console') return 'terminal';
    if (app === 'mommy-tool') return 'device';
    return 'Ready';
  }

  function toggleCard(card) {
    if (!card) return;
    const isActive = card.classList.toggle('active');
    const statusEl = card.querySelector('.card-status');
    if (statusEl) {
      statusEl.textContent = isActive ? 'Running' : getIdleStatusLabel(card, statusEl);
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
      if (statusEl) statusEl.textContent = getIdleStatusLabel(c, statusEl);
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
