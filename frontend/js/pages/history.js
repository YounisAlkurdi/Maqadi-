import {
  ApiError,
  clearBoughtItems,
  createItem,
  getItemEvents,
  getItemHistory,
  getTrash,
  restoreItem,
} from "../api.js";
import { CATEGORY_META } from "../components/categories.js";
import { formatWhen } from "../components/time.js";
import { showToast } from "../components/toast.js";
import { requireAuth } from "../guard.js";
import { initShell } from "../shell.js";

const subtitleEl = document.getElementById("history-subtitle");
const errorEl = document.getElementById("history-error");
const listEl = document.getElementById("history-list");
const clearBoughtBtn = document.getElementById("clear-bought-btn");
const tabsEl = document.getElementById("history-tabs");
const toastRoot = document.getElementById("toast-root");

let membersById = new Map();
let activeTab = "bought";
let isAdmin = false;

function memberName(memberId) {
  if (!memberId) return "—";
  const m = membersById.get(memberId);
  return m ? m.display_name : "—";
}

function renderEmpty(titleText, bodyText) {
  subtitleEl.textContent = titleText;
  const card = document.createElement("div");
  card.className = "card shop-empty-card";
  const msg = document.createElement("p");
  msg.className = "page-subtitle";
  msg.textContent = bodyText;
  card.appendChild(msg);
  listEl.appendChild(card);
}

function renderBoughtHistory(items) {
  listEl.replaceChildren();
  if (!items || items.length === 0) {
    renderEmpty("لا توجد مشتريات سابقة", "أي غرض تشتريه سيظهر هنا لتتمكن من إعادته للقائمة بسهولة.");
    return;
  }

  subtitleEl.textContent = `آخر ${items.length} غرض تم شراؤه`;
  const card = document.createElement("div");
  card.className = "card history-card";

  for (const item of items) {
    const row = document.createElement("div");
    row.className = "history-row";

    const info = document.createElement("div");
    info.className = "history-info";

    const name = document.createElement("div");
    name.className = "history-name";
    name.textContent = item.name;

    const meta = document.createElement("div");
    meta.className = "history-meta";

    if (item.quantity_text) {
      const qty = document.createElement("span");
      qty.textContent = item.quantity_text;
      meta.appendChild(qty);
    }

    const catMeta = CATEGORY_META[item.category] || CATEGORY_META.other;
    const cat = document.createElement("span");
    cat.textContent = catMeta.label;
    meta.appendChild(cat);

    if (item.bought_by_member_id && membersById.has(item.bought_by_member_id)) {
      const buyer = document.createElement("span");
      buyer.textContent = `اشتراه ${memberName(item.bought_by_member_id)} · ${formatWhen(item.bought_at)}`;
      meta.appendChild(buyer);
    }

    info.appendChild(name);
    info.appendChild(meta);

    const readdBtn = document.createElement("button");
    readdBtn.type = "button";
    readdBtn.className = "btn btn-secondary";
    readdBtn.textContent = "أضف للقائمة";
    readdBtn.addEventListener("click", async () => {
      readdBtn.disabled = true;
      try {
        await createItem({
          name: item.name,
          quantity_text: item.quantity_text || null,
          category: item.category || "other",
          urgency: "normal",
        });
        showToast(toastRoot, `تمت إضافة "${item.name}" للقائمة`);
      } catch (err) {
        if (err instanceof ApiError && err.status === 409) {
          showToast(toastRoot, `"${item.name}" موجود أصلاً في القائمة`);
        } else {
          errorEl.textContent = err.message || "تعذر إضافة الغرض";
          errorEl.hidden = false;
        }
      } finally {
        readdBtn.disabled = false;
      }
    });

    row.appendChild(info);
    row.appendChild(readdBtn);
    card.appendChild(row);
  }

  listEl.appendChild(card);
}

function renderTrash(items) {
  listEl.replaceChildren();
  if (!items || items.length === 0) {
    renderEmpty("سلة المحذوفات فاضية", "الأغراض المحذوفة تبقى هنا لمدة 30 يوماً قبل الحذف النهائي.");
    return;
  }

  subtitleEl.textContent = `${items.length} أغراض في سلة المحذوفات`;
  const card = document.createElement("div");
  card.className = "card history-card";

  for (const item of items) {
    const row = document.createElement("div");
    row.className = "history-row";

    const info = document.createElement("div");
    info.className = "history-info";

    const name = document.createElement("div");
    name.className = "history-name";
    name.textContent = item.name;

    const meta = document.createElement("div");
    meta.className = "history-meta";
    const deletedBy = memberName(item.deleted_by_member_id);
    meta.textContent = `حذفه ${deletedBy} · ${formatWhen(item.deleted_at)}`;

    info.appendChild(name);
    info.appendChild(meta);

    const restoreBtn = document.createElement("button");
    restoreBtn.type = "button";
    restoreBtn.className = "btn btn-secondary";
    restoreBtn.textContent = "استرجاع";
    restoreBtn.addEventListener("click", async () => {
      restoreBtn.disabled = true;
      try {
        await restoreItem(item.id);
        showToast(toastRoot, `تم استرجاع "${item.name}"`);
        await loadActiveTab();
      } catch (err) {
        errorEl.textContent = err.message || "تعذر استرجاع الغرض";
        errorEl.hidden = false;
      } finally {
        restoreBtn.disabled = false;
      }
    });

    row.appendChild(info);
    row.appendChild(restoreBtn);
    card.appendChild(row);
  }

  listEl.appendChild(card);
}

function formatEventDescription(ev) {
  let payload = {};
  try {
    payload = JSON.parse(ev.payload_json || "{}");
  } catch {
    payload = {};
  }
  const itemName = payload.name || "";
  switch (ev.event_type) {
    case "item.added":
      return `أضاف «${itemName}»`;
    case "item.edited":
      return `عدّل «${itemName}»`;
    case "item.bought":
      return `اشترى «${itemName}»`;
    case "item.unbought":
      return `أرجع «${itemName}» للقائمة`;
    case "item.cancelled":
      return `ألغى «${itemName}»`;
    case "item.assigned":
      return `عيّن «${itemName}» لـ ${memberName(payload.assignee_id)}`;
    case "item.unassigned":
      return `ألغى تعيين «${itemName}»`;
    case "item.deleted":
      return `حذف «${itemName}»`;
    case "item.restored":
      return `استرجع «${itemName}»`;
    case "member.role_changed":
      return `غيّر صلاحية ${payload.target_name || "عضو"} إلى ${payload.new === "admin" ? "مدير البيت" : "فرد"}`;
    default:
      return ev.event_type;
  }
}

function renderEvents(events) {
  listEl.replaceChildren();
  if (!events || events.length === 0) {
    renderEmpty("لا توجد أحداث مسجلة", "ستظهر هنا كل التغييرات في القائمة والأعضاء.");
    return;
  }

  subtitleEl.textContent = `آخر ${events.length} حدث`;
  const card = document.createElement("div");
  card.className = "card history-card";

  for (const ev of events) {
    const row = document.createElement("div");
    row.className = "history-row";

    const info = document.createElement("div");
    info.className = "history-info";

    const title = document.createElement("div");
    title.className = "history-name";
    title.textContent = `${memberName(ev.actor_member_id)}: ${formatEventDescription(ev)}`;

    const meta = document.createElement("div");
    meta.className = "history-meta";
    meta.textContent = formatWhen(ev.created_at);

    info.appendChild(title);
    info.appendChild(meta);
    row.appendChild(info);
    card.appendChild(row);
  }

  listEl.appendChild(card);
}

async function loadActiveTab() {
  try {
    errorEl.hidden = true;
    clearBoughtBtn.hidden = !isAdmin || activeTab !== "bought";
    if (activeTab === "trash") {
      const data = await getTrash();
      renderTrash(data.items || []);
    } else if (activeTab === "events") {
      const data = await getItemEvents(100);
      renderEvents(data.events || []);
    } else {
      const data = await getItemHistory(50);
      renderBoughtHistory(data.items || []);
    }
  } catch (err) {
    errorEl.textContent = err.message || "تعذر تحميل السجل";
    errorEl.hidden = false;
  }
}

if (tabsEl) {
  tabsEl.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-tab]");
    if (!btn) return;
    activeTab = btn.dataset.tab || "bought";
    for (const tab of tabsEl.querySelectorAll("[data-tab]")) {
      const selected = tab === btn;
      tab.classList.toggle("is-active", selected);
      tab.setAttribute("aria-selected", String(selected));
    }
    loadActiveTab();
  });
}

clearBoughtBtn.addEventListener("click", async () => {
  errorEl.hidden = true;
  clearBoughtBtn.disabled = true;
  clearBoughtBtn.textContent = "جاري الأرشفة…";
  try {
    const res = await clearBoughtItems();
    const count = res.archived_count || 0;
    showToast(toastRoot, count > 0 ? `تمت أرشفة ${count} غرض` : "لا توجد أغراض مشتراة للأرشفة");
    await loadActiveTab();
  } catch (err) {
    errorEl.textContent = err.message || "تعذر أرشفة المشتراة";
    errorEl.hidden = false;
  } finally {
    clearBoughtBtn.disabled = false;
    clearBoughtBtn.textContent = "أرشفة المشتراة";
  }
});

async function init() {
  if (!requireAuth()) return;
  const me = await initShell("history");
  if (me && Array.isArray(me.members)) {
    membersById = new Map(me.members.map((m) => [m.id, m]));
  }
  isAdmin = Boolean(me && me.member && me.member.role === "admin");
  if (tabsEl) {
    tabsEl.hidden = !isAdmin;
  }
  await loadActiveTab();
}

init();
