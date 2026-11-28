let deferredPrompt = null;
const listeners = new Set();

export function isStandaloneMode() {
  return (
    window.matchMedia("(display-mode: standalone)").matches ||
    window.navigator.standalone === true
  );
}

export function hasInstallPrompt() {
  return deferredPrompt !== null;
}

export function onInstallPromptChange(callback) {
  listeners.add(callback);
  if (deferredPrompt !== null) {
    callback(true);
  }
  return () => listeners.delete(callback);
}

export async function promptInstall() {
  if (!deferredPrompt) return null;
  deferredPrompt.prompt();
  const choice = await deferredPrompt.userChoice;
  deferredPrompt = null;
  for (const cb of listeners) cb(false);
  return choice;
}

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  deferredPrompt = event;
  for (const cb of listeners) cb(true);
});

window.addEventListener("appinstalled", () => {
  deferredPrompt = null;
  for (const cb of listeners) cb(false);
});

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}
