/**
 * main.js — Shared utility functions loaded on every page
 * =========================================================
 * Vanilla JS only. No imports, no build step, no bundler.
 * These are small helper functions wired to the global window object
 * so any page script can call them.
 *
 * This mirrors the pattern used in Odoo's web client for small
 * standalone utilities that don't need a full framework.
 */

/**
 * Show a brief toast notification at the bottom-right of the screen.
 *
 * @param {string} message  - Text to display
 * @param {'info'|'error'} type - Controls the colour of the toast
 * @param {number} duration - Auto-dismiss delay in milliseconds
 */
function showToast(message, type = 'info', duration = 3500) {
  const container = document.getElementById('toast-container');
  if (!container) return;

  const toast = document.createElement('div');
  toast.className = 'toast' + (type === 'error' ? ' toast-error' : '');
  toast.textContent = message;

  container.appendChild(toast);

  // Auto-remove after `duration` ms
  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transition = 'opacity .3s';
    setTimeout(() => toast.remove(), 300);
  }, duration);
}

// Expose globally so other scripts and inline onclick handlers can call it
window.showToast = showToast;
