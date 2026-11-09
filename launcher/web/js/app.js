/**
 * Cheating Mommy Launcher - Clean Slate Entry Point
 * Native Frameless Window Controls & Edge Resizing
 */

(function () {
  'use strict';

  // Prevent drag-region propagation on interactive elements
  document.querySelectorAll('.app-header button, .resize-handle').forEach(el => {
    el.addEventListener('mousedown', (e) => e.stopPropagation());
    el.addEventListener('pointerdown', (e) => e.stopPropagation());
  });

  // =========================================================================
  // Window Controls (Minimize, Maximize / Restore, Close)
  // =========================================================================
  const btnMin = document.getElementById('btn-win-min');
  const btnMax = document.getElementById('btn-win-max');
  const btnClose = document.getElementById('btn-win-close');

  const iconMax = btnMax ? btnMax.querySelector('.icon-max') : null;
  const iconRestore = btnMax ? btnMax.querySelector('.icon-restore') : null;

  function updateMaximizeIcon(isMax) {
    if (iconMax && iconRestore) {
      if (isMax) {
        iconMax.style.display = 'none';
        iconRestore.style.display = 'block';
        if (btnMax) btnMax.title = 'Restore';
      } else {
        iconMax.style.display = 'block';
        iconRestore.style.display = 'none';
        if (btnMax) btnMax.title = 'Maximize';
      }
    }
  }

  if (btnMin) {
    btnMin.addEventListener('click', (e) => {
      e.stopPropagation();
      if (window.pywebview && window.pywebview.api && window.pywebview.api.minimize_window) {
        window.pywebview.api.minimize_window();
      }
    });
  }

  if (btnMax) {
    btnMax.addEventListener('click', async (e) => {
      e.stopPropagation();
      if (window.pywebview && window.pywebview.api && window.pywebview.api.toggle_maximize) {
        const isMax = await window.pywebview.api.toggle_maximize();
        updateMaximizeIcon(isMax);
        refreshGeometry();
      }
    });
  }

  if (btnClose) {
    btnClose.addEventListener('click', (e) => {
      e.stopPropagation();
      if (window.pywebview && window.pywebview.api && window.pywebview.api.close_window) {
        window.pywebview.api.close_window();
      }
    });
  }

  // Header double-click to toggle maximize / restore
  const header = document.querySelector('.app-header');
  if (header) {
    header.addEventListener('dblclick', async (e) => {
      if (e.target.closest('button, .resize-handle')) return;
      if (window.pywebview && window.pywebview.api && window.pywebview.api.toggle_maximize) {
        const isMax = await window.pywebview.api.toggle_maximize();
        updateMaximizeIcon(isMax);
        refreshGeometry();
      }
    });
  }

  // =========================================================================
  // Corner & Edge Window Drag-Resizing
  // =========================================================================
  let isResizing = false;
  let currentDir = '';
  let startScreenX = 0;
  let startScreenY = 0;
  let startWin = { x: 100, y: 100, width: 1000, height: 620 };
  let animFrame = null;
  let activeHandle = null;

  const MIN_WIDTH = 700;
  const MIN_HEIGHT = 460;

  async function refreshGeometry() {
    if (window.pywebview && window.pywebview.api && window.pywebview.api.get_window_geometry) {
      try {
        const geo = await window.pywebview.api.get_window_geometry();
        if (geo && geo.width && geo.height) {
          startWin = geo;
        }
      } catch (err) {}
    }
  }

  document.querySelectorAll('.resize-handle').forEach(handle => {
    handle.addEventListener('mouseenter', refreshGeometry);

    handle.addEventListener('pointerdown', async (e) => {
      e.preventDefault();
      e.stopPropagation();

      activeHandle = handle;
      try {
        handle.setPointerCapture(e.pointerId);
      } catch (err) {}

      isResizing = true;
      currentDir = handle.getAttribute('data-dir');
      startScreenX = e.screenX;
      startScreenY = e.screenY;

      await refreshGeometry();
    });

    handle.addEventListener('pointermove', (e) => {
      if (!isResizing) return;
      if (animFrame) return;

      animFrame = requestAnimationFrame(async () => {
        const dx = e.screenX - startScreenX;
        const dy = e.screenY - startScreenY;

        let newX = startWin.x;
        let newY = startWin.y;
        let newW = startWin.width;
        let newH = startWin.height;

        if (currentDir.includes('r')) {
          newW = Math.max(MIN_WIDTH, startWin.width + dx);
        }
        if (currentDir.includes('b')) {
          newH = Math.max(MIN_HEIGHT, startWin.height + dy);
        }
        if (currentDir.includes('l')) {
          const candidateW = startWin.width - dx;
          if (candidateW >= MIN_WIDTH) {
            newW = candidateW;
            newX = startWin.x + dx;
          }
        }
        if (currentDir.includes('t')) {
          const candidateH = startWin.height - dy;
          if (candidateH >= MIN_HEIGHT) {
            newH = candidateH;
            newY = startWin.y + dy;
          }
        }

        if (window.pywebview && window.pywebview.api && window.pywebview.api.set_window_geometry) {
          try {
            await window.pywebview.api.set_window_geometry(newX, newY, newW, newH);
          } catch (err) {}
        }

        animFrame = null;
      });
    });

    handle.addEventListener('pointerup', (e) => {
      if (isResizing) {
        isResizing = false;
        try {
          if (activeHandle && activeHandle.hasPointerCapture(e.pointerId)) {
            activeHandle.releasePointerCapture(e.pointerId);
          }
        } catch (err) {}
        activeHandle = null;
        if (animFrame) {
          cancelAnimationFrame(animFrame);
          animFrame = null;
        }
        refreshGeometry();
      }
    });

    handle.addEventListener('pointercancel', (e) => {
      isResizing = false;
      activeHandle = null;
      if (animFrame) {
        cancelAnimationFrame(animFrame);
        animFrame = null;
      }
      refreshGeometry();
    });
  });

  window.addEventListener('pointerup', () => {
    if (isResizing) {
      isResizing = false;
      activeHandle = null;
      if (animFrame) {
        cancelAnimationFrame(animFrame);
        animFrame = null;
      }
      refreshGeometry();
    }
  });

  // Ready hook for Python backend
  window.addEventListener('pywebviewready', () => {
    console.log('[Launcher] PyWebView bridge ready.');
    refreshGeometry();
  });

})();
