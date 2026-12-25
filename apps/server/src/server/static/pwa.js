'use strict';

// Home Assistant owns the top-level app when Wavefront runs in its sidebar.
if (window.top === window && window.isSecureContext && location.protocol !== 'file:') {
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('./sw.js').catch(error => {
      console.warn('Wavefront service worker registration failed', error);
    });
  }

  const install = document.getElementById('installApp');
  if (install && !window.matchMedia('(display-mode: standalone)').matches) {
    function hideInstall() {
      install.hidden = true;
      install.onclick = null;
    }

    window.addEventListener('beforeinstallprompt', event => {
      event.preventDefault();
      install.hidden = false;
      install.onclick = async () => {
        // Each browser prompt can only be used once, even after dismissal.
        hideInstall();
        try {
          await event.prompt();
        } catch (error) {
          console.warn('Wavefront installation prompt failed', error);
        }
      };
    });
    window.addEventListener('appinstalled', hideInstall);
  }
}
