import { createHousehold, getToken, joinHousehold, recoverSession, setToken } from "../api.js";
import "../pwa.js";

const MEMBER_COLORS = [
  "#2A7F85",
  "#7A4A7D",
  "#B5622F",
  "#4A5AA8",
  "#6E8B3D",
  "#B84A6B",
];

if (getToken()) {
  window.location.replace("list.html");
}

let mode = "join"; // "join" | "create" | "recover"
let selectedColor = MEMBER_COLORS[0];

const tabCreate = document.getElementById("tab-create");
const tabJoin = document.getElementById("tab-join");
const tabRecover = document.getElementById("tab-recover");
const householdField = document.getElementById("field-household-name");
const householdInput = document.getElementById("input-household-name");
const codeField = document.getElementById("field-invite-code");
const codeInput = document.getElementById("input-invite-code");
const recoveryField = document.getElementById("field-recovery-key");
const recoveryInput = document.getElementById("input-recovery-key");
const displayNameField = document.getElementById("field-display-name");
const colorField = document.getElementById("field-color");
const nameInput = document.getElementById("input-display-name");
const colorPicker = document.getElementById("color-picker");
const submitBtn = document.getElementById("submit-btn");
const errorBox = document.getElementById("auth-error");
const form = document.getElementById("auth-form");
const recoveryDoneCard = document.getElementById("recovery-done-card");
const recoveryDoneKeyEl = document.getElementById("recovery-done-key");
const recoveryDoneCopyBtn = document.getElementById("recovery-done-copy");
const recoveryDoneContinueBtn = document.getElementById("recovery-done-continue");

function renderColors() {
  colorPicker.replaceChildren();
  for (const color of MEMBER_COLORS) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "color-dot";
    btn.style.backgroundColor = color;
    btn.setAttribute("role", "radio");
    btn.setAttribute("aria-checked", String(color === selectedColor));
    btn.setAttribute("aria-label", `اختيار اللون ${color}`);
    if (color === selectedColor) {
      btn.textContent = "✓";
    }
    btn.addEventListener("click", () => {
      selectedColor = color;
      renderColors();
    });
    colorPicker.appendChild(btn);
  }
}

function setMode(nextMode) {
  mode = nextMode;
  const isCreate = mode === "create";
  const isJoin = mode === "join";
  const isRecover = mode === "recover";
  tabCreate.setAttribute("aria-selected", String(isCreate));
  tabJoin.setAttribute("aria-selected", String(isJoin));
  tabRecover.setAttribute("aria-selected", String(isRecover));
  householdField.hidden = !isCreate;
  householdInput.required = isCreate;
  codeField.hidden = !isJoin;
  codeInput.required = isJoin;
  recoveryField.hidden = !isRecover;
  recoveryInput.required = isRecover;
  displayNameField.hidden = isRecover;
  nameInput.required = !isRecover;
  colorField.hidden = isRecover;
  submitBtn.textContent = isCreate ? "أنشئ البيت" : isRecover ? "استرد الحساب" : "ادخل";
  errorBox.hidden = true;
}

function showError(message) {
  errorBox.textContent = message;
  errorBox.hidden = false;
}

function showRecoveryKeyStep(recoveryKey) {
  form.hidden = true;
  recoveryDoneKeyEl.textContent = recoveryKey;
  recoveryDoneCard.hidden = false;
  recoveryDoneCopyBtn.focus();
}

recoveryDoneCopyBtn.addEventListener("click", async () => {
  const key = recoveryDoneKeyEl.textContent.trim();
  if (!key) return;
  try {
    await navigator.clipboard.writeText(key);
    recoveryDoneCopyBtn.textContent = "تم النسخ ✓";
  } catch {
    recoveryDoneCopyBtn.textContent = "انسخ يدوياً";
  }
});

recoveryDoneContinueBtn.addEventListener("click", () => {
  window.location.replace("list.html");
});

tabCreate.addEventListener("click", () => setMode("create"));
tabJoin.addEventListener("click", () => setMode("join"));
tabRecover.addEventListener("click", () => setMode("recover"));

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  errorBox.hidden = true;
  submitBtn.disabled = true;

  try {
    if (mode === "recover") {
      const key = recoveryInput.value.trim();
      if (!key) {
        showError("اكتب مفتاح الاسترداد.");
        return;
      }
      const res = await recoverSession(key);
      setToken(res.member_token);
      if (res.recovery_key) {
        showRecoveryKeyStep(res.recovery_key);
        return;
      }
      window.location.replace("list.html");
      return;
    }

    const displayName = nameInput.value.trim();
    if (!displayName) {
      showError("اكتب اسمك أولاً.");
      return;
    }

    let res;
    if (mode === "create") {
      const householdName = householdInput.value.trim();
      if (!householdName) {
        showError("اكتب اسم البيت.");
        return;
      }
      res = await createHousehold({
        household_name: householdName,
        display_name: displayName,
        color: selectedColor,
      });
    } else {
      const inviteCode = codeInput.value.trim();
      if (!inviteCode) {
        showError("اكتب كود البيت.");
        return;
      }
      res = await joinHousehold({
        invite_code: inviteCode,
        display_name: displayName,
        color: selectedColor,
      });
    }

    setToken(res.member_token);
    if (res.recovery_key) {
      showRecoveryKeyStep(res.recovery_key);
      return;
    }

    window.location.replace("list.html");
  } catch (err) {
    if (err.status === 404) {
      showError(
        mode === "recover"
          ? "مفتاح الاسترداد غير صحيح. تأكد منه وجرب مرة ثانية."
          : "كود البيت غير صحيح. تأكد منه وجرب مرة ثانية."
      );
    } else if (err.status === 429) {
      showError("محاولات كثيرة خاطئة. انتظر 15 دقيقة وجرب مرة ثانية.");
    } else {
      showError(err.message || "تعذر إتمام الطلب.");
    }
  } finally {
    submitBtn.disabled = false;
  }
});

renderColors();
setMode("join");
