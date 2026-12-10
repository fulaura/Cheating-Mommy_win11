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
    runAsAdmin: false,
    hideCapture: false,
    hideTray: false,
  };

  function loadSettings() {
    try {
      const saved = JSON.parse(localStorage.getItem(SETTINGS_STORAGE_KEY) || '{}');
      if (typeof saved.loadingMenu === 'boolean') settingsState.loadingMenu = saved.loadingMenu;
      if (typeof saved.closeLauncherOnRun === 'boolean') settingsState.closeLauncherOnRun = saved.closeLauncherOnRun;
      if (typeof saved.runAsAdmin === 'boolean') settingsState.runAsAdmin = saved.runAsAdmin;
      if (typeof saved.hideCapture === 'boolean') settingsState.hideCapture = saved.hideCapture;
      if (typeof saved.hideTray === 'boolean') settingsState.hideTray = saved.hideTray;
    } catch (_) {}
  }

  function saveSettings() {
    try {
      localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(settingsState));
    } catch (_) {}
    if (window.pywebview && window.pywebview.api && window.pywebview.api.apply_launcher_settings) {
      window.pywebview.api.apply_launcher_settings(settingsState);
    }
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
    if (typeof refreshRulesVisualizer === 'function') refreshRulesVisualizer();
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
    if (typeof refreshRulesVisualizer === 'function') refreshRulesVisualizer();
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
    const appId = card.getAttribute('data-app');
    const isActive = card.classList.toggle('active');
    const statusEl = card.querySelector('.card-status');
    if (statusEl) {
      statusEl.textContent = isActive ? 'Running' : getIdleStatusLabel(card, statusEl);
    }

    if (isActive) {
      if (window.pywebview && window.pywebview.api && appId) {
        window.pywebview.api.launch_app(appId, Boolean(settingsState.runAsAdmin)).then((res) => {
          if (!res || !res.success) {
            console.warn('Launch warning:', res);
            card.classList.remove('active');
            if (statusEl) statusEl.textContent = getIdleStatusLabel(card, statusEl);
            return;
          }
          if (settingsState.closeLauncherOnRun) {
            window.pywebview.api.minimize_window();
          }
        }).catch((err) => {
          console.error('Launch failed:', err);
          card.classList.remove('active');
          if (statusEl) statusEl.textContent = getIdleStatusLabel(card, statusEl);
        });
      } else if (settingsState.closeLauncherOnRun) {
        document.body.classList.add('minimized');
        setTimeout(() => {
          document.body.classList.remove('minimized');
        }, 900);
      }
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
    if (window.pywebview && window.pywebview.api) {
      window.pywebview.api.toggle_maximize().then((isMax) => {
        document.body.classList.toggle('is-maximized', Boolean(isMax));
      });
    } else {
      const isFramed = document.body.classList.toggle('framed-preview');
      if (chkFramed) chkFramed.checked = isFramed;
    }
  });

  btnMinimize?.addEventListener('click', () => {
    if (window.pywebview && window.pywebview.api) {
      window.pywebview.api.minimize_window();
    } else {
      document.body.classList.add('minimized');
      setTimeout(() => {
        document.body.classList.remove('minimized');
      }, 900);
    }
  });

  btnClose?.addEventListener('click', () => {
    if (window.pywebview && window.pywebview.api) {
      window.pywebview.api.close_window();
    } else {
      appCards.forEach((c) => {
        c.classList.remove('active');
        const statusEl = c.querySelector('.card-status');
        if (statusEl) statusEl.textContent = getIdleStatusLabel(c, statusEl);
      });
      navigateTo('home');
      if (settingsState.loadingMenu) {
        runScreensaver();
      }
    }
  });

  // Native window resizing for frameless window via PointerCapture + SetWindowPos
  let isResizingWindow = false;
  let resizeStartPos = { x: 0, y: 0 };
  let resizeStartRect = null;
  let resizeDirection = null;
  let resizeRafId = null;
  let pendingBounds = null;

  document.querySelectorAll('.resize-handle').forEach((handle) => {
    handle.addEventListener('pointerdown', async (e) => {
      if (e.button !== 0) return; // Left click only
      if (!window.pywebview || !window.pywebview.api) return;

      e.preventDefault();
      e.stopPropagation();

      const dir = handle.getAttribute('data-direction');
      if (!dir) return;

      try {
        handle.setPointerCapture(e.pointerId);
      } catch (_) {}

      isResizingWindow = true;
      resizeDirection = dir;
      resizeStartPos = { x: e.screenX, y: e.screenY };

      try {
        if (window.pywebview.api.get_window_bounds) {
          resizeStartRect = await window.pywebview.api.get_window_bounds();
        }
      } catch (err) {
        console.error('Failed to get window bounds:', err);
      }
    });

    handle.addEventListener('pointermove', (e) => {
      if (!isResizingWindow || !resizeStartRect) return;
      e.preventDefault();

      const dx = e.screenX - resizeStartPos.x;
      const dy = e.screenY - resizeStartPos.y;

      const minW = 900;
      const minH = 560;

      let newX = resizeStartRect.x;
      let newY = resizeStartRect.y;
      let newW = resizeStartRect.w;
      let newH = resizeStartRect.h;

      if (resizeDirection.includes('right')) {
        newW = Math.max(minW, Math.round(resizeStartRect.w + dx));
      } else if (resizeDirection.includes('left')) {
        newW = Math.max(minW, Math.round(resizeStartRect.w - dx));
        newX = Math.round(resizeStartRect.x + (resizeStartRect.w - newW));
      }

      if (resizeDirection.includes('bottom')) {
        newH = Math.max(minH, Math.round(resizeStartRect.h + dy));
      } else if (resizeDirection.includes('top')) {
        newH = Math.max(minH, Math.round(resizeStartRect.h - dy));
        newY = Math.round(resizeStartRect.y + (resizeStartRect.h - newH));
      }

      pendingBounds = { x: newX, y: newY, w: newW, h: newH };

      if (!resizeRafId) {
        resizeRafId = requestAnimationFrame(() => {
          resizeRafId = null;
          if (pendingBounds && window.pywebview && window.pywebview.api && window.pywebview.api.set_window_bounds) {
            window.pywebview.api.set_window_bounds(
              pendingBounds.x,
              pendingBounds.y,
              pendingBounds.w,
              pendingBounds.h
            );
          }
        });
      }
    });

    const stopResize = (e) => {
      if (isResizingWindow) {
        isResizingWindow = false;
        resizeStartRect = null;
        resizeDirection = null;
        if (resizeRafId) {
          cancelAnimationFrame(resizeRafId);
          resizeRafId = null;
        }
        if (pendingBounds && window.pywebview && window.pywebview.api && window.pywebview.api.set_window_bounds) {
          window.pywebview.api.set_window_bounds(
            pendingBounds.x,
            pendingBounds.y,
            pendingBounds.w,
            pendingBounds.h
          );
          pendingBounds = null;
        }
        try {
          handle.releasePointerCapture(e.pointerId);
        } catch (_) {}
      }
    };

    handle.addEventListener('pointerup', stopResize);
    handle.addEventListener('pointercancel', stopResize);
  });

  // Native window dragging on titlebar
  const titlebarEl = document.querySelector('.titlebar');
  titlebarEl?.addEventListener('mousedown', (e) => {
    if (e.button !== 0) return;
    if (e.target.closest('button, input, a, .nav-icon-btn, .win-control')) return;
    if (window.pywebview && window.pywebview.api && window.pywebview.api.start_drag) {
      e.preventDefault();
      window.pywebview.api.start_drag();
    }
  });

  // 6a. Settings Page: Launcher Controls & Tri-State Invisible Mode
  const chkCloseOnRun = document.getElementById('chkCloseOnRun');
  const chkRunAsAdmin = document.getElementById('chkRunAsAdmin');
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
    if (chkRunAsAdmin) chkRunAsAdmin.checked = Boolean(settingsState.runAsAdmin);
    if (chkHideCapture) chkHideCapture.checked = settingsState.hideCapture;
    if (chkHideTray) chkHideTray.checked = settingsState.hideTray;
    updateInvisibleMasterUI();
    if (window.pywebview && window.pywebview.api && window.pywebview.api.apply_launcher_settings) {
      window.pywebview.api.apply_launcher_settings(settingsState);
    }

    chkCloseOnRun?.addEventListener('change', () => {
      settingsState.closeLauncherOnRun = chkCloseOnRun.checked;
      saveSettings();
    });

    chkRunAsAdmin?.addEventListener('change', () => {
      settingsState.runAsAdmin = chkRunAsAdmin.checked;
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
    { key: 'SERVER_URL', secret: false, def: '', placeholder: 'default server' },
    { key: 'LLM', secret: false, def: 'deepseek', localOnly: true },
    { key: 'MODEL', secret: false, def: 'deepseek-flash', localOnly: true },
    { key: 'ACCESS_KEY', secret: true, def: '' },
    { key: 'API_KEY', secret: true, def: '', customServerOnly: true, placeholder: 'default server key' },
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

  // Helper functions for nested object property access
  function getNestedValue(obj, path) {
    if (!obj || !path) return undefined;
    return path.split('.').reduce((acc, part) => (acc ? acc[part] : undefined), obj);
  }

  function setNestedValue(obj, path, val) {
    if (!obj || !path) return;
    const parts = path.split('.');
    let curr = obj;
    for (let i = 0; i < parts.length - 1; i++) {
      const p = parts[i];
      if (curr[p] === undefined || curr[p] === null || typeof curr[p] !== 'object') {
        curr[p] = {};
      }
      curr = curr[p];
    }
    const lastKey = parts[parts.length - 1];
    if (Array.isArray(curr)) {
      curr[parseInt(lastKey, 10)] = val;
    } else {
      curr[lastKey] = val;
    }
  }

  // --- 1. Rules State (mouse, ocr, device) ---
  const RULES_STORAGE_KEY = 'cm_rules_config_v1';
  const DEFAULT_RULES = {
    mouse: {
      smooth: true,
      duration: [0.28, 0.45],
      steps: [20, 80],
      curve_strength: [20, 80],
      speed: 0,
      path_mode: 'indirect',
      jitter: [0, 5]
    },
    ocr: {
      config: '',
      mode: 'chunk',
      x_thresh: 20,
      y_thresh: 4,
      group_y_thresh: 35,
      crop_bbox: [],
      crop_clamp: true
    },
    device: {
      active: true,
      save_photo: true,
      save_dir: 'device/captures',
      save_session_log: 'device/logs',
      device_context: ''
    },
    typing: {
      wpm: [55, 80],
      dwell_ms: [40, 85],
      typo_rate: 0.015,
      word_mistake_rate: 0.06,
      punctuation_pause_ms: [120, 280],
      word_pause_ms: [35, 110],
      guided_typing: false,
      save_to_clipboard: false
    }
  };

  let rulesState = JSON.parse(JSON.stringify(DEFAULT_RULES));
  let rulesDraft = JSON.parse(JSON.stringify(DEFAULT_RULES));

  function loadRules() {
    try {
      const raw = localStorage.getItem(RULES_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        rulesState = {
          mouse: { ...DEFAULT_RULES.mouse, ...(parsed.mouse || {}) },
          ocr: { ...DEFAULT_RULES.ocr, ...(parsed.ocr || {}) },
          device: { ...DEFAULT_RULES.device, ...(parsed.device || {}) },
          typing: { ...DEFAULT_RULES.typing, ...(parsed.typing || {}) }
        };
      }
    } catch (_) {
      rulesState = JSON.parse(JSON.stringify(DEFAULT_RULES));
    }
    rulesDraft = JSON.parse(JSON.stringify(rulesState));
  }

  function saveRules() {
    try {
      localStorage.setItem(RULES_STORAGE_KEY, JSON.stringify(rulesState));
    } catch (_) {}
  }

  function renderRules() {
    document.querySelectorAll('#config-tab-rules [data-rules-path]').forEach((el) => {
      const path = el.getAttribute('data-rules-path');
      const val = getNestedValue(rulesDraft, path);
      if (el.type === 'checkbox') {
        el.checked = Boolean(val);
      } else if (path.endsWith('crop_bbox')) {
        el.value = Array.isArray(val) && val.length ? JSON.stringify(val) : '';
      } else if (val !== undefined) {
        el.value = val;
      }
    });
  }

  // --- 2. Bindings State (hotkeys & external_triggers) ---
  const BINDINGS_STORAGE_KEY = 'cm_bindings_config_v1';
  const EXT_TRIGGERS_STORAGE_KEY = 'cm_external_triggers_v1';
  const ACTION_KEYS_LIST = ['toggle_commands', 'window_visibility', 'answer_key', 'copy_key', 'type_key', 'info_key', 'context_key'];
  const DEFAULT_RELAY_URL = 'https://telegram-bot-tzmixqkmzq-ew.a.run.app';
  const DEFAULT_BINDINGS = {
    toggle_commands: 'l',
    window_visibility: 'k',
    turned_on_by_default: true,
    visible_by_default: false,
    answer_key: 'p',
    copy_key: 'o',
    type_key: 't',
    info_key: 'i',
    context_key: ';'
  };
  const DEFAULT_EXT_TRIGGERS = {
    actions: {
      toggle_commands: { direct: false, server: false },
      window_visibility: { direct: false, server: false },
      answer_key: { direct: false, server: false },
      copy_key: { direct: false, server: false },
      type_key: { direct: false, server: false },
      info_key: { direct: false, server: false },
      context_key: { direct: false, server: false }
    },
    direct: { port: 8765, auto_close_qr: true },
    server: { url: DEFAULT_RELAY_URL }
  };
  let detectedLanIp = '127.0.0.1';
  const MOUSE_ALIAS_MAP = {
    'mouse 1': 'left',
    mouse1: 'left',
    m1: 'left',
    'mouse 2': 'right',
    mouse2: 'right',
    m2: 'right',
    'mouse 3': 'middle',
    mouse3: 'middle',
    m3: 'middle',
    'mouse 4': 'x1',
    mouse4: 'x1',
    m4: 'x1',
    'mouse 5': 'x2',
    mouse5: 'x2',
    m5: 'x2',
  };

  let bindingsState = { ...DEFAULT_BINDINGS };
  let bindingsDraft = { ...DEFAULT_BINDINGS };
  let extTriggersState = JSON.parse(JSON.stringify(DEFAULT_EXT_TRIGGERS));
  let extTriggersDraft = JSON.parse(JSON.stringify(DEFAULT_EXT_TRIGGERS));
  let listeningActionKey = null;
  let selectedMouseClickMode = 'single';

  function normalizeExternalTriggers(obj) {
    const src = obj && typeof obj === 'object' ? obj : {};
    const out = JSON.parse(JSON.stringify(DEFAULT_EXT_TRIGGERS));
    const srcActions = src.actions && typeof src.actions === 'object' ? src.actions : {};
    ACTION_KEYS_LIST.forEach((k) => {
      const a = srcActions[k];
      if (a && typeof a === 'object') {
        out.actions[k] = { direct: Boolean(a.direct), server: Boolean(a.server) };
      }
    });
    if (src.direct && typeof src.direct === 'object') {
      const port = parseInt(src.direct.port, 10);
      out.direct.port = Number.isFinite(port) && port >= 1024 && port <= 65535 ? port : 8765;
      out.direct.auto_close_qr = src.direct.auto_close_qr !== false;
    }
    if (src.server && typeof src.server === 'object') {
      const rawUrl = typeof src.server.url === 'string' ? src.server.url.trim() : '';
      out.server.url = rawUrl || DEFAULT_RELAY_URL;
    }
    return out;
  }

  function normalizeBindingValue(val) {
    if (typeof val !== 'string') return val;
    const raw = val.trim().toLowerCase();
    if (!raw) return '';
    const parts = raw.split('+').map((p) => p.trim()).filter(Boolean);
    const mods = new Set(['ctrl', 'control', 'alt', 'menu', 'shift', 'win', 'cmd', 'super']);
    const normalized = parts.map((p) => {
      if (mods.has(p)) return p;
      let prefix = '';
      let base = p;
      for (const pref of ['double_', 'double ', 'triple_', 'triple ']) {
        if (base.startsWith(pref)) {
          prefix = `${pref.trim().replace(/_$/, '')}_`;
          base = base.slice(pref.length).trim();
          break;
        }
      }
      base = MOUSE_ALIAS_MAP[base] || base;
      return `${prefix}${base}`;
    });
    return normalized.join('+');
  }

  function normalizeBindingsMap(obj) {
    if (!obj || typeof obj !== 'object') return {};
    const out = { ...obj };
    ['toggle_commands', 'window_visibility', 'answer_key', 'copy_key', 'type_key', 'info_key', 'context_key'].forEach((k) => {
      if (typeof out[k] === 'string') {
        out[k] = normalizeBindingValue(out[k]);
      }
    });
    return out;
  }

  function applyMouseClickMode(baseBtn) {
    if (selectedMouseClickMode === 'double') return `double_${baseBtn}`;
    if (selectedMouseClickMode === 'triple') return `triple_${baseBtn}`;
    return baseBtn;
  }

  function formatBindingDisplay(val) {
    if (!val || String(val).trim().toLowerCase() === 'none') return 'None';
    return String(val).replace(/_/g, ' ').toUpperCase();
  }

  function updateMouseModeUI() {
    document.querySelectorAll('.mouse-mode-btn').forEach((btn) => {
      const mode = btn.getAttribute('data-mouse-mode');
      const isActive = mode === selectedMouseClickMode;
      btn.classList.toggle('active', isActive);
      btn.setAttribute('aria-pressed', isActive ? 'true' : 'false');
    });

    const modeLabel =
      selectedMouseClickMode === 'double'
        ? 'Double '
        : selectedMouseClickMode === 'triple'
          ? 'Triple '
          : '';
    document.querySelectorAll('.mouse-chip-btn').forEach((chip) => {
      const baseBtn = chip.getAttribute('data-mouse-bind');
      const baseLabel = chip.getAttribute('data-mouse-label') || baseBtn;
      if (baseBtn) {
        chip.title = `Assign ${modeLabel}${baseLabel} (${applyMouseClickMode(baseBtn)})`;
      }
    });
  }

  function loadBindings() {
    try {
      const raw = localStorage.getItem(BINDINGS_STORAGE_KEY);
      if (raw) {
        bindingsState = normalizeBindingsMap({ ...DEFAULT_BINDINGS, ...JSON.parse(raw) });
      }
    } catch (_) {
      bindingsState = { ...DEFAULT_BINDINGS };
    }
    bindingsDraft = { ...bindingsState };
    try {
      const rawExt = localStorage.getItem(EXT_TRIGGERS_STORAGE_KEY);
      extTriggersState = rawExt ? normalizeExternalTriggers(JSON.parse(rawExt)) : normalizeExternalTriggers(DEFAULT_EXT_TRIGGERS);
    } catch (_) {
      extTriggersState = normalizeExternalTriggers(DEFAULT_EXT_TRIGGERS);
    }
    extTriggersDraft = normalizeExternalTriggers(extTriggersState);
  }

  function saveBindings() {
    try {
      localStorage.setItem(BINDINGS_STORAGE_KEY, JSON.stringify(bindingsState));
      localStorage.setItem(EXT_TRIGGERS_STORAGE_KEY, JSON.stringify(extTriggersState));
    } catch (_) {}
  }

  function renderExternalTriggerSettings() {
    let anyDirect = false;
    let anyServer = false;
    ACTION_KEYS_LIST.forEach((k) => {
      const act = extTriggersDraft.actions?.[k] || {};
      if (act.direct) anyDirect = true;
      if (act.server) anyServer = true;
    });

    document.querySelectorAll('[data-ext-direct]').forEach((btn) => {
      const k = btn.getAttribute('data-ext-direct');
      const active = Boolean(extTriggersDraft.actions?.[k]?.direct);
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    });

    document.querySelectorAll('[data-ext-server]').forEach((btn) => {
      const k = btn.getAttribute('data-ext-server');
      const active = Boolean(extTriggersDraft.actions?.[k]?.server);
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-pressed', active ? 'true' : 'false');
    });

    const sec = document.getElementById('externalTriggersSection');
    const dirCard = document.getElementById('extDirectCard');
    const srvCard = document.getElementById('extServerCard');
    if (sec) sec.classList.toggle('hidden', !anyDirect && !anyServer);
    if (dirCard) dirCard.classList.toggle('hidden', !anyDirect);
    if (srvCard) srvCard.classList.toggle('hidden', !anyServer);

    const portInp = document.getElementById('ext_direct_port');
    if (portInp && document.activeElement !== portInp) {
      portInp.value = extTriggersDraft.direct?.port ?? 8765;
    }
    const autoChk = document.getElementById('ext_direct_autoclose');
    if (autoChk) autoChk.checked = extTriggersDraft.direct?.auto_close_qr !== false;

    const prevEl = document.getElementById('extDirectPreview');
    if (prevEl) {
      const portVal = extTriggersDraft.direct?.port ?? 8765;
      prevEl.textContent = `http://${detectedLanIp}:${portVal}`;
    }

    const srvInp = document.getElementById('ext_server_url');
    if (srvInp && document.activeElement !== srvInp) {
      srvInp.value = extTriggersDraft.server?.url || DEFAULT_RELAY_URL;
    }
  }

  function renderBindings() {
    const chkTurned = document.getElementById('bind_turned_on_by_default');
    if (chkTurned) chkTurned.checked = Boolean(bindingsDraft.turned_on_by_default);
    const chkVis = document.getElementById('bind_visible_by_default');
    if (chkVis) chkVis.checked = Boolean(bindingsDraft.visible_by_default);

    document.querySelectorAll('.hotkey-pill-btn').forEach((btn) => {
      const key = btn.getAttribute('data-action-key');
      const valSpan = btn.querySelector('.hotkey-val') || btn;
      const isListening = listeningActionKey === key;
      btn.classList.toggle('listening', isListening);
      if (isListening) {
        valSpan.textContent = 'Press key / mouse...';
      } else {
        valSpan.textContent = formatBindingDisplay(bindingsDraft[key]);
      }
    });

    renderExternalTriggerSettings();
  }

  // --- 3. Appearance State (ui, hint, context_window) ---
  const APPEARANCE_STORAGE_KEY = 'cm_appearance_config_v1';
  const DEFAULT_APPEARANCE = {
    ui: {
      window_pos: 'mouse-(200, -160)',
      window_size: [420, 260],
      transparency: 1.0,
      background_color: '#ffffff',
      border_color: '#ffffff',
      border_thickness: 2,
      header_visible: false,
      logs: {
        history_max: 10,
        size: 11,
        text_color: '#000000',
        action_log: true
      }
    },
    hint: {
      visible: true,
      color: '#111111',
      size: 9
    },
    context_window: {
      rectangle_opacity: 0.35,
      rectangle_thickness: 1,
      button_size: 9,
      button_opacity: 0.8
    }
  };

  let appearanceState = JSON.parse(JSON.stringify(DEFAULT_APPEARANCE));
  let appearanceDraft = JSON.parse(JSON.stringify(DEFAULT_APPEARANCE));

  function loadAppearance() {
    try {
      const raw = localStorage.getItem(APPEARANCE_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        appearanceState = {
          ui: {
            ...DEFAULT_APPEARANCE.ui,
            ...(parsed.ui || {}),
            logs: { ...DEFAULT_APPEARANCE.ui.logs, ...((parsed.ui && parsed.ui.logs) || {}) }
          },
          hint: { ...DEFAULT_APPEARANCE.hint, ...(parsed.hint || {}) },
          context_window: { ...DEFAULT_APPEARANCE.context_window, ...(parsed.context_window || {}) }
        };
      }
    } catch (_) {
      appearanceState = JSON.parse(JSON.stringify(DEFAULT_APPEARANCE));
    }
    appearanceDraft = JSON.parse(JSON.stringify(appearanceState));
  }

  function saveAppearance() {
    try {
      localStorage.setItem(APPEARANCE_STORAGE_KEY, JSON.stringify(appearanceState));
    } catch (_) {}
  }

  function renderAppearance() {
    document.querySelectorAll('#config-tab-appearance [data-appearance-path]').forEach((el) => {
      const path = el.getAttribute('data-appearance-path');
      const val = getNestedValue(appearanceDraft, path);
      if (el.type === 'checkbox') {
        el.checked = Boolean(val);
      } else if (val !== undefined) {
        el.value = val;
      }
    });

    const transEl = document.getElementById('app_ui_transparency_val');
    if (transEl) transEl.textContent = Number(appearanceDraft.ui?.transparency ?? 1).toFixed(2);
    const rectOpEl = document.getElementById('app_cw_rectangle_opacity_val');
    if (rectOpEl) rectOpEl.textContent = Number(appearanceDraft.context_window?.rectangle_opacity ?? 0.35).toFixed(2);
    const btnOpEl = document.getElementById('app_cw_button_opacity_val');
    if (btnOpEl) btnOpEl.textContent = Number(appearanceDraft.context_window?.button_opacity ?? 0.8).toFixed(2);

    const bgPick = document.getElementById('app_ui_bg_color_pick');
    if (bgPick && appearanceDraft.ui?.background_color) bgPick.value = appearanceDraft.ui.background_color;
    const borderPick = document.getElementById('app_ui_border_color_pick');
    if (borderPick && appearanceDraft.ui?.border_color) borderPick.value = appearanceDraft.ui.border_color;
    const logPick = document.getElementById('app_ui_logs_color_pick');
    if (logPick && appearanceDraft.ui?.logs?.text_color) logPick.value = appearanceDraft.ui.logs.text_color;
    const hintPick = document.getElementById('app_hint_color_pick');
    if (hintPick && appearanceDraft.hint?.color) hintPick.value = appearanceDraft.hint.color;
  }

  // --- Dirty State & Universal Save / Cancel across ALL Config Tabs ---
  function isCredDirty() {
    return CRED_FIELDS.some(({ key }) => (credDraft[key] || '') !== (credState[key] || ''));
  }

  function isTabDirty(tabId) {
    if (tabId === 'credentials') return isCredDirty();
    if (tabId === 'rules') return JSON.stringify(rulesDraft) !== JSON.stringify(rulesState);
    if (tabId === 'bindings') {
      return (
        JSON.stringify(bindingsDraft) !== JSON.stringify(bindingsState) ||
        JSON.stringify(extTriggersDraft) !== JSON.stringify(extTriggersState)
      );
    }
    if (tabId === 'appearance') return JSON.stringify(appearanceDraft) !== JSON.stringify(appearanceState);
    return false;
  }

  function getDirtyTabs() {
    return ['credentials', 'rules', 'bindings', 'appearance'].filter(isTabDirty);
  }

  function isAnyConfigDirty() {
    return getDirtyTabs().length > 0;
  }

  function updateCredDirty() {
    const dirtyTabs = getDirtyTabs();
    const hasDirty = dirtyTabs.length > 0;
    credSaveBar?.classList.toggle('visible', hasDirty);
    document.body.classList.toggle('has-unsaved-config', hasDirty);

    const saveBarText = credSaveBar?.querySelector('.cred-savebar-text');
    if (saveBarText) {
      if (dirtyTabs.length > 1) {
        saveBarText.textContent = `Unsaved changes (${dirtyTabs.join(', ')})`;
      } else {
        saveBarText.textContent = 'Unsaved changes';
      }
    }

    document.querySelectorAll('.config-tab-btn').forEach((btn) => {
      const tabId = btn.getAttribute('data-config-tab');
      btn.classList.toggle('has-unsaved', dirtyTabs.includes(tabId));
    });

    document.querySelectorAll('.config-root-branch').forEach((branch) => {
      const tabId = branch.getAttribute('data-root-target');
      branch.classList.toggle('has-unsaved', dirtyTabs.includes(tabId));
    });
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

    if (tabId === 'rules') renderRules();
    else if (tabId === 'bindings') renderBindings();
    else if (tabId === 'appearance') renderAppearance();
    else if (tabId === 'credentials') renderCredentials();

    updateCredDirty();
    if (typeof refreshRulesVisualizer === 'function') refreshRulesVisualizer();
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

  let activeDevKeyHash = '__CM_DEV_KEY_HASH__';

  function sha256Hex(str) {
    const utf8 = unescape(encodeURIComponent(String(str || '')));
    const bytes = [];
    for (let i = 0; i < utf8.length; i++) bytes.push(utf8.charCodeAt(i));
    bytes.push(0x80);
    while ((bytes.length % 64) !== 56) bytes.push(0);
    const bitLen = utf8.length * 8;
    const hiLen = Math.floor(bitLen / 4294967296);
    const loLen = bitLen >>> 0;
    bytes.push((hiLen >>> 24) & 0xff, (hiLen >>> 16) & 0xff, (hiLen >>> 8) & 0xff, hiLen & 0xff);
    bytes.push((loLen >>> 24) & 0xff, (loLen >>> 16) & 0xff, (loLen >>> 8) & 0xff, loLen & 0xff);

    const K = [
      0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
      0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
      0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
      0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
      0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
      0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
      0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
      0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
    ];
    let H = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    const ror = (n, b) => (n >>> b) | (n << (32 - b));

    for (let off = 0; off < bytes.length; off += 64) {
      const W = new Array(64);
      for (let t = 0; t < 16; t++) {
        W[t] = (bytes[off + t * 4] << 24) | (bytes[off + t * 4 + 1] << 16) | (bytes[off + t * 4 + 2] << 8) | bytes[off + t * 4 + 3];
      }
      for (let t = 16; t < 64; t++) {
        const s0 = ror(W[t - 15], 7) ^ ror(W[t - 15], 18) ^ (W[t - 15] >>> 3);
        const s1 = ror(W[t - 2], 17) ^ ror(W[t - 2], 19) ^ (W[t - 2] >>> 10);
        W[t] = (W[t - 16] + s0 + W[t - 7] + s1) | 0;
      }
      let [a, b, c, d, e, f, g, h] = H;
      for (let t = 0; t < 64; t++) {
        const S1 = ror(e, 6) ^ ror(e, 11) ^ ror(e, 25);
        const ch = (e & f) ^ ((~e) & g);
        const temp1 = (h + S1 + ch + K[t] + W[t]) | 0;
        const S0 = ror(a, 2) ^ ror(a, 13) ^ ror(a, 22);
        const maj = (a & b) ^ (a & c) ^ (b & c);
        const temp2 = (S0 + maj) | 0;
        h = g; g = f; f = e; e = (d + temp1) | 0;
        d = c; c = b; b = a; a = (temp1 + temp2) | 0;
      }
      H = [
        (H[0] + a) | 0, (H[1] + b) | 0, (H[2] + c) | 0, (H[3] + d) | 0,
        (H[4] + e) | 0, (H[5] + f) | 0, (H[6] + g) | 0, (H[7] + h) | 0
      ];
    }
    return H.map((x) => (x >>> 0).toString(16).padStart(8, '0')).join('');
  }

  function isLocalModeUnlocked(urlVal, accessKeyVal) {
    const isLocalUrl = (urlVal || '').trim().toLowerCase() === 'local';
    if (!isLocalUrl) return false;
    const key = (accessKeyVal || '').trim();
    if (!key || !activeDevKeyHash || activeDevKeyHash.startsWith('__')) return false;
    return sha256Hex(key) === activeDevKeyHash;
  }

  // Branch seed is bound to the configured API/access credential.
  // The key itself is never displayed; only its derived seed code is.
  function syncSeedFromCredentials() {
    const source = (
      credState.ACCESS_KEY ||
      credState.DEEPSEEK_API_KEY ||
      credState.GEMINI_API_KEY ||
      credState.API_KEY ||
      ''
    ).trim();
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

  // LLM / MODEL / provider keys are only shown when SERVER_URL is "local" AND ACCESS_KEY matches developer key
  // API_KEY is only shown when a custom remote SERVER_URL is entered (not empty and not "local")
  function updateCredVisibility() {
    if (!credentialsList) return;
    const rawUrl = (credDraft.SERVER_URL || '').trim();
    const isCustomServer = rawUrl.length > 0 && rawUrl.toLowerCase() !== 'local';
    const unlocked = isLocalModeUnlocked(credDraft.SERVER_URL, credDraft.ACCESS_KEY);
    document.querySelectorAll('#page-config [data-local-only]').forEach((row) => {
      row.hidden = !unlocked;
    });
    document.querySelectorAll('#page-config [data-custom-server-only]').forEach((row) => {
      row.hidden = !isCustomServer;
    });
  }

  function renderCredentials() {
    if (!credentialsList) return;
    credentialsList.innerHTML = '';
    if (credentialsSecrets) credentialsSecrets.innerHTML = '';
    CRED_FIELDS.forEach(({ key, secret, localOnly, customServerOnly, placeholder }) => {
      const row = document.createElement('div');
      row.className = 'subpage-row';
      if (localOnly) row.setAttribute('data-local-only', 'true');
      if (customServerOnly) row.setAttribute('data-custom-server-only', 'true');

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
      input.placeholder = placeholder || (secret ? 'not set' : '');
      input.addEventListener('input', () => {
        credDraft[key] = input.value.trim();
        updateCredDirty();
        if (key === 'SERVER_URL' || key === 'ACCESS_KEY') updateCredVisibility();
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

  loadRules();
  renderRules();

  loadBindings();
  renderBindings();
  updateMouseModeUI();

  loadAppearance();
  renderAppearance();

  updateCredDirty();

  // --- Rules Listeners ---
  document.querySelectorAll('#config-tab-rules [data-rules-path]').forEach((el) => {
    const path = el.getAttribute('data-rules-path');
    const handler = () => {
      let val;
      if (el.type === 'checkbox') {
        val = el.checked;
      } else if (el.type === 'number') {
        val = el.value === '' ? 0 : (el.step && el.step.includes('.') ? parseFloat(el.value) : parseInt(el.value, 10));
      } else if (path.endsWith('crop_bbox')) {
        try {
          val = el.value.trim() ? JSON.parse(el.value) : [];
        } catch (_) {
          val = [];
        }
      } else {
        val = el.value;
      }
      setNestedValue(rulesDraft, path, val);
      updateCredDirty();
      if (path.startsWith('mouse.')) setVizDomain('mouse');
      else if (path.startsWith('typing.')) setVizDomain('typing');
      else refreshRulesVisualizer();
    };
    el.addEventListener('input', handler);
    el.addEventListener('change', handler);
  });

  document.getElementById('btnResetRules')?.addEventListener('click', () => {
    rulesDraft = JSON.parse(JSON.stringify(DEFAULT_RULES));
    renderRules();
    updateCredDirty();
    refreshRulesVisualizer();
  });

  // --- Rules Live Floating Visualizer (Mouse Curve/Anim & Typing Wave/Live Text) ---
  const VIZ_HIDDEN_KEY = 'cm.rulesVizHidden.v1';
  const vizEl = document.getElementById('rulesVisualizer');
  const vizCanvas = document.getElementById('rulesVizCanvas');
  const vizTextWrap = document.getElementById('rulesVizTextWrap');
  const vizTextOut = document.getElementById('rulesVizTextOutput');
  const vizLiveWpm = document.getElementById('rulesVizLiveWpm');
  const vizMistakeTag = document.getElementById('rulesVizMistakeTag');
  const vizMeta = document.getElementById('rulesVizMeta');
  const vizSubMouseEl = document.getElementById('vizSubMouse');
  const vizSubTypingEl = document.getElementById('vizSubTyping');
  const vizToggleBtn = document.getElementById('btnToggleRulesViz');
  const vizHideBtn = document.getElementById('btnHideRulesViz');
  const vizReplayBtn = document.getElementById('btnReplayRulesViz');

  let vizHidden = false;
  try {
    vizHidden = localStorage.getItem(VIZ_HIDDEN_KEY) === 'true';
  } catch (_) {}

  const vizState = {
    domain: 'mouse',
    mouseSub: 'curve',
    typingSub: 'wave',
    rafId: null,
    textTimer: null,
    animRun: null,
  };

  function parsePairBounds(raw, defLow, defHigh, minLimit, maxLimit) {
    if (Array.isArray(raw) && raw.length >= 2) {
      let a = Number(raw[0]);
      let b = Number(raw[1]);
      if (!Number.isFinite(a)) a = defLow;
      if (!Number.isFinite(b)) b = defHigh;
      if (a > b) [a, b] = [b, a];
      return [Math.max(minLimit, Math.min(maxLimit, a)), Math.max(minLimit, Math.min(maxLimit, b))];
    }
    const single = Array.isArray(raw) ? Number(raw[0]) : Number(raw);
    const val = Number.isFinite(single) ? Math.max(minLimit, Math.min(maxLimit, single)) : defLow;
    return [val, val];
  }

  function isRulesVizActive() {
    return Boolean(vizEl) && currentPage === 'config' && currentConfigTab === 'rules' && !vizHidden;
  }

  function stopRulesVizLoops() {
    if (vizState.rafId) {
      cancelAnimationFrame(vizState.rafId);
      vizState.rafId = null;
    }
    if (vizState.textTimer) {
      clearTimeout(vizState.textTimer);
      vizState.textTimer = null;
    }
  }

  function syncVizCanvasSize() {
    if (!vizCanvas) return null;
    const rect = vizCanvas.getBoundingClientRect();
    const w = Math.max(200, Math.round(rect.width || 278));
    const h = Math.max(120, Math.round(rect.height || 164));
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (vizCanvas.width !== Math.round(w * dpr) || vizCanvas.height !== Math.round(h * dpr)) {
      vizCanvas.width = Math.round(w * dpr);
      vizCanvas.height = Math.round(h * dpr);
    }
    const ctx = vizCanvas.getContext('2d');
    if (ctx) ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, w, h };
  }

  function sampleBezierPath(p0, p1, curvePx, stepsCount, jitterPx, isSmooth, isIndirect) {
    const dx = p1.x - p0.x;
    const dy = p1.y - p0.y;
    const dist = Math.hypot(dx, dy);
    const midX = p0.x + dx * 0.5;
    const midY = p0.y + dy * 0.5;
    const perpX = dist > 0 ? -dy / dist : 0;
    const perpY = dist > 0 ? dx / dist : 0;
    const ctrlX = isIndirect ? midX + perpX * curvePx : midX;
    const ctrlY = isIndirect ? midY + perpY * curvePx : midY;

    if (!isSmooth) {
      return [p0, p1];
    }

    const n = Math.max(2, Math.min(80, Math.round(stepsCount)));
    const pts = [p0];
    for (let i = 1; i <= n; i++) {
      const t = i / n;
      const k = t * t * (3 - 2 * t);
      const inv = 1 - k;
      let sx = inv * inv * p0.x + 2 * inv * k * ctrlX + k * k * p1.x;
      let sy = inv * inv * p0.y + 2 * inv * k * ctrlY + k * k * p1.y;
      if (jitterPx > 0 && i < n) {
        sx += Math.sin(i * 2.7 + curvePx) * jitterPx * 0.7;
        sy += Math.cos(i * 3.1 + curvePx) * jitterPx * 0.7;
      }
      pts.push({ x: sx, y: sy });
    }
    return pts;
  }

  function drawStroke(ctx, pts, color, width, dash) {
    if (!pts.length) return;
    ctx.save();
    ctx.beginPath();
    ctx.moveTo(pts[0].x, pts[0].y);
    for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i].x, pts[i].y);
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.lineCap = 'round';
    ctx.lineJoin = 'round';
    if (dash) ctx.setLineDash(dash);
    ctx.stroke();
    ctx.restore();
  }

  function renderMouseCurve() {
    const sized = syncVizCanvasSize();
    if (!sized || !sized.ctx) return;
    const { ctx, w, h } = sized;
    const m = rulesDraft.mouse || DEFAULT_RULES.mouse;
    const isLight = document.documentElement.getAttribute('data-theme') === 'light';

    ctx.clearRect(0, 0, w, h);

    const gridColor = isLight ? 'rgba(0,0,0,0.055)' : 'rgba(255,255,255,0.05)';
    ctx.strokeStyle = gridColor;
    ctx.lineWidth = 1;
    for (let gx = 28; gx < w; gx += 34) {
      ctx.beginPath();
      ctx.moveTo(gx, 8);
      ctx.lineTo(gx, h - 8);
      ctx.stroke();
    }
    for (let gy = 28; gy < h; gy += 34) {
      ctx.beginPath();
      ctx.moveTo(8, gy);
      ctx.lineTo(w - 8, gy);
      ctx.stroke();
    }

    const p0 = { x: 24, y: h - 22 };
    const p1 = { x: w - 24, y: 22 };
    const [cMin, cMax] = parsePairBounds(m.curve_strength, 20, 80, -300, 300);
    const [sMin, sMax] = parsePairBounds(m.steps, 20, 80, 1, 250);
    const [jMin, jMax] = parsePairBounds(m.jitter, 0, 5, 0, 40);
    const [dMin, dMax] = parsePairBounds(m.duration, 0.28, 0.45, 0.01, 5);
    const isSmooth = m.smooth !== false;
    const isIndirect = String(m.path_mode || 'indirect').toLowerCase() === 'indirect';
    const avgSteps = (sMin + sMax) / 2;
    const cMid = (cMin + cMax) / 2;
    const scale = 0.52;

    if (isSmooth) {
      if (jMax > 0) {
        drawStroke(ctx, sampleBezierPath(p0, p1, cMax * scale + jMax * 1.4, avgSteps, jMax * 0.9, true, isIndirect), 'rgba(214, 184, 116, 0.55)', 1.25);
        drawStroke(ctx, sampleBezierPath(p0, p1, cMin * scale - jMax * 1.4, avgSteps, jMax * 0.9, true, isIndirect), 'rgba(214, 184, 116, 0.45)', 1.25);
      }
      if (isIndirect) {
        drawStroke(ctx, sampleBezierPath(p0, p1, cMax * scale, avgSteps, 0, true, true), '#b5da61', 1.6);
        drawStroke(ctx, sampleBezierPath(p0, p1, cMin * scale, avgSteps, 0, true, true), '#9bc46b', 1.5);
      }
      const midPts = sampleBezierPath(p0, p1, cMid * scale, avgSteps, (jMin + jMax) * 0.28, true, isIndirect);
      drawStroke(ctx, midPts, '#36c77d', 2.2);

      const dotStride = Math.max(1, Math.floor(midPts.length / 18));
      ctx.fillStyle = isLight ? 'rgba(40,120,75,0.72)' : 'rgba(176, 240, 198, 0.78)';
      for (let i = 0; i < midPts.length; i += dotStride) {
        ctx.beginPath();
        ctx.arc(midPts[i].x, midPts[i].y, 1.55, 0, Math.PI * 2);
        ctx.fill();
      }
    } else {
      drawStroke(ctx, [p0, p1], '#d6b874', 1.8, [5, 4]);
    }

    ctx.fillStyle = isLight ? '#4b5563' : '#9ca3af';
    ctx.beginPath();
    ctx.arc(p0.x, p0.y, 3.2, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = '#36c77d';
    ctx.beginPath();
    ctx.arc(p1.x, p1.y, 3.8, 0, Math.PI * 2);
    ctx.fill();

    if (vizMeta) {
      const spd = Number(m.speed || 0);
      const timing = spd > 0 ? `${spd}px/s` : `${dMin.toFixed(2)}–${dMax.toFixed(2)}s`;
      vizMeta.textContent = isSmooth
        ? `${timing} · ${Math.round(sMin)}–${Math.round(sMax)} steps · curve ${Math.round(cMin)}–${Math.round(cMax)}px`
        : 'smooth: off (instant jump)';
    }
  }

  function startMouseAnimation(targetOverride) {
    stopRulesVizLoops();
    const sized = syncVizCanvasSize();
    if (!sized || !sized.ctx) return;
    const { w, h } = sized;
    const isLight = document.documentElement.getAttribute('data-theme') === 'light';

    function makeHop(fromPt, toPt) {
      const m = rulesDraft.mouse || DEFAULT_RULES.mouse;
      const isSmooth = m.smooth !== false;
      const isIndirect = String(m.path_mode || 'indirect').toLowerCase() === 'indirect';
      const [cMin, cMax] = parsePairBounds(m.curve_strength, 20, 80, -300, 300);
      const [sMin, sMax] = parsePairBounds(m.steps, 20, 80, 1, 250);
      const [jMin, jMax] = parsePairBounds(m.jitter, 0, 5, 0, 40);
      const [dMin, dMax] = parsePairBounds(m.duration, 0.28, 0.45, 0.02, 4);
      const curveVal = (cMin + Math.random() * (cMax - cMin)) * 0.55;
      const stepsVal = sMin + Math.random() * (sMax - sMin);
      const jitterVal = (jMin + Math.random() * (jMax - jMin)) * 0.7;
      const dist = Math.hypot(toPt.x - fromPt.x, toPt.y - fromPt.y);
      const spd = Number(m.speed || 0);
      let durMs = (dMin + Math.random() * (dMax - dMin)) * 1000;
      if (spd > 0 && dist > 0) durMs = Math.max(120, Math.min(2200, (dist / (spd * 0.45)) * 1000));
      if (!isSmooth) durMs = 110;
      return {
        from: fromPt,
        to: toPt,
        pts: sampleBezierPath(fromPt, toPt, curveVal, stepsVal, jitterVal, isSmooth, isIndirect),
        startTs: performance.now(),
        durMs,
        pauseUntil: 0,
      };
    }

    const pStart = vizState.animRun?.curPos || { x: 28, y: h - 26 };
    const pEnd = targetOverride || { x: w - 30, y: 26 };
    vizState.animRun = makeHop(pStart, pEnd);
    vizState.animRun.curPos = pStart;

    function tick(now) {
      if (!isRulesVizActive() || vizState.domain !== 'mouse' || vizState.mouseSub !== 'anim') {
        vizState.rafId = null;
        return;
      }
      const curSized = syncVizCanvasSize();
      if (!curSized || !curSized.ctx) return;
      const { ctx, w: cw, h: ch } = curSized;
      const run = vizState.animRun;
      ctx.clearRect(0, 0, cw, ch);

      const elapsed = now - run.startTs;
      const frac = Math.min(1, elapsed / Math.max(1, run.durMs));
      const posIdx = Math.min(run.pts.length - 1, Math.floor(frac * (run.pts.length - 1)));
      const head = run.pts[posIdx] || run.to;
      run.curPos = head;

      drawStroke(ctx, run.pts, isLight ? 'rgba(96,124,62,0.18)' : 'rgba(142,172,102,0.18)', 1.2, [3, 3]);
      drawStroke(ctx, run.pts.slice(0, posIdx + 1), '#36c77d', 2.0);

      // Destination marker & arrival click ripple
      ctx.strokeStyle = 'rgba(169, 209, 118, 0.55)';
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.arc(run.to.x, run.to.y, 4.5, 0, Math.PI * 2);
      ctx.stroke();

      if (frac >= 1) {
        if (!run.pauseUntil) run.pauseUntil = now + 520;
        const rp = Math.min(1, (now - (run.pauseUntil - 520)) / 420);
        ctx.strokeStyle = `rgba(54, 199, 125, ${(1 - rp) * 0.75})`;
        ctx.beginPath();
        ctx.arc(run.to.x, run.to.y, 5 + rp * 11, 0, Math.PI * 2);
        ctx.stroke();
        if (now >= run.pauseUntil) {
          const nextTo = {
            x: 24 + Math.random() * (cw - 48),
            y: 22 + Math.random() * (ch - 44),
          };
          vizState.animRun = makeHop(run.to, nextTo);
          vizState.animRun.curPos = run.to;
        }
      }

      // Cursor pointer arrow
      ctx.save();
      ctx.translate(head.x, head.y);
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.lineTo(0, 12);
      ctx.lineTo(3.4, 9.2);
      ctx.lineTo(6.2, 13.8);
      ctx.lineTo(8.1, 12.8);
      ctx.lineTo(5.2, 8.2);
      ctx.lineTo(9.4, 7.6);
      ctx.closePath();
      ctx.fillStyle = isLight ? '#15171a' : '#f4f6f8';
      ctx.fill();
      ctx.strokeStyle = '#36c77d';
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.restore();

      vizState.rafId = requestAnimationFrame(tick);
    }

    vizState.rafId = requestAnimationFrame(tick);
  }

  function renderTypingWave() {
    const sized = syncVizCanvasSize();
    if (!sized || !sized.ctx) return;
    const { ctx, w, h } = sized;
    const tCfg = rulesDraft.typing || DEFAULT_RULES.typing;
    const isLight = document.documentElement.getAttribute('data-theme') === 'light';
    const [wMin, wMax] = parsePairBounds(tCfg.wpm, 55, 80, 15, 250);
    const [dMin, dMax] = parsePairBounds(tCfg.dwell_ms, 40, 85, 8, 400);
    const typoR = Math.max(0, Math.min(0.2, Number(tCfg.typo_rate ?? 0.015)));
    const wordR = Math.max(0, Math.min(0.5, Number(tCfg.word_mistake_rate ?? 0.06)));

    ctx.clearRect(0, 0, w, h);

    const padX = 16;
    const padTop = 18;
    const padBot = 24;
    const plotW = w - padX * 2;
    const plotH = h - padTop - padBot;
    const yFloor = Math.max(10, wMin - 15);
    const yCeil = Math.min(265, wMax + 15);
    const toY = (val) => padTop + plotH * (1 - (val - yFloor) / Math.max(1, yCeil - yFloor));

    // Shaded [wMin, wMax] swing band
    const yTop = toY(wMax);
    const yBot = toY(wMin);
    ctx.fillStyle = isLight ? 'rgba(96, 124, 62, 0.1)' : 'rgba(142, 172, 102, 0.1)';
    ctx.fillRect(padX, yTop, plotW, Math.max(2, yBot - yTop));

    drawStroke(ctx, [{ x: padX, y: yTop }, { x: w - padX, y: yTop }], 'rgba(169,209,118,0.35)', 1, [3, 3]);
    drawStroke(ctx, [{ x: padX, y: yBot }, { x: w - padX, y: yBot }], 'rgba(169,209,118,0.35)', 1, [3, 3]);

    // Simulated swinging WPM samples
    const N = 44;
    const pts = [];
    let cur = (wMin + wMax) / 2;
    let phase = 0.7;
    let drift = 0.5;
    for (let i = 0; i < N; i++) {
      phase += 0.29;
      drift = Math.max(0, Math.min(1, drift + Math.sin(i * 1.93) * 0.14));
      const targetNorm = 0.55 * (0.5 + 0.5 * Math.sin(phase)) + 0.45 * drift;
      const target = wMin + (wMax - wMin) * targetNorm;
      cur += (target - cur) * 0.36;
      const x = padX + (i / (N - 1)) * plotW;
      pts.push({ x, y: toY(cur), cur });

      // Subtle dwell bar near bottom
      const dwellFrac = (dMin + ((i * 7) % 10) / 9 * (dMax - dMin)) / 140;
      const barH = Math.min(10, Math.max(2, dwellFrac * 10));
      ctx.fillStyle = isLight ? 'rgba(96,124,62,0.28)' : 'rgba(142,172,102,0.28)';
      ctx.fillRect(x - 1, h - 14 - barH, 2, barH);
    }
    drawStroke(ctx, pts, '#36c77d', 2.0);

    // Mistake dip markers (amber) proportional to typo_rate + word_mistake_rate
    const mistakeTotal = typoR + wordR * 0.6;
    const markerCount = mistakeTotal <= 0 ? 0 : Math.min(4, Math.max(1, Math.round(mistakeTotal * 20)));
    ctx.fillStyle = '#d6b874';
    for (let m = 0; m < markerCount; m++) {
      const idx = Math.min(N - 2, Math.max(2, Math.round(((m + 0.5) / markerCount) * (N - 4))));
      ctx.beginPath();
      ctx.arc(pts[idx].x, pts[idx].y, 3.0, 0, Math.PI * 2);
      ctx.fill();
    }

    ctx.fillStyle = isLight ? '#555d69' : '#8a8f98';
    ctx.font = '10px ui-monospace, monospace';
    ctx.fillText(`${Math.round(wMax)}`, padX + 2, Math.max(11, yTop - 3));
    ctx.fillText(`${Math.round(wMin)} wpm`, padX + 2, Math.min(h - 17, yBot + 10));

    if (vizMeta) {
      vizMeta.textContent = `${Math.round(wMin)}–${Math.round(wMax)} WPM · dwell ${Math.round(dMin)}–${Math.round(dMax)}ms · err ${(typoR * 100).toFixed(1)}% / ${(wordR * 100).toFixed(0)}%`;
    }
  }

  function startTypingLiveText() {
    stopRulesVizLoops();
    if (!vizTextOut) return;
    const sample = 'The quick algorithm adapts speed naturally, fixes occasional typos, and pauses cleanly.';
    const tCfg = rulesDraft.typing || DEFAULT_RULES.typing;
    const [wMin, wMax] = parsePairBounds(tCfg.wpm, 55, 80, 15, 250);
    const typoR = Math.max(0, Math.min(0.2, Number(tCfg.typo_rate ?? 0.015)));
    const wordR = Math.max(0, Math.min(0.5, Number(tCfg.word_mistake_rate ?? 0.06)));
    const [pMin, pMax] = parsePairBounds(tCfg.punctuation_pause_ms, 120, 280, 0, 2000);
    const [wdMin, wdMax] = parsePairBounds(tCfg.word_pause_ms, 35, 110, 0, 2000);

    // Pre-build a clean mistake plan if rates > 0 so user sees mistakes & fixes dynamically
    const events = [];
    let phase = Math.random() * Math.PI * 2;
    let drift = 0.5;
    let curWpm = (wMin + wMax) / 2;
    let i = 0;
    const neighbors = { e: 'r', a: 's', i: 'o', t: 'r', s: 'a', n: 'm', l: 'k', o: 'p', r: 't', c: 'v' };

    while (i < sample.length) {
      const ch = sample[i];
      // Check word mistake on lowercase words >= 4 chars
      if (wordR > 0 && ch >= 'a' && ch <= 'z') {
        let j = i;
        while (j < sample.length && sample[j] >= 'a' && sample[j] <= 'z') j++;
        if (j - i >= 5 && Math.random() < wordR) {
          const m = 1 + Math.floor(Math.random() * (j - i - 3));
          for (let k = 0; k < m; k++) events.push({ type: 'char', ch: sample[i + k] });
          const wrong = neighbors[sample[i + m]] || 'x';
          const over = 1 + Math.floor(Math.random() * Math.min(2, j - i - m - 1));
          const wrongStr = wrong + sample.slice(i + m + 1, i + m + 1 + over);
          for (const wc of wrongStr) events.push({ type: 'char', ch: wc, mistake: 'word' });
          events.push({ type: 'pause', ms: 210, tag: 'word fix' });
          for (let b = 0; b < wrongStr.length; b++) events.push({ type: 'bs', ms: 72 });
          for (let k = m; k < j - i; k++) events.push({ type: 'char', ch: sample[i + k] });
          i = j;
          continue;
        }
      }
      if (typoR > 0 && i > 1 && i < sample.length - 1 && neighbors[ch] && Math.random() < typoR) {
        events.push({ type: 'char', ch: neighbors[ch], mistake: 'typo' });
        events.push({ type: 'pause', ms: 160, tag: 'typo fix' });
        events.push({ type: 'bs', ms: 70 });
      }
      events.push({ type: 'char', ch });
      i++;
    }

    let rendered = '';
    let step = 0;
    vizTextOut.textContent = '';
    if (vizMistakeTag) vizMistakeTag.classList.remove('active');

    function nextStep() {
      if (!isRulesVizActive() || vizState.domain !== 'typing' || vizState.typingSub !== 'text') {
        vizState.textTimer = null;
        return;
      }
      if (step >= events.length) {
        vizState.textTimer = setTimeout(() => {
          rendered = '';
          step = 0;
          vizTextOut.textContent = '';
          nextStep();
        }, 1200);
        return;
      }

      const ev = events[step++];
      if (ev.type === 'pause') {
        if (vizMistakeTag) {
          vizMistakeTag.textContent = ev.tag || 'fix';
          vizMistakeTag.classList.add('active');
        }
        vizState.textTimer = setTimeout(nextStep, ev.ms);
        return;
      }
      if (ev.type === 'bs') {
        rendered = rendered.slice(0, -1);
        vizTextOut.textContent = rendered;
        vizState.textTimer = setTimeout(nextStep, ev.ms);
        return;
      }

      if (!ev.mistake && vizMistakeTag) vizMistakeTag.classList.remove('active');
      rendered += ev.ch;
      vizTextOut.textContent = rendered;

      phase += 0.28;
      drift = Math.max(0, Math.min(1, drift + (Math.random() - 0.5) * 0.22));
      const target = wMin + (wMax - wMin) * (0.55 * (0.5 + 0.5 * Math.sin(phase)) + 0.45 * drift);
      curWpm += (target - curWpm) * 0.34;
      if (vizLiveWpm) vizLiveWpm.textContent = `${Math.round(curWpm)} WPM`;

      let delay = (60000 / (curWpm * 5)) * (0.75 + Math.random() * 0.5);
      if (ev.ch === ' ') delay += wdMin + Math.random() * (wdMax - wdMin);
      else if (',.?!'.includes(ev.ch)) delay += pMin + Math.random() * (pMax - pMin);
      vizState.textTimer = setTimeout(nextStep, Math.max(24, delay));
    }

    nextStep();
  }

  function updateVizTabsUI() {
    if (!vizEl) return;
    vizEl.classList.toggle('is-hidden', !isRulesVizActive());
    if (vizToggleBtn) {
      vizToggleBtn.setAttribute('aria-pressed', vizHidden ? 'false' : 'true');
      vizToggleBtn.title = vizHidden ? 'Show live visualizer' : 'Hide live visualizer';
    }
    vizEl.querySelectorAll('[data-viz-domain]').forEach((b) => {
      b.classList.toggle('active', b.getAttribute('data-viz-domain') === vizState.domain);
    });
    vizSubMouseEl?.classList.toggle('hidden', vizState.domain !== 'mouse');
    vizSubTypingEl?.classList.toggle('hidden', vizState.domain !== 'typing');

    const activeSub = vizState.domain === 'mouse' ? vizState.mouseSub : vizState.typingSub;
    (vizState.domain === 'mouse' ? vizSubMouseEl : vizSubTypingEl)?.querySelectorAll('[data-viz-sub]').forEach((b) => {
      b.classList.toggle('active', b.getAttribute('data-viz-sub') === activeSub);
    });

    const isTextMode = vizState.domain === 'typing' && vizState.typingSub === 'text';
    vizCanvas?.classList.toggle('hidden', isTextMode);
    vizTextWrap?.classList.toggle('hidden', !isTextMode);
    vizReplayBtn?.classList.toggle('hidden', !(activeSub === 'anim' || isTextMode));
  }

  function refreshRulesVisualizer() {
    updateVizTabsUI();
    stopRulesVizLoops();
    if (!isRulesVizActive()) return;

    if (vizState.domain === 'mouse') {
      if (vizState.mouseSub === 'anim') startMouseAnimation();
      else renderMouseCurve();
    } else {
      if (vizState.typingSub === 'text') startTypingLiveText();
      else renderTypingWave();
    }
  }

  function setVizDomain(domain) {
    if (vizState.domain === domain) {
      refreshRulesVisualizer();
      return;
    }
    vizState.domain = domain;
    refreshRulesVisualizer();
  }

  vizEl?.querySelectorAll('[data-viz-domain]').forEach((btn) => {
    btn.addEventListener('click', () => {
      setVizDomain(btn.getAttribute('data-viz-domain') || 'mouse');
    });
  });

  vizSubMouseEl?.querySelectorAll('[data-viz-sub]').forEach((btn) => {
    btn.addEventListener('click', () => {
      vizState.mouseSub = btn.getAttribute('data-viz-sub') || 'curve';
      refreshRulesVisualizer();
    });
  });

  vizSubTypingEl?.querySelectorAll('[data-viz-sub]').forEach((btn) => {
    btn.addEventListener('click', () => {
      vizState.typingSub = btn.getAttribute('data-viz-sub') || 'wave';
      refreshRulesVisualizer();
    });
  });

  vizHideBtn?.addEventListener('click', () => {
    vizHidden = true;
    try { localStorage.setItem(VIZ_HIDDEN_KEY, 'true'); } catch (_) {}
    refreshRulesVisualizer();
  });

  vizToggleBtn?.addEventListener('click', () => {
    vizHidden = !vizHidden;
    try { localStorage.setItem(VIZ_HIDDEN_KEY, vizHidden ? 'true' : 'false'); } catch (_) {}
    refreshRulesVisualizer();
  });

  vizReplayBtn?.addEventListener('click', () => refreshRulesVisualizer());

  vizCanvas?.addEventListener('click', (e) => {
    if (vizState.domain !== 'mouse' || vizState.mouseSub !== 'anim') return;
    const rect = vizCanvas.getBoundingClientRect();
    startMouseAnimation({
      x: Math.max(12, Math.min(rect.width - 12, e.clientX - rect.left)),
      y: Math.max(12, Math.min(rect.height - 12, e.clientY - rect.top)),
    });
  });

  document.getElementById('rulesMouseGroup')?.addEventListener('focusin', () => {
    if (vizState.domain !== 'mouse') setVizDomain('mouse');
  });
  document.getElementById('rulesTypingGroup')?.addEventListener('focusin', () => {
    if (vizState.domain !== 'typing') setVizDomain('typing');
  });

  window.addEventListener('resize', () => {
    if (isRulesVizActive()) refreshRulesVisualizer();
  });

  // --- Bindings Listeners ---
  function stopListening() {
    if (listeningActionKey) {
      listeningActionKey = null;
      renderBindings();
    }
  }

  document.querySelectorAll('.hotkey-pill-btn').forEach((btn) => {
    btn.addEventListener('contextmenu', (e) => {
      e.preventDefault();
    });

    btn.addEventListener('mousedown', (e) => {
      e.stopPropagation();
      const actionKey = btn.getAttribute('data-action-key');
      if (!actionKey) return;

      if (listeningActionKey === actionKey) {
        e.preventDefault();
        let btnName = 'left';
        if (e.button === 1) btnName = 'middle';
        else if (e.button === 2) btnName = 'right';
        else if (e.button === 3) btnName = 'x1';
        else if (e.button === 4) btnName = 'x2';
        else if (e.button > 4) btnName = `mouse${e.button + 1}`;

        bindingsDraft[actionKey] = formatMouseWithModifiers(btnName, e);
        listeningActionKey = null;
        renderBindings();
        updateCredDirty();
      } else {
        listeningActionKey = actionKey;
        renderBindings();
      }
    });
  });

  document.addEventListener('keydown', (e) => {
    if (!listeningActionKey) return;

    if (e.key === 'Escape') {
      e.preventDefault();
      e.stopPropagation();
      stopListening();
      return;
    }

    if (['Control', 'Shift', 'Alt', 'Meta', 'CapsLock'].includes(e.key)) return;

    e.preventDefault();
    e.stopPropagation();

    let parts = [];
    if (e.ctrlKey) parts.push('ctrl');
    if (e.altKey) parts.push('alt');
    if (e.shiftKey) parts.push('shift');
    if (e.metaKey) parts.push('cmd');

    let keyName = e.key.toLowerCase();
    if (keyName === ' ') keyName = 'space';
    else if (keyName === 'arrowup') keyName = 'up';
    else if (keyName === 'arrowdown') keyName = 'down';
    else if (keyName === 'arrowleft') keyName = 'left';
    else if (keyName === 'arrowright') keyName = 'right';

    if (!parts.includes(keyName)) parts.push(keyName);
    const finalKey = parts.join('+');

    bindingsDraft[listeningActionKey] = finalKey;
    listeningActionKey = null;
    renderBindings();
    updateCredDirty();
  });

  function formatMouseWithModifiers(baseBtn, e) {
    const parts = [];
    if (e.ctrlKey) parts.push('ctrl');
    if (e.altKey) parts.push('alt');
    if (e.shiftKey) parts.push('shift');
    if (e.metaKey) parts.push('cmd');
    parts.push(applyMouseClickMode(baseBtn));
    return parts.join('+');
  }

  document.addEventListener('click', (e) => {
    if (
      listeningActionKey &&
      !e.target.closest('.hotkey-pill-btn') &&
      !e.target.closest('.mouse-chip-btn') &&
      !e.target.closest('.mouse-mode-btn')
    ) {
      stopListening();
    }
  });

  document.querySelectorAll('.mouse-mode-btn').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      e.preventDefault();
      e.stopPropagation();
      selectedMouseClickMode = btn.getAttribute('data-mouse-mode') || 'single';
      updateMouseModeUI();
    });
  });

  document.querySelectorAll('.mouse-chip-btn').forEach((chip) => {
    chip.addEventListener('click', (e) => {
      e.preventDefault();
      e.stopPropagation();
      const mouseVal = chip.getAttribute('data-mouse-bind');
      if (!mouseVal) return;
      const targetAction = listeningActionKey || 'toggle_commands';
      bindingsDraft[targetAction] = formatMouseWithModifiers(mouseVal, e);
      listeningActionKey = null;
      renderBindings();
      updateCredDirty();
    });
  });

  document.getElementById('bind_turned_on_by_default')?.addEventListener('change', (e) => {
    bindingsDraft.turned_on_by_default = e.target.checked;
    updateCredDirty();
  });

  document.getElementById('bind_visible_by_default')?.addEventListener('change', (e) => {
    bindingsDraft.visible_by_default = e.target.checked;
    updateCredDirty();
  });

  document.getElementById('btnResetBindings')?.addEventListener('click', () => {
    listeningActionKey = null;
    bindingsDraft = { ...DEFAULT_BINDINGS };
    extTriggersDraft = normalizeExternalTriggers(DEFAULT_EXT_TRIGGERS);
    renderBindings();
    updateCredDirty();
  });

  document.querySelectorAll('[data-clear-hotkey]').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      e.preventDefault();
      e.stopPropagation();
      const k = btn.getAttribute('data-clear-hotkey');
      if (!k) return;
      listeningActionKey = null;
      bindingsDraft[k] = '';
      renderBindings();
      updateCredDirty();
    });
  });

  document.querySelectorAll('[data-ext-direct]').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      e.preventDefault();
      const k = btn.getAttribute('data-ext-direct');
      if (!k) return;
      extTriggersDraft.actions = extTriggersDraft.actions || {};
      extTriggersDraft.actions[k] = extTriggersDraft.actions[k] || { direct: false, server: false };
      extTriggersDraft.actions[k].direct = !extTriggersDraft.actions[k].direct;
      renderExternalTriggerSettings();
      updateCredDirty();
    });
  });

  document.querySelectorAll('[data-ext-server]').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      e.preventDefault();
      const k = btn.getAttribute('data-ext-server');
      if (!k) return;
      extTriggersDraft.actions = extTriggersDraft.actions || {};
      extTriggersDraft.actions[k] = extTriggersDraft.actions[k] || { direct: false, server: false };
      extTriggersDraft.actions[k].server = !extTriggersDraft.actions[k].server;
      renderExternalTriggerSettings();
      updateCredDirty();
    });
  });

  document.getElementById('ext_direct_port')?.addEventListener('input', (e) => {
    const val = parseInt(e.target.value, 10);
    extTriggersDraft.direct = extTriggersDraft.direct || {};
    if (Number.isFinite(val)) extTriggersDraft.direct.port = val;
    const prevEl = document.getElementById('extDirectPreview');
    if (prevEl && Number.isFinite(val)) {
      prevEl.textContent = `http://${detectedLanIp}:${val}`;
    }
    updateCredDirty();
  });

  document.getElementById('ext_direct_autoclose')?.addEventListener('change', (e) => {
    extTriggersDraft.direct = extTriggersDraft.direct || {};
    extTriggersDraft.direct.auto_close_qr = e.target.checked;
    updateCredDirty();
  });

  document.getElementById('ext_server_url')?.addEventListener('input', (e) => {
    extTriggersDraft.server = extTriggersDraft.server || {};
    extTriggersDraft.server.url = e.target.value.trim();
    updateCredDirty();
  });

  document.getElementById('btnCopyRemoteUrl')?.addEventListener('click', () => {
    const base = (extTriggersDraft.server?.url || DEFAULT_RELAY_URL).replace(/\/+$/, '');
    const remoteUrl = `${base}/remote`;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(remoteUrl).then(() => {
        const b = document.getElementById('btnCopyRemoteUrl');
        if (b) {
          const orig = b.textContent;
          b.textContent = 'Copied!';
          setTimeout(() => { b.textContent = orig; }, 1400);
        }
      }).catch(() => {});
    }
  });

  // --- Appearance Listeners ---
  document.querySelectorAll('#config-tab-appearance [data-appearance-path]').forEach((el) => {
    const path = el.getAttribute('data-appearance-path');
    const handler = () => {
      let val;
      if (el.type === 'checkbox') {
        val = el.checked;
      } else if (el.type === 'range' || (el.type === 'number' && el.step && el.step.includes('.'))) {
        val = parseFloat(el.value);
      } else if (el.type === 'number') {
        val = parseInt(el.value, 10);
      } else {
        val = el.value;
      }
      setNestedValue(appearanceDraft, path, val);
      renderAppearance();
      updateCredDirty();
    };
    el.addEventListener('input', handler);
    el.addEventListener('change', handler);
  });

  const bindColorSwatch = (swatchId, textId, path) => {
    const swatch = document.getElementById(swatchId);
    const text = document.getElementById(textId);
    swatch?.addEventListener('input', () => {
      if (text) text.value = swatch.value;
      setNestedValue(appearanceDraft, path, swatch.value);
      updateCredDirty();
    });
    text?.addEventListener('input', () => {
      if (/^#[0-9a-fA-F]{6}$/.test(text.value)) {
        if (swatch) swatch.value = text.value;
        setNestedValue(appearanceDraft, path, text.value);
        updateCredDirty();
      }
    });
  };
  bindColorSwatch('app_ui_bg_color_pick', 'app_ui_background_color', 'ui.background_color');
  bindColorSwatch('app_ui_border_color_pick', 'app_ui_border_color', 'ui.border_color');
  bindColorSwatch('app_ui_logs_color_pick', 'app_ui_logs_text_color', 'ui.logs.text_color');
  bindColorSwatch('app_hint_color_pick', 'app_hint_color', 'hint.color');

  document.getElementById('btnResetAppearance')?.addEventListener('click', () => {
    appearanceDraft = JSON.parse(JSON.stringify(DEFAULT_APPEARANCE));
    renderAppearance();
    updateCredDirty();
  });

  // --- Universal Save / Cancel across ALL Config Tabs ---
  document.getElementById('btnSaveCreds')?.addEventListener('click', () => {
    // 1. Credentials
    if (isTabDirty('credentials')) {
      CRED_FIELDS.forEach(({ key }) => {
        credState[key] = credDraft[key] || '';
        credRevealed[key] = false;
      });
      saveCredentials();
      renderCredentials();
    }

    // 2. Rules
    if (isTabDirty('rules')) {
      rulesState = JSON.parse(JSON.stringify(rulesDraft));
      saveRules();
      renderRules();
    }

    // 3. Bindings
    if (isTabDirty('bindings')) {
      bindingsState = { ...bindingsDraft };
      extTriggersState = normalizeExternalTriggers(extTriggersDraft);
      extTriggersDraft = normalizeExternalTriggers(extTriggersState);
      saveBindings();
      renderBindings();
    }

    // 4. Appearance
    if (isTabDirty('appearance')) {
      appearanceState = JSON.parse(JSON.stringify(appearanceDraft));
      saveAppearance();
      renderAppearance();
    }

    updateCredDirty();

    // Synchronize saved changes to Python backend (config.json & credentials.mommyfile)
    if (window.pywebview && window.pywebview.api) {
      try {
        const cfg = window.CheatingMommyLauncher.getConfig();
        const creds = window.CheatingMommyLauncher.getCredentials();
        const prefs = window.CheatingMommyLauncher.getSettings();
        window.pywebview.api.save_config(cfg);
        window.pywebview.api.save_credentials(creds);
        window.pywebview.api.save_preferences(prefs);
      } catch (e) {
        console.error('Failed to sync config with backend:', e);
      }
    }
  });

  document.getElementById('btnCancelCreds')?.addEventListener('click', () => {
    // Revert all modified tabs back to their saved state
    if (isTabDirty('credentials')) {
      CRED_FIELDS.forEach(({ key }) => {
        credDraft[key] = credState[key];
        credRevealed[key] = false;
      });
      renderCredentials();
    }

    if (isTabDirty('rules')) {
      rulesDraft = JSON.parse(JSON.stringify(rulesState));
      renderRules();
      refreshRulesVisualizer();
    }

    if (isTabDirty('bindings')) {
      listeningActionKey = null;
      bindingsDraft = { ...bindingsState };
      extTriggersDraft = normalizeExternalTriggers(extTriggersState);
      renderBindings();
    }

    if (isTabDirty('appearance')) {
      appearanceDraft = JSON.parse(JSON.stringify(appearanceState));
      renderAppearance();
    }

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

  // Public read/write access for the future app integration
  window.CheatingMommyLauncher = window.CheatingMommyLauncher || {};
  window.CheatingMommyLauncher.getCredentials = () => ({ ...credState });
  window.CheatingMommyLauncher.getSettings = () => ({ ...settingsState });
  window.CheatingMommyLauncher.getRules = () => JSON.parse(JSON.stringify(rulesState));
  window.CheatingMommyLauncher.getBindings = () => ({ ...bindingsState });
  window.CheatingMommyLauncher.getAppearance = () => JSON.parse(JSON.stringify(appearanceState));
  window.CheatingMommyLauncher.getConfig = () => ({
    mouse: JSON.parse(JSON.stringify(rulesState.mouse)),
    ocr: JSON.parse(JSON.stringify(rulesState.ocr)),
    typing: JSON.parse(JSON.stringify(rulesState.typing)),
    hotkeys: { ...bindingsState },
    external_triggers: JSON.parse(JSON.stringify(extTriggersState)),
    ui: JSON.parse(JSON.stringify(appearanceState.ui)),
    device: JSON.parse(JSON.stringify(rulesState.device))
  });
  window.CheatingMommyLauncher.setConfig = (cfg) => {
    if (!cfg || typeof cfg !== 'object') return;
    if (cfg.mouse) rulesState.mouse = JSON.parse(JSON.stringify(cfg.mouse));
    if (cfg.ocr) rulesState.ocr = JSON.parse(JSON.stringify(cfg.ocr));
    if (cfg.device) rulesState.device = JSON.parse(JSON.stringify(cfg.device));
    if (cfg.typing) rulesState.typing = { ...DEFAULT_RULES.typing, ...JSON.parse(JSON.stringify(cfg.typing)) };
    if (cfg.hotkeys) bindingsState = normalizeBindingsMap({ ...DEFAULT_BINDINGS, ...cfg.hotkeys });
    if (cfg.external_triggers) extTriggersState = normalizeExternalTriggers(cfg.external_triggers);
    if (cfg.ui) appearanceState.ui = JSON.parse(JSON.stringify(cfg.ui));
    if (cfg.hint) appearanceState.hint = JSON.parse(JSON.stringify(cfg.hint));
    if (cfg.context_window) appearanceState.context_window = JSON.parse(JSON.stringify(cfg.context_window));
    saveRules();
    saveBindings();
    saveAppearance();
    rulesDraft = JSON.parse(JSON.stringify(rulesState));
    bindingsDraft = { ...bindingsState };
    extTriggersDraft = normalizeExternalTriggers(extTriggersState);
    appearanceDraft = JSON.parse(JSON.stringify(appearanceState));
    renderRules();
    renderBindings();
    renderAppearance();
    updateCredDirty();
    refreshRulesVisualizer();
  };

  // 7. Keyboard Shortcuts (⌘1, ⌘2, ⌘3, Escape)
  document.addEventListener('keydown', (e) => {
    if (listeningActionKey) return;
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

  // =========================================================================
  // Python pywebview Backend Integration
  // =========================================================================
  function initPyWebViewBridge() {
    if (!window.pywebview || !window.pywebview.api) return;

    // Enable native titlebar dragging in pywebview
    const titlebarEl = document.querySelector('.titlebar');
    if (titlebarEl) {
      titlebarEl.classList.add('pywebview-drag-region');
    }

    // Load live config, credentials, preferences, and version from Python
    window.pywebview.api.load_all_data().then((data) => {
      if (!data) return;

      if (data.lan_ip && typeof data.lan_ip === 'string') {
        detectedLanIp = data.lan_ip.trim() || '127.0.0.1';
      }

      // 1. Sync config.json to UI
      if (data.config && typeof data.config === 'object') {
        window.CheatingMommyLauncher.setConfig(data.config);
      }

      // 2. Sync credentials.mommyfile and developer key hash to UI
      if (data.dev_key_hash && typeof data.dev_key_hash === 'string') {
        activeDevKeyHash = data.dev_key_hash.trim().toLowerCase();
      }
      if (data.credentials && typeof data.credentials === 'object') {
        Object.assign(credState, data.credentials);
        Object.assign(credDraft, data.credentials);
        renderCredentials();
      }

      // 3. Sync launcher preferences to UI
      if (data.preferences && typeof data.preferences === 'object') {
        Object.assign(settingsState, data.preferences);
        if (typeof data.preferences.runAsAdmin !== 'boolean') {
          settingsState.runAsAdmin = Boolean(settingsState.runAsAdmin);
        }
        const chkLoadingMenu = document.getElementById('chkLoadingMenu');
        const chkCloseOnRun = document.getElementById('chkCloseOnRun');
        const chkRunAsAdminEl = document.getElementById('chkRunAsAdmin');
        const chkHideCapture = document.getElementById('chkHideCapture');
        const chkHideTray = document.getElementById('chkHideTray');
        if (chkLoadingMenu) chkLoadingMenu.checked = settingsState.loadingMenu !== false;
        if (chkCloseOnRun) chkCloseOnRun.checked = Boolean(settingsState.closeLauncherOnRun);
        if (chkRunAsAdminEl) chkRunAsAdminEl.checked = Boolean(settingsState.runAsAdmin);
        if (chkHideCapture) chkHideCapture.checked = Boolean(settingsState.hideCapture);
        if (chkHideTray) chkHideTray.checked = Boolean(settingsState.hideTray);
        updateInvisibleMasterUI();
        if (window.pywebview && window.pywebview.api && window.pywebview.api.apply_launcher_settings) {
          window.pywebview.api.apply_launcher_settings(settingsState);
        }
      }

      // 4. Update version display watermark
      if (data.version) {
        const vEl = document.querySelector('.version-watermark');
        if (vEl) vEl.textContent = `version ${data.version}`;
      }

      // 5. Initial running apps check
      syncRunningApps();
    }).catch((err) => console.error('[Bridge] Failed to load data from backend:', err));

    // Polling running status so card status stays accurate if app closes
    function syncRunningApps() {
      if (!window.pywebview || !window.pywebview.api) return;
      window.pywebview.api.get_running_apps().then((runningMap) => {
        if (!runningMap) return;
        appCards.forEach((c) => {
          const id = c.getAttribute('data-app');
          const isRunning = Boolean(runningMap[id]);
          c.classList.toggle('active', isRunning);
          const statusEl = c.querySelector('.card-status');
          if (statusEl) {
            statusEl.textContent = isRunning ? 'Running' : getIdleStatusLabel(c, statusEl);
          }
        });
      }).catch(() => {});
    }

    setInterval(syncRunningApps, 2500);
  }

  // Listen for pywebview ready event
  window.addEventListener('pywebviewready', initPyWebViewBridge);
  if (window.pywebview && window.pywebview.api) {
    initPyWebViewBridge();
  }
});
