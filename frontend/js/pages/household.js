import {
  changeMemberRole,
  clearToken,
  deleteMe,
  getVapidPublicKey,
  removeMember,
  rotateInviteCode,
  rotateRecoveryKey,
  sendTestPush,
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
const recoveryKeyValueEl = document.getElementById("recovery-key-value");
const copyRecoveryBtn = document.getElementById("copy-recovery-btn");
const regenRecoveryBtn = document.getElementById("regen-recovery-btn");
const membersListEl = document.getElementById("members-list");
const logoutBtn = document.getElementById("logout-btn");
const deleteAccountBtn = document.getElementById("delete-account-btn");
const deleteAccountBackdrop = document.getElementById("delete-account-backdrop");
const deleteAccountDialogClose = document.getElementById("delete-account-dialog-close");
const deleteAccountDialogCancel = document.getElementById("delete-account-dialog-cancel");
const deleteAccountDialogConfirm = document.getElementById("delete-account-dialog-confirm");
const deleteAccountDialogError = document.getElementById("delete-account-dialog-error");
const removeBackdrop = document.getElementById("remove-dialog-backdrop");
const removeMessageEl = document.getElementById("remove-dialog-message");
const removeErrorEl = document.getElementById("remove-dialog-error");
const removeCloseBtn = document.getElementById("remove-dialog-close");
const removeCancelBtn = document.getElementById("remove-dialog-cancel");
const removeConfirmBtn = document.getElementById("remove-dialog-confirm");
const logoutBackdrop = document.getElementById("logout-dialog-backdrop");
const logoutMessageEl = document.getElementById("logout-dialog-message");
const logoutRecoverySection = document.getElementById("logout-recovery-section");
const logoutRecoveryCodeEl = document.getElementById("logout-recovery-code");
const logoutCopyRecoveryBtn = document.getElementById("logout-copy-recovery");
const logoutRegenRecoveryBtn = document.getElementById("logout-regen-recovery");
const logoutRecoveryAck = document.getElementById("logout-recovery-ack");
const logoutCloseBtn = document.getElementById("logout-dialog-close");
const logoutCancelBtn = document.getElementById("logout-dialog-cancel");
const logoutConfirmBtn = document.getElementById("logout-dialog-confirm");
const pushStatusTextEl = document.getElementById("push-status-text");
const pushTestBtn = document.getElementById("push-test-btn");
const toastRoot = document.getElementById("toast-root");

function notify(message) {
  if (toastRoot) showToast(toastRoot, message);
}

let currentInviteCode = "";
let currentMembers = [];
let currentActorId = "";
let currentIsAdmin = false;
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

function renderMembers(members, currentMemberId, isAdmin = currentIsAdmin) {
  currentMembers = members;
  currentActorId = currentMemberId;
  currentIsAdmin = isAdmin;
  const adminCount = members.filter((m) => m.role === "admin").length;
  deleteAccountBtn.hidden = isAdmin && adminCount <= 1 && members.length > 1;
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

    if (member.role === "admin") {
      const adminBadge = document.createElement("span");
      adminBadge.className = "badge-muted";
      adminBadge.textContent = "مدير البيت";
      li.appendChild(adminBadge);
    }

    if (member.id === currentMemberId) {
      const badge = document.createElement("span");
      badge.className = "badge-muted";
      badge.textContent = "أنت";
      li.appendChild(badge);
    } else if (isAdmin) {
      if (member.role !== "admin" || adminCount > 1) {
        const nextRole = member.role === "admin" ? "member" : "admin";
        const roleBtn = document.createElement("button");
        roleBtn.type = "button";
        roleBtn.className = "btn btn-text";
        roleBtn.textContent = nextRole === "admin" ? "ترقية لمدير" : "إزالة الإدارة";
        roleBtn.addEventListener("click", async () => {
          roleBtn.disabled = true;
          try {
            const updated = await changeMemberRole(member.id, nextRole);
            const next = currentMembers.map((m) => (m.id === updated.id ? updated : m));
            renderMembers(next, currentActorId, currentIsAdmin);
            notify(
              nextRole === "admin"
                ? `تمت ترقية ${member.display_name} لمدير البيت`
                : `تمت إزالة صلاحية الإدارة عن ${member.display_name}`
            );
          } catch (err) {
            errorEl.textContent = err.message || "تعذر تحديث الدور";
            errorEl.hidden = false;
            roleBtn.disabled = false;
          }
        });
        li.appendChild(roleBtn);
      }

      if (member.role !== "admin" || adminCount > 1) {
        const removeBtn = document.createElement("button");
        removeBtn.type = "button";
        removeBtn.className = "btn btn-text member-remove-btn";
        removeBtn.textContent = "إزالة";
        removeBtn.addEventListener("click", () => openRemoveDialog(member));
        li.appendChild(removeBtn);
      }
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

const RECOVERY_CACHE_KEY = "maqadi_pending_recovery_key";
let currentRecoveryKey = sessionStorage.getItem(RECOVERY_CACHE_KEY) || "";
let recoveryKeyCopied = false;

function updateLogoutConfirmState() {
  logoutConfirmBtn.disabled = !(recoveryKeyCopied && logoutRecoveryAck.checked);
}

function setRecoveryCodeStatus(text, isKey = false) {
  for (const el of [logoutRecoveryCodeEl, recoveryKeyValueEl]) {
    if (!el) continue;
    el.textContent = text;
    if (isKey) {
      el.className = "invite-code-text";
      el.setAttribute("dir", "ltr");
    } else {
      el.className = "page-subtitle";
      el.setAttribute("dir", "rtl");
    }
  }
}

async function generateAndStoreRecoveryKey() {
  setRecoveryCodeStatus("جاري التوليد…", false);
  logoutCopyRecoveryBtn.disabled = true;
  logoutRegenRecoveryBtn.disabled = true;
  if (copyRecoveryBtn) copyRecoveryBtn.disabled = true;
  if (regenRecoveryBtn) regenRecoveryBtn.disabled = true;
  recoveryKeyCopied = false;
  updateLogoutConfirmState();

  try {
    const res = await rotateRecoveryKey();
    currentRecoveryKey = res.recovery_key || "";
    if (currentRecoveryKey) {
      sessionStorage.setItem(RECOVERY_CACHE_KEY, currentRecoveryKey);
      setRecoveryCodeStatus(currentRecoveryKey, true);
      logoutCopyRecoveryBtn.disabled = false;
      if (copyRecoveryBtn) copyRecoveryBtn.disabled = false;
    } else {
      setRecoveryCodeStatus("تعذر توليد المفتاح", false);
    }
  } catch (err) {
    if (err && err.status === 401) {
      sessionStorage.removeItem(RECOVERY_CACHE_KEY);
      clearToken();
      window.location.replace("index.html");
      return;
    }
    setRecoveryCodeStatus("تعذر توليد المفتاح", false);
  } finally {
    logoutRegenRecoveryBtn.disabled = false;
    if (regenRecoveryBtn) regenRecoveryBtn.disabled = false;
  }
}

async function openLogoutDialog() {
  const adminCount = currentMembers.filter((m) => m.role === "admin").length;
  const soleAdminWithOthers = currentIsAdmin && adminCount <= 1 && currentMembers.length > 1;

  recoveryKeyCopied = false;
  logoutRecoveryAck.checked = false;

  if (soleAdminWithOthers) {
    logoutMessageEl.textContent =
      "لا يمكنك تسجيل الخروج وأنت المدير الوحيد للبيت مع وجود أعضاء. رقِّ فرداً آخر لمدير البيت أولاً.";
    logoutRecoverySection.hidden = true;
    logoutConfirmBtn.hidden = true;
    logoutBackdrop.hidden = false;
    logoutCancelBtn.focus();
    return;
  }

  logoutMessageEl.textContent =
    "للعودة لحسابك لاحقاً من أي جهاز، انسخ مفتاح الاسترداد وأكّد حفظه قبل الخروج:";
  logoutRecoverySection.hidden = false;
  logoutConfirmBtn.hidden = false;
  logoutConfirmBtn.disabled = true;
  logoutBackdrop.hidden = false;
  logoutCancelBtn.focus();

  if (currentRecoveryKey) {
    setRecoveryCodeStatus(currentRecoveryKey, true);
    logoutCopyRecoveryBtn.disabled = false;
    return;
  }

  await generateAndStoreRecoveryKey();
}

logoutRegenRecoveryBtn.addEventListener("click", generateAndStoreRecoveryKey);
if (regenRecoveryBtn) {
  regenRecoveryBtn.addEventListener("click", generateAndStoreRecoveryKey);
}

async function copyCurrentRecoveryKey() {
  if (!currentRecoveryKey) return;
  try {
    await navigator.clipboard.writeText(currentRecoveryKey);
    notify("تم نسخ مفتاح الاسترداد");
  } catch {
    notify(`انسخ المفتاح يدوياً: ${currentRecoveryKey}`);
  }
  recoveryKeyCopied = true;
  updateLogoutConfirmState();
}

logoutCopyRecoveryBtn.addEventListener("click", copyCurrentRecoveryKey);
if (copyRecoveryBtn) {
  copyRecoveryBtn.addEventListener("click", copyCurrentRecoveryKey);
}

if (currentRecoveryKey) {
  setRecoveryCodeStatus(currentRecoveryKey, true);
  if (copyRecoveryBtn) copyRecoveryBtn.disabled = false;
} else {
  if (recoveryKeyValueEl) {
    recoveryKeyValueEl.textContent = "اضغط «توليد مفتاح جديد» لإصدار مفتاح";
    recoveryKeyValueEl.className = "page-subtitle";
    recoveryKeyValueEl.setAttribute("dir", "rtl");
  }
  if (copyRecoveryBtn) copyRecoveryBtn.disabled = true;
}

logoutRecoveryAck.addEventListener("change", updateLogoutConfirmState);

function closeLogoutDialog() {
  logoutBackdrop.hidden = true;
}

logoutBtn.addEventListener("click", openLogoutDialog);
logoutCloseBtn.addEventListener("click", closeLogoutDialog);
logoutCancelBtn.addEventListener("click", closeLogoutDialog);
logoutBackdrop.addEventListener("click", (e) => {
  if (e.target === logoutBackdrop) closeLogoutDialog();
});
logoutConfirmBtn.addEventListener("click", () => {
  sessionStorage.removeItem(RECOVERY_CACHE_KEY);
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
    if (!deleteAccountBackdrop.hidden) closeDeleteAccountDialog();
  }
});

function openDeleteAccountDialog() {
  deleteAccountDialogError.hidden = true;
  deleteAccountDialogConfirm.disabled = false;
  deleteAccountDialogConfirm.textContent = "نعم، احذف حسابي";
  deleteAccountBackdrop.hidden = false;
  deleteAccountDialogCancel.focus();
}

function closeDeleteAccountDialog() {
  deleteAccountBackdrop.hidden = true;
}

deleteAccountBtn.addEventListener("click", openDeleteAccountDialog);
deleteAccountDialogClose.addEventListener("click", closeDeleteAccountDialog);
deleteAccountDialogCancel.addEventListener("click", closeDeleteAccountDialog);
deleteAccountBackdrop.addEventListener("click", (e) => {
  if (e.target === deleteAccountBackdrop) closeDeleteAccountDialog();
});

deleteAccountDialogConfirm.addEventListener("click", async () => {
  deleteAccountDialogError.hidden = true;
  deleteAccountDialogConfirm.disabled = true;
  deleteAccountDialogConfirm.textContent = "جاري الحذف…";
  try {
    await deleteMe();
    clearToken();
    window.location.href = "index.html";
  } catch (err) {
    deleteAccountDialogError.textContent = err.message || "تعذر حذف الحساب، حاول مجدداً";
    deleteAccountDialogError.hidden = false;
    deleteAccountDialogConfirm.disabled = false;
    deleteAccountDialogConfirm.textContent = "نعم، احذف حسابي";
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
  currentIsAdmin = me.member.role === "admin";
  rotateInviteBtn.hidden = !currentIsAdmin;
  renderMembers(me.members || [], me.member.id, currentIsAdmin);
  await initPushControls();
}

async function refreshPushStatus() {
  if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) {
    pushStatusTextEl.textContent = "هذا المتصفح لا يدعم إشعارات الخلفية.";
    pushTestBtn.hidden = true;
    return;
  }

  let configured = false;
  try {
    const keyInfo = await getVapidPublicKey();
    configured = Boolean(keyInfo && keyInfo.configured && keyInfo.public_key);
  } catch {
    configured = false;
  }

  if (!configured) {
    pushStatusTextEl.textContent = "الإشعارات غير مفعّلة على الخادم حالياً.";
    pushTestBtn.hidden = true;
    return;
  }

  if (Notification.permission === "denied") {
    pushStatusTextEl.textContent = "تم رفض إذن الإشعارات في المتصفح. يمكنك السماح بها من إعدادات الموقع.";
    pushTestBtn.hidden = true;
    return;
  }

  const registration = await navigator.serviceWorker.ready;
  const sub = await registration.pushManager.getSubscription();
  if (sub) {
    pushStatusTextEl.textContent = "الإشعارات مفعّلة تلقائياً على هذا الجهاز — ستصلك تنبيهات حتى عند إغلاق الموقع.";
    pushTestBtn.hidden = false;
  } else {
    pushStatusTextEl.textContent = "سيتم تفعيل الإشعارات تلقائياً عند السماح بالإذن في المتصفح.";
    pushTestBtn.hidden = true;
  }
}

async function initPushControls() {
  await refreshPushStatus();
}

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
