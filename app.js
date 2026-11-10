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
  const seedHashDisplay = document.getElementById('seedHashDisplay');

  // Global Settings State (loaded immediately on startup)
  const SETTINGS_STORAGE_KEY = 'cm.settings.v1';
  const settingsState = {
    loadingMenu: true,
    closeLauncherOnRun: false,
    hideCapture: false,
    hideTray: false,
  };

  function loadSettings() {
    try {
      const saved = JSON.parse(localStorage.getItem(SETTINGS_STORAGE_KEY) || '{}');
      if (typeof saved.loadingMenu === 'boolean') settingsState.loadingMenu = saved.loadingMenu;
      if (typeof saved.closeLauncherOnRun === 'boolean') settingsState.closeLauncherOnRun = saved.closeLauncherOnRun;
      if (typeof saved.hideCapture === 'boolean') settingsState.hideCapture = saved.hideCapture;
      if (typeof saved.hideTray === 'boolean') settingsState.hideTray = saved.hideTray;
    } catch (_) {}
  }

  function saveSettings() {
    try {
      localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(settingsState));
    } catch (_) {}
  }

  // 1. 1-Second Video Screensaver -> Smooth Cross-Fade + Blur Transition
  let splashTimer = null;

  function runScreensaver(force = false) {
    if (!screensaver || !launcher) return;
    clearTimeout(splashTimer);

    if (!force && !settingsState.loadingMenu) {
      screensaver.classList.add('exiting');
      launcher.classList.add('entered');
      return;
    }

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

  loadSettings();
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
    document.body.classList.toggle('page-config-active', pageId === 'config');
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
    return activeSeedInfo;
  }

  // Initialize with the user's saved favorite branch distribution
  distributeBranchesByApiSeed('default');

  // Expose Public API Hook for Future App Backend Integration
  window.CheatingMommyLauncher = {
    applyApiSeed(apiResponseOrKey) {
      return distributeBranchesByApiSeed(apiResponseOrKey);
    },
    async syncSeedFromApi(endpointUrl, fetchOptions = {}) {
      const response = await fetch(endpointUrl, fetchOptions);
      const text = await response.text();
      return this.applyApiSeed(text);
    },
    restoreSavedDefault() {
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
    if (isActive && settingsState.closeLauncherOnRun) {
      document.body.classList.add('minimized');
      setTimeout(() => {
        document.body.classList.remove('minimized');
      }, 900);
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
    if (settingsState.loadingMenu) {
      runScreensaver();
    }
  });

  // 6a. Settings Page: Launcher Controls & Tri-State Invisible Mode
  const chkCloseOnRun = document.getElementById('chkCloseOnRun');
  const chkInvisibleMaster = document.getElementById('chkInvisibleMaster');
  const chkHideCapture = document.getElementById('chkHideCapture');
  const chkHideTray = document.getElementById('chkHideTray');

  function updateInvisibleMasterUI() {
    if (!chkInvisibleMaster || !chkHideCapture || !chkHideTray) return;
    const capture = !!chkHideCapture.checked;
    const tray = !!chkHideTray.checked;

    if (capture && tray) {
      chkInvisibleMaster.checked = true;
      chkInvisibleMaster.indeterminate = false;
      chkInvisibleMaster.dataset.indeterminate = 'false';
    } else if (!capture && !tray) {
      chkInvisibleMaster.checked = false;
      chkInvisibleMaster.indeterminate = false;
      chkInvisibleMaster.dataset.indeterminate = 'false';
    } else {
      // Independent change -> Invisible mode switch sets to the middle (indeterminate)
      chkInvisibleMaster.checked = false;
      chkInvisibleMaster.indeterminate = true;
      chkInvisibleMaster.dataset.indeterminate = 'true';
    }
  }

  function initSettings() {
    loadSettings();
    const chkLoadingMenu = document.getElementById('chkLoadingMenu');
    if (chkLoadingMenu) chkLoadingMenu.checked = settingsState.loadingMenu;
    chkLoadingMenu?.addEventListener('change', () => {
      settingsState.loadingMenu = chkLoadingMenu.checked;
      saveSettings();
    });

    if (chkCloseOnRun) chkCloseOnRun.checked = settingsState.closeLauncherOnRun;
    if (chkHideCapture) chkHideCapture.checked = settingsState.hideCapture;
    if (chkHideTray) chkHideTray.checked = settingsState.hideTray;
    updateInvisibleMasterUI();

    chkCloseOnRun?.addEventListener('change', () => {
      settingsState.closeLauncherOnRun = chkCloseOnRun.checked;
      saveSettings();
    });

    chkInvisibleMaster?.addEventListener('click', () => {
      const wasIndeterminate = chkInvisibleMaster.dataset.indeterminate === 'true';
      let nextState;
      if (wasIndeterminate) {
        nextState = true;
      } else {
        nextState = chkInvisibleMaster.checked;
      }

      chkInvisibleMaster.checked = nextState;
      chkInvisibleMaster.indeterminate = false;
      chkInvisibleMaster.dataset.indeterminate = 'false';

      if (chkHideCapture) chkHideCapture.checked = nextState;
      if (chkHideTray) chkHideTray.checked = nextState;

      settingsState.hideCapture = nextState;
      settingsState.hideTray = nextState;
      saveSettings();
    });

    chkHideCapture?.addEventListener('change', () => {
      settingsState.hideCapture = chkHideCapture.checked;
      updateInvisibleMasterUI();
      saveSettings();
    });

    chkHideTray?.addEventListener('change', () => {
      settingsState.hideTray = chkHideTray.checked;
      updateInvisibleMasterUI();
      saveSettings();
    });
  }

  initSettings();

  // 6b. Credentials (.env-style) — stored locally, secrets masked (head/tail only) until revealed
  const CRED_STORAGE_KEY = 'cm.credentials.v1';
  const CRED_FIELDS = [
    { key: 'SERVER_URL', secret: false, def: 'local' },
    { key: 'LLM', secret: false, def: 'deepseek', localOnly: true },
    { key: 'MODEL', secret: false, def: 'deepseek-flash', localOnly: true },
    { key: 'API', secret: true, def: '', localOnly: true },
    { key: 'ACCESS_KEY', secret: true, def: '' },
    { key: 'API_KEY', secret: true, def: '' },
    { key: 'DEEPSEEK_API_KEY', secret: true, def: '', localOnly: true },
    { key: 'GEMINI_API_KEY', secret: true, def: '', localOnly: true },
  ];

  const credentialsList = document.getElementById('credentialsList');
  const credentialsSecrets = document.getElementById('credentialsSecrets');
  const envImportPanel = document.getElementById('envImportPanel');
  const envImportText = document.getElementById('envImportText');
  const credState = {}; // committed (saved) values
  const credDraft = {}; // values being edited, committed only on Save
  const credRevealed = {};
  const credSaveBar = document.getElementById('credSaveBar');

  function loadCredentials() {
    let saved = {};
    try {
      saved = JSON.parse(localStorage.getItem(CRED_STORAGE_KEY) || '{}') || {};
    } catch (_) {
      saved = {};
    }
    CRED_FIELDS.forEach(({ key, def }) => {
      credState[key] = typeof saved[key] === 'string' ? saved[key] : def;
      credDraft[key] = credState[key];
    });
  }

  let currentConfigTab = 'credentials';

  function isCredDirty() {
    return CRED_FIELDS.some(({ key }) => (credDraft[key] || '') !== (credState[key] || ''));
  }

  function updateCredDirty() {
    const show = isCredDirty() && currentConfigTab === 'credentials';
    credSaveBar?.classList.toggle('visible', show);
  }

  function switchConfigTab(tabId) {
    if (!tabId) return;
    currentConfigTab = tabId;

    document.querySelectorAll('.config-tab-btn').forEach((btn) => {
      const match = btn.getAttribute('data-config-tab') === tabId;
      btn.classList.toggle('active', match);
      btn.setAttribute('aria-selected', match ? 'true' : 'false');
    });

    document.querySelectorAll('.config-root-branch').forEach((branch) => {
      const match = branch.getAttribute('data-root-target') === tabId;
      branch.classList.toggle('active', match);
    });

    document.querySelectorAll('.config-tab-panel').forEach((panel) => {
      panel.classList.toggle('hidden', panel.id !== `config-tab-${tabId}`);
    });

    updateCredDirty();
  }

  // Botanical tab switching
  document.querySelectorAll('.config-tab-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const tabId = btn.getAttribute('data-config-tab');
      switchConfigTab(tabId);
    });
  });

  // Clicking directly on an SVG root branch activates that tab as well
  document.querySelectorAll('.config-root-branch').forEach((branch) => {
    branch.addEventListener('click', () => {
      const tabId = branch.getAttribute('data-root-target');
      switchConfigTab(tabId);
    });
  });

  // Branch seed is bound to the configured API credential:
  // local server -> API, otherwise -> API_KEY (falls back to the other, then 'default').
  // The key itself is never displayed; only its derived seed code is.
  function syncSeedFromCredentials() {
    const isLocal = (credState.SERVER_URL || '').trim().toLowerCase() === 'local';
    const primary = isLocal ? credState.API : credState.API_KEY;
    const secondary = isLocal ? credState.API_KEY : credState.API;
    const source = (primary || secondary || '').trim();
    return distributeBranchesByApiSeed(source || 'default');
  }

  function saveCredentials() {
    try {
      localStorage.setItem(CRED_STORAGE_KEY, JSON.stringify(credState));
    } catch (_) {}
    syncSeedFromCredentials();
  }

  function maskSecret(value) {
    if (!value) return '';
    if (value.length <= 8) return '•'.repeat(value.length);
    return `${value.slice(0, 4)}${'•'.repeat(10)}${value.slice(-4)}`;
  }

  const EYE_OPEN =
    '<svg viewBox="0 0 16 16"><path d="M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8Z"/><circle cx="8" cy="8" r="2"/></svg>';
  const EYE_OFF =
    '<svg viewBox="0 0 16 16"><path d="M1.5 8S4 3.5 8 3.5c1 0 1.9.3 2.7.7M14.5 8S12 12.5 8 12.5c-1 0-1.9-.3-2.7-.7"/><path d="M2.5 2.5l11 11"/></svg>';

  function refreshCredInput(key) {
    const input = document.querySelector(`#page-config [data-env-key="${key}"]`);
    const eye = document.querySelector(`#page-config [data-env-eye="${key}"]`);
    if (!input) return;
    const field = CRED_FIELDS.find((f) => f.key === key);
    const value = credDraft[key] || '';
    if (field.secret) {
      const masked = !credRevealed[key] && value.length > 0;
      input.value = masked ? maskSecret(value) : value;
      input.readOnly = masked;
      input.classList.toggle('is-masked', masked);
      if (eye) {
        eye.innerHTML = credRevealed[key] ? EYE_OFF : EYE_OPEN;
        eye.setAttribute('aria-label', credRevealed[key] ? `Hide ${key}` : `Show ${key}`);
        eye.setAttribute('aria-pressed', credRevealed[key] ? 'true' : 'false');
      }
    } else {
      input.value = value;
    }
  }

  // LLM / MODEL / provider keys are only relevant when SERVER_URL is "local"
  function updateCredVisibility() {
    if (!credentialsList) return;
    const isLocal = (credDraft.SERVER_URL || '').trim().toLowerCase() === 'local';
    document.querySelectorAll('#page-config [data-local-only]').forEach((row) => {
      row.hidden = !isLocal;
    });
  }

  function renderCredentials() {
    if (!credentialsList) return;
    credentialsList.innerHTML = '';
    if (credentialsSecrets) credentialsSecrets.innerHTML = '';
    CRED_FIELDS.forEach(({ key, secret, localOnly }) => {
      const row = document.createElement('div');
      row.className = 'subpage-row';
      if (localOnly) row.setAttribute('data-local-only', 'true');

      const label = document.createElement('span');
      label.className = 'row-label env-key-label';
      label.textContent = key;

      const cluster = document.createElement('div');
      cluster.className = 'cred-control';

      const input = document.createElement('input');
      input.type = 'text';
      input.className = 'linear-input cred-input';
      input.setAttribute('data-env-key', key);
      input.spellcheck = false;
      input.autocomplete = 'off';
      input.placeholder = secret ? 'not set' : '';
      input.addEventListener('input', () => {
        credDraft[key] = input.value.trim();
        updateCredDirty();
        if (key === 'SERVER_URL') updateCredVisibility();
      });
      cluster.appendChild(input);

      if (secret) {
        // Auto-hide as soon as the field loses focus (also masks freshly typed values)
        input.addEventListener('blur', () => {
          credRevealed[key] = false;
          refreshCredInput(key);
        });

        const eye = document.createElement('button');
        eye.type = 'button';
        eye.className = 'cred-eye';
        eye.setAttribute('data-env-eye', key);
        // Keep focus in the field so pressing the eye doesn't trigger the blur auto-hide first
        eye.addEventListener('mousedown', (e) => e.preventDefault());
        eye.addEventListener('click', () => {
          credRevealed[key] = !credRevealed[key];
          refreshCredInput(key);
        });
        cluster.appendChild(eye);
      }

      row.appendChild(label);
      row.appendChild(cluster);
      (secret && credentialsSecrets ? credentialsSecrets : credentialsList).appendChild(row);
      refreshCredInput(key);
    });
    updateCredVisibility();
  }

  function parseEnv(text) {
    const out = {};
    String(text || '')
      .split(/\r?\n/)
      .forEach((line) => {
        const trimmed = line.trim();
        if (!trimmed || trimmed.startsWith('#')) return;
        const idx = trimmed.indexOf('=');
        if (idx < 1) return;
        const k = trimmed.slice(0, idx).trim().replace(/^export\s+/, '');
        let v = trimmed.slice(idx + 1).trim();
        if ((v.startsWith('"') && v.endsWith('"')) || (v.startsWith("'") && v.endsWith("'"))) {
          v = v.slice(1, -1);
        }
        out[k] = v;
      });
    return out;
  }

  function applyEnvText(text) {
    const parsed = parseEnv(text);
    CRED_FIELDS.forEach(({ key }) => {
      if (Object.prototype.hasOwnProperty.call(parsed, key)) {
        credDraft[key] = parsed[key];
        credRevealed[key] = false;
      }
    });
    renderCredentials();
    updateCredDirty();
  }

  loadCredentials();
  renderCredentials();
  syncSeedFromCredentials();
  updateCredDirty();

  // Floating Save / Cancel — nothing is stored until Save is pressed
  document.getElementById('btnSaveCreds')?.addEventListener('click', () => {
    CRED_FIELDS.forEach(({ key }) => {
      credState[key] = credDraft[key] || '';
      credRevealed[key] = false;
    });
    saveCredentials();
    renderCredentials();
    updateCredDirty();
  });

  document.getElementById('btnCancelCreds')?.addEventListener('click', () => {
    CRED_FIELDS.forEach(({ key }) => {
      credDraft[key] = credState[key];
      credRevealed[key] = false;
    });
    renderCredentials();
    updateCredDirty();
  });

  document.getElementById('btnImportEnv')?.addEventListener('click', () => {
    envImportPanel?.classList.toggle('hidden');
    if (envImportText) envImportText.focus();
  });

  document.getElementById('btnCancelEnv')?.addEventListener('click', () => {
    if (envImportText) envImportText.value = '';
    envImportPanel?.classList.add('hidden');
  });

  document.getElementById('btnApplyEnv')?.addEventListener('click', () => {
    applyEnvText(envImportText?.value || '');
    if (envImportText) envImportText.value = '';
    envImportPanel?.classList.add('hidden');
  });

  document.getElementById('btnClearCreds')?.addEventListener('click', () => {
    CRED_FIELDS.forEach(({ key, def }) => {
      credDraft[key] = def;
      credRevealed[key] = false;
    });
    renderCredentials();
    updateCredDirty();
  });

  // Public read access for the future app integration
  window.CheatingMommyLauncher = window.CheatingMommyLauncher || {};
  window.CheatingMommyLauncher.getCredentials = () => ({ ...credState });
  window.CheatingMommyLauncher.getSettings = () => ({ ...settingsState });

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
