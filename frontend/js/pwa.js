import { getToken, getVapidPublicKey, subscribePush } from "./api.js";

let autoPushStarted = false;

function urlBase64ToUint8Array(base64String) {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = atob(base64);
  const outputArray = new Uint8Array(rawData.length);
  for (let i = 0; i < rawData.length; i += 1) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}

async function ensureSubscribed(publicKey) {
  const registration = await navigator.serviceWorker.ready;
  let sub = await registration.pushManager.getSubscription();
  if (!sub) {
    sub = await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(publicKey),
    });
  }
  const json = sub.toJSON();
  if (json && json.endpoint && json.keys) {
    await subscribePush({
      endpoint: json.endpoint,
      keys: {
        p256dh: json.keys.p256dh,
        auth: json.keys.auth,
      },
    });
  }
}

export async function initAutoPush() {
  if (autoPushStarted) return;
  autoPushStarted = true;

  if (
    !getToken() ||
    !("serviceWorker" in navigator) ||
    !("PushManager" in window) ||
    !("Notification" in window)
  ) {
    return;
  }

  let publicKey = null;
  try {
    const keyInfo = await getVapidPublicKey();
    publicKey = keyInfo && keyInfo.configured ? keyInfo.public_key : null;
  } catch {
    return;
  }
  if (!publicKey) return;

  if (Notification.permission === "granted") {
    try {
      await ensureSubscribed(publicKey);
    } catch {
      // Best-effort auto-subscription
    }
    return;
  }

  if (Notification.permission === "denied") return;

  const tryRequestAndSubscribe = async () => {
    try {
      const permission = await Notification.requestPermission();
      if (permission === "granted") {
        await ensureSubscribed(publicKey);
        return true;
      }
    } catch {
      // Browser may require a user gesture
    }
    return false;
  };

  const ok = await tryRequestAndSubscribe();
  if (!ok && Notification.permission === "default") {
    document.addEventListener(
      "click",
      () => {
        if (Notification.permission === "default") {
          tryRequestAndSubscribe();
        }
      },
      { once: true }
    );
  }
}

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}
