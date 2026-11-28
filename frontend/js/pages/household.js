import {
  clearToken,
  getVapidPublicKey,
  removeMember,
  rotateInviteCode,
  sendTestPush,
  subscribePush,
  unsubscribePush,
} from "../api.js";
import { showToast } from "../components/toast.js";
import { requireAuth } from "../guard.js";
import { initShell } from "../shell.js";

const titleEl = document.getElementById("household-title");
const subtitleEl = document.getElementById("household-subtitle");
const errorEl = document.getElementById("household-error");
const inviteCodeEl = document.getElementById("invite-code-value");
const copyInviteBtn = document.getElementById("copy-invite-btn");
const rotateInviteBtn = document.getElementById("rotate-invite-btn");
const membersListEl = document.getElementById("members-list");
const logoutBtn = document.getElementById("logout-btn");
const removeBackdrop = document.getElementById("remove-dialog-backdrop");
const removeMessageEl = document.getElementById("remove-dialog-message");
const removeErrorEl = document.getElementById("remove-dialog-error");
const removeCloseBtn = document.getElementById("remove-dialog-close");
const removeCancelBtn = document.getElementById("remove-dialog-cancel");
const removeConfirmBtn = document.getElementById("remove-dialog-confirm");
const logoutBackdrop = document.getElementById("logout-dialog-backdrop");
const logoutInviteCodeEl = document.getElementById("logout-invite-code");
const logoutCopyCodeBtn = document.getElementById("logout-copy-code");
const logoutCloseBtn = document.getElementById("logout-dialog-close");
const logoutCancelBtn = document.getElementById("logout-dialog-cancel");
const logoutConfirmBtn = document.getElementById("logout-dialog-confirm");
const pushStatusTextEl = document.getElementById("push-status-text");
const pushToggleBtn = document.getElementById("push-toggle-btn");
const pushTestBtn = document.getElementById("push-test-btn");
const pwaInstallBtn = document.getElementById("pwa-install-btn");
const pwaInstallHelpEl = document.getElementById("pwa-install-help");
const toastRoot = document.getElementById("toast-root");

function notify(message) {
  if (toastRoot) showToast(toastRoot, message);
}

const isStandalone =
  window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
if (isStandalone && pwaInstallBtn) {
  pwaInstallBtn.hidden = true;
}

let deferredInstallPrompt = null;
window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  deferredInstallPrompt = event;
  if (pwaInstallBtn && !isStandalone) pwaInstallBtn.hidden = false;
});
window.addEventListener("appinstalled", () => {
  deferredInstallPrompt = null;
  if (pwaInstallBtn) pwaInstallBtn.hidden = true;
  if (pwaInstallHelpEl) pwaInstallHelpEl.hidden = true;
});
if (pwaInstallBtn) {
  pwaInstallBtn.addEventListener("click", async () => {
    if (deferredInstallPrompt) {
      deferredInstallPrompt.prompt();
      const choice = await deferredInstallPrompt.userChoice;
      if (choice && choice.outcome === "accepted") {
        notify("جاري تثبيت التطبيق…");
      }
      deferredInstallPrompt = null;
      return;
    }
    if (pwaInstallHelpEl) {
      const isIos = /iphone|ipad|ipod/i.test(navigator.userAgent);
      pwaInstallHelpEl.textContent = isIos
        ? "على آيفون (Safari): اضغط زر المشاركة في الأسفل ثم اختر «إضافة إلى الشاشة الرئيسية»."
        : "على أندرويد (Chrome): اضغط قائمة المتصفح (⋮) ثم اختر «تثبيت التطبيق» أو «إضافة إلى الشاشة الرئيسية».";
      pwaInstallHelpEl.hidden = false;
    }
  });
}

let currentInviteCode = "";
let currentMembers = [];
let currentActorId = "";
let pendingRemoveMember = null;

function openRemoveDialog(member) {
  pendingRemoveMember = member;
  removeMessageEl.textContent = `هل أنت متأكد من إزالة «${member.display_name}» من البيت؟`;
  removeErrorEl.hidden = true;
  removeConfirmBtn.disabled = false;
  removeConfirmBtn.textContent = "نعم، إزالة العضو";
  removeBackdrop.hidden = false;
  removeCancelBtn.focus();
}

function closeRemoveDialog() {
  removeBackdrop.hidden = true;
  pendingRemoveMember = null;
}

function renderMembers(members, currentMemberId) {
  currentMembers = members;
  currentActorId = currentMemberId;
  subtitleEl.textContent = `${members.length} أعضاء في البيت`;
  membersListEl.replaceChildren();
  for (const member of members) {
    const li = document.createElement("li");
    li.className = "member-row";

    const dot = document.createElement("span");
    dot.className = "member-dot";
    dot.style.backgroundColor = member.color || "#2B7A78";

    const name = document.createElement("span");
    name.className = "member-name";
    name.textContent = member.display_name;

    li.appendChild(dot);
    li.appendChild(name);

    if (member.id === currentMemberId) {
      const badge = document.createElement("span");
      badge.className = "badge-muted";
      badge.textContent = "أنت";
      li.appendChild(badge);
    } else {
      const removeBtn = document.createElement("button");
      removeBtn.type = "button";
      removeBtn.className = "btn btn-text member-remove-btn";
      removeBtn.textContent = "إزالة";
      removeBtn.addEventListener("click", () => openRemoveDialog(member));
      li.appendChild(removeBtn);
    }

    membersListEl.appendChild(li);
  }
}

copyInviteBtn.addEventListener("click", async () => {
  if (!currentInviteCode) return;
  try {
    await navigator.clipboard.writeText(currentInviteCode);
    notify("تم نسخ رمز الدعوة");
  } catch {
    notify(`رمز الدعوة: ${currentInviteCode}`);
  }
});

rotateInviteBtn.addEventListener("click", async () => {
  errorEl.hidden = true;
  rotateInviteBtn.disabled = true;
  rotateInviteBtn.textContent = "جاري التجديد…";
  try {
    const res = await rotateInviteCode();
    currentInviteCode = res.invite_code || "";
    inviteCodeEl.textContent = currentInviteCode || "------";
    notify("تم تجديد رمز الدعوة");
  } catch (err) {
    errorEl.textContent = err.message || "تعذر تجديد رمز الدعوة";
    errorEl.hidden = false;
  } finally {
    rotateInviteBtn.disabled = false;
    rotateInviteBtn.textContent = "تجديد الرمز";
  }
});

function formatCode(code) {
  if (!code || code.length !== 8) return code || "";
  return `${code.slice(0, 4)}-${code.slice(4)}`;
}

function openLogoutDialog() {
  logoutInviteCodeEl.textContent = formatCode(currentInviteCode) || "----";
  logoutBackdrop.hidden = false;
  logoutCancelBtn.focus();
}

function closeLogoutDialog() {
  logoutBackdrop.hidden = true;
}

logoutBtn.addEventListener("click", openLogoutDialog);
logoutCloseBtn.addEventListener("click", closeLogoutDialog);
logoutCancelBtn.addEventListener("click", closeLogoutDialog);
logoutBackdrop.addEventListener("click", (e) => {
  if (e.target === logoutBackdrop) closeLogoutDialog();
});
logoutCopyCodeBtn.addEventListener("click", async () => {
  if (!currentInviteCode) return;
  try {
    await navigator.clipboard.writeText(currentInviteCode);
    notify("تم نسخ كود البيت");
  } catch {
    notify("انسخ الكود يدوياً: " + currentInviteCode);
  }
});
logoutConfirmBtn.addEventListener("click", () => {
  clearToken();
  window.location.href = "index.html";
});

removeCloseBtn.addEventListener("click", closeRemoveDialog);
removeCancelBtn.addEventListener("click", closeRemoveDialog);
removeBackdrop.addEventListener("click", (e) => {
  if (e.target === removeBackdrop) closeRemoveDialog();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if (!removeBackdrop.hidden) closeRemoveDialog();
    if (!logoutBackdrop.hidden) closeLogoutDialog();
  }
});

removeConfirmBtn.addEventListener("click", async () => {
  if (!pendingRemoveMember) return;
  const target = pendingRemoveMember;
  removeErrorEl.hidden = true;
  removeConfirmBtn.disabled = true;
  removeConfirmBtn.textContent = "جاري الإزالة…";
  try {
    await removeMember(target.id);
    const next = currentMembers.filter((m) => m.id !== target.id);
    closeRemoveDialog();
    renderMembers(next, currentActorId);
    notify(`تمت إزالة ${target.display_name}`);
  } catch (err) {
    removeErrorEl.textContent = err.message || "تعذر إزالة العضو";
    removeErrorEl.hidden = false;
    removeConfirmBtn.disabled = false;
    removeConfirmBtn.textContent = "نعم، إزالة العضو";
  }
});

async function init() {
  if (!requireAuth()) return;
  const me = await initShell("household");
  if (!me) {
    errorEl.textContent = "تعذر تحميل بيانات البيت";
    errorEl.hidden = false;
    return;
  }

  titleEl.textContent = me.household.name;
  const count = Array.isArray(me.members) ? me.members.length : 0;
  subtitleEl.textContent = `${count} أعضاء في البيت`;

  currentInviteCode = me.household.invite_code || "";
  inviteCodeEl.textContent = currentInviteCode || "------";
  renderMembers(me.members || [], me.member.id);
  await initPushControls();
}

let vapidPublicKey = null;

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

function setPushUiState({ text, buttonLabel, disabled = false, showTest = false, isSubscribed = false }) {
  pushStatusTextEl.textContent = text;
  pushToggleBtn.textContent = buttonLabel;
  pushToggleBtn.disabled = disabled;
  pushToggleBtn.className = isSubscribed ? "btn btn-secondary" : "btn btn-primary";
  pushTestBtn.hidden = !showTest;
}

async function refreshPushState() {
  if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) {
    setPushUiState({
      text: "هذا المتصفح لا يدعم إشعارات الخلفية.",
      buttonLabel: "غير مدعوم",
      disabled: true,
    });
    return;
  }

  if (!vapidPublicKey) {
    setPushUiState({
      text: "الإشعارات غير مفعّلة على الخادم حالياً.",
      buttonLabel: "غير متاح",
      disabled: true,
    });
    return;
  }

  if (Notification.permission === "denied") {
    setPushUiState({
      text: "تم رفض إذن الإشعارات في المتصفح. يمكنك السماح بها من إعدادات الموقع.",
      buttonLabel: "الإشعارات مرفوضة",
      disabled: true,
    });
    return;
  }

  const registration = await navigator.serviceWorker.ready;
  const sub = await registration.pushManager.getSubscription();
  if (sub) {
    setPushUiState({
      text: "الإشعارات مفعّلة على هذا الجهاز — ستصلك تنبيهات حتى عند إغلاق الموقع.",
      buttonLabel: "إيقاف الإشعارات",
      disabled: false,
      showTest: true,
      isSubscribed: true,
    });
  } else {
    setPushUiState({
      text: "فعّل الإشعارات لتصلك تنبيهات فورية عند إضافة طلبات جديدة أو شرائها.",
      buttonLabel: "تفعيل الإشعارات",
      disabled: false,
      showTest: false,
      isSubscribed: false,
    });
  }
}

async function initPushControls() {
  try {
    const keyInfo = await getVapidPublicKey();
    vapidPublicKey = keyInfo && keyInfo.configured ? keyInfo.public_key : null;
  } catch {
    vapidPublicKey = null;
  }
  await refreshPushState();
}

pushToggleBtn.addEventListener("click", async () => {
  if (!vapidPublicKey) return;
  pushToggleBtn.disabled = true;
  try {
    const registration = await navigator.serviceWorker.ready;
    const existing = await registration.pushManager.getSubscription();
    if (existing) {
      await unsubscribePush(existing.endpoint);
      await existing.unsubscribe();
      notify("تم إيقاف الإشعارات على هذا الجهاز");
    } else {
      const permission = await Notification.requestPermission();
      if (permission !== "granted") {
        await refreshPushState();
        return;
      }
      const sub = await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(vapidPublicKey),
      });
      const json = sub.toJSON();
      await subscribePush({
        endpoint: json.endpoint,
        keys: {
          p256dh: json.keys.p256dh,
          auth: json.keys.auth,
        },
      });
      notify("تم تفعيل الإشعارات بنجاح");
    }
  } catch (err) {
    notify(err.message || "تعذر تحديث إعدادات الإشعارات");
  } finally {
    await refreshPushState();
  }
});

pushTestBtn.addEventListener("click", async () => {
  pushTestBtn.disabled = true;
  try {
    const res = await sendTestPush();
    if (res && res.sent_count > 0) {
      notify("تم إرسال الإشعار التجريبي");
    } else {
      notify("لا توجد أجهزة مشتركة حالياً");
    }
  } catch (err) {
    notify(err.message || "تعذر إرسال الإشعار التجريبي");
  } finally {
    pushTestBtn.disabled = false;
  }
});

init();
