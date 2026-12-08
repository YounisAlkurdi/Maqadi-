import { assignItem, confirmPaste, createItem, deleteItem, getSuggestions, listItems, previewPaste, restoreItem, setItemStatus, unassignItem, updateItem } from "../api.js";
import { CATEGORY_META, CATEGORY_ORDER } from "../components/categories.js";
import { renderCategoryGroup } from "../components/category-group.js";
import { suggestCategory } from "../components/keywords.js";
import { showToast } from "../components/toast.js";
import { requireAuth } from "../guard.js";
import { initShell } from "../shell.js";
import { initVoiceInput } from "../voice.js";

const POLL_INTERVAL_MS = 5000;

// --- Autocomplete state ---
let _suggestions = [];

async function loadSuggestions() {
  try {
    _suggestions = await getSuggestions();
  } catch {
    _suggestions = [];
  }
}

function buildAutocomplete(inputEl) {
  const wrapper = inputEl.parentElement;
  wrapper.style.position = "relative";

  const list = document.createElement("ul");
  list.id = "autocomplete-list";
  list.setAttribute("role", "listbox");
  list.setAttribute("aria-label", "اقتراحات الأغراض");
  list.style.cssText = [
    "position:absolute",
    "inset-block-start:100%",
    "inset-inline-start:0",
    "inset-inline-end:0",
    "z-index:200",
    "background:var(--color-surface)",
    "border:1px solid var(--color-border)",
    "border-radius:var(--radius-md)",
    "box-shadow:var(--shadow-md)",
    "max-height:220px",
    "overflow-y:auto",
    "padding:0",
    "margin:0",
    "list-style:none",
    "display:none",
  ].join(";");
  wrapper.appendChild(list);

  function closeList() {
    list.style.display = "none";
    list.replaceChildren();
  }

  function showSuggestions(query) {
    const q = query.trim();
    if (!q || _suggestions.length === 0) { closeList(); return; }

    const matches = _suggestions.filter((s) =>
      s.includes(q) || s.startsWith(q)
    ).slice(0, 8);

    if (matches.length === 0) { closeList(); return; }

    list.replaceChildren();
    matches.forEach((name) => {
      const li = document.createElement("li");
      li.setAttribute("role", "option");
      li.style.cssText = "padding:var(--space-2) var(--space-3);cursor:pointer;";
      li.textContent = name;
      li.addEventListener("mousedown", (e) => {
        e.preventDefault();
        inputEl.value = name;
        inputEl.dispatchEvent(new Event("input"));
        closeList();
        inputEl.focus();
      });
      li.addEventListener("mouseover", () => { li.style.background = "var(--color-surface-raised)"; });
      li.addEventListener("mouseout", () => { li.style.background = ""; });
      list.appendChild(li);
    });
    list.style.display = "block";
  }

  inputEl.addEventListener("input", () => showSuggestions(inputEl.value));
  inputEl.addEventListener("blur", () => setTimeout(closeList, 150));
  inputEl.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeList();
  });
}

function addToSuggestions(name) {
  if (name && !_suggestions.includes(name)) {
    _suggestions.unshift(name);
  }
}

const state = {
  items: [],
  etag: null,
  sort: "default",
  filter: "all",
  currentMember: null,
  membersById: new Map(),
  collapsedGroups: new Set(["__bought__"]),
  pollTimer: null,
  quickUrgent: false,
  quickCategoryTouched: false,
  duplicateItemId: null,
  editingItem: null,
  editUrgent: false,
  pastePreviewItems: [],
};

const subtitleEl = document.getElementById("list-subtitle");
const errorEl = document.getElementById("list-error");
const contentEl = document.getElementById("list-content");
const listSortEl = document.getElementById("list-sort");
const listFiltersEl = document.getElementById("list-filters");
const toastRoot = document.getElementById("toast-root");

// Quick-add elements
const quickForm = document.getElementById("quick-add-form");
const quickName = document.getElementById("quick-add-name");
const quickExtras = document.getElementById("quick-add-extras");
const quickQty = document.getElementById("quick-add-qty");
const quickNote = document.getElementById("quick-add-note");
const quickCategory = document.getElementById("quick-add-category");
const quickAssignee = document.getElementById("quick-add-assignee");
const quickUrgentBtn = document.getElementById("quick-add-urgent");
const quickMoreBtn = document.getElementById("quick-add-more");
const quickError = document.getElementById("quick-add-error");
const quickDup = document.getElementById("quick-add-dup");
const quickDupEdit = document.getElementById("quick-add-dup-edit");
const quickDupCancel = document.getElementById("quick-add-dup-cancel");
const fabAdd = document.getElementById("fab-add");

// Voice input wiring (next to Quick-Add)
const voiceBtn = document.getElementById("voice-btn");
const voiceStatusEl = document.getElementById("voice-status");
initVoiceInput({
  textarea: quickName,
  btn: voiceBtn,
  statusEl: voiceStatusEl,
  onTranscript: async (transcript) => {
    openPasteModal("voice");
    pasteTextarea.value = transcript;
    pasteError.hidden = true;
    pasteExtractBtn.disabled = true;
    pasteExtractBtn.textContent = "جاري الاستخراج…";
    try {
      const data = await previewPaste(transcript);
      renderPastePreview(data);
    } catch (err) {
      pasteError.textContent = err.message || "تعذر استخراج الأغراض";
      pasteError.hidden = false;
    } finally {
      pasteExtractBtn.disabled = false;
      pasteExtractBtn.textContent = "استخرج الأغراض";
    }
  },
});

// Edit dialog elements
const editBackdrop = document.getElementById("edit-dialog-backdrop");
const editForm = document.getElementById("edit-dialog-form");
const editName = document.getElementById("edit-name");
const editQty = document.getElementById("edit-qty");
const editNote = document.getElementById("edit-note");
const editCategory = document.getElementById("edit-category");
const editAssignee = document.getElementById("edit-assignee");
const editUrgentBtn = document.getElementById("edit-urgent");
const editError = document.getElementById("edit-error");
const editDeleteBtn = document.getElementById("edit-delete");
const editCancelBtn = document.getElementById("edit-cancel");
const editCloseBtn = document.getElementById("edit-dialog-close");

function populateCategorySelect(selectEl) {
  selectEl.replaceChildren();
  for (const key of CATEGORY_ORDER) {
    const opt = document.createElement("option");
    opt.value = key;
    opt.textContent = CATEGORY_META[key].label;
    selectEl.appendChild(opt);
  }
}

function populateAssigneeSelect(selectEl, selectedId = "") {
  if (!selectEl) return;
  selectEl.replaceChildren();
  const noneOpt = document.createElement("option");
  noneOpt.value = "";
  noneOpt.textContent = "غير معيّن";
  selectEl.appendChild(noneOpt);
  for (const member of state.membersById.values()) {
    const opt = document.createElement("option");
    opt.value = member.id;
    const isMe = state.currentMember && state.currentMember.id === member.id;
    opt.textContent = isMe ? `${member.display_name} (أنا)` : member.display_name;
    selectEl.appendChild(opt);
  }
  selectEl.value = selectedId || "";
}

function renderEmptyState() {
  const card = document.createElement("section");
  card.className = "card empty-state";

  const title = document.createElement("h2");
  title.className = "empty-state-title";
  title.textContent = "القائمة فاضية حالياً";

  const body = document.createElement("p");
  body.className = "empty-state-body";
  body.textContent =
    "ابدأ بإضافة غرض من شريط الإضافة السريعة، أو الصق رسائل العائلة من الواتساب لتحويلها لقائمة مرتبة.";

  card.appendChild(title);
  card.appendChild(body);
  return card;
}

function matchesAssigneeFilter(item) {
  if (state.filter === "mine") {
    return state.currentMember && item.assigned_to_member_id === state.currentMember.id;
  }
  if (state.filter === "unassigned") {
    return !item.assigned_to_member_id;
  }
  return true;
}

function sortClientItems(items, sortMode) {
  const copy = [...items];
  if (sortMode === "newest") {
    return copy.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
  }
  if (sortMode === "oldest") {
    return copy.sort((a, b) => new Date(a.created_at) - new Date(b.created_at));
  }
  return copy.sort((a, b) => {
    const urgDiff = (a.urgency === "urgent" ? 0 : 1) - (b.urgency === "urgent" ? 0 : 1);
    if (urgDiff !== 0) return urgDiff;
    return new Date(a.created_at) - new Date(b.created_at);
  });
}

function renderList() {
  const allOpenItems = state.items.filter((i) => i.status === "open");
  const openItems = sortClientItems(allOpenItems.filter(matchesAssigneeFilter), state.sort);
  const boughtItems =
    state.filter === "all"
      ? state.items.filter((i) => i.status === "bought")
      : state.filter === "mine"
        ? state.items.filter((i) => i.status === "bought" && matchesAssigneeFilter(i))
        : [];

  subtitleEl.textContent =
    allOpenItems.length === 0
      ? "لا توجد أغراض مطلوبة"
      : `${allOpenItems.length} أغراض مطلوبة`;

  contentEl.replaceChildren();

  if (state.items.length === 0) {
    contentEl.appendChild(renderEmptyState());
    return;
  }

  if (openItems.length === 0 && boughtItems.length === 0) {
    const card = document.createElement("section");
    card.className = "card empty-state";
    const title = document.createElement("h2");
    title.className = "empty-state-title";
    title.textContent =
      state.filter === "mine"
        ? "لا توجد أغراض معيّنة لك حالياً"
        : "لا توجد أغراض غير معيّنة حالياً";
    card.appendChild(title);
    contentEl.appendChild(card);
    return;
  }

  if (state.sort === "oldest" || state.sort === "newest") {
    if (openItems.length > 0) {
      contentEl.appendChild(
        renderCategoryGroup({
          title: state.sort === "oldest" ? "الأقدم أولاً" : "الأحدث أولاً",
          items: openItems,
          membersById: state.membersById,
          currentMember: state.currentMember,
          collapsed: false,
          onToggleCollapse: () => {},
          onToggleItem: handleToggleItem,
          onEditItem: openEditDialog,
          onAssignItem: handleAssignItem,
        })
      );
    }
  } else {
    for (const catKey of CATEGORY_ORDER) {
      const groupItems = openItems.filter((i) => i.category === catKey);
      if (groupItems.length === 0) continue;

      const meta = CATEGORY_META[catKey] || { label: "أخرى" };
      contentEl.appendChild(
        renderCategoryGroup({
          title: meta.label,
          items: groupItems,
          membersById: state.membersById,
          currentMember: state.currentMember,
          collapsed: state.collapsedGroups.has(catKey),
          onToggleCollapse: () => {
            if (state.collapsedGroups.has(catKey)) {
              state.collapsedGroups.delete(catKey);
            } else {
              state.collapsedGroups.add(catKey);
            }
            renderList();
          },
          onToggleItem: handleToggleItem,
          onEditItem: openEditDialog,
          onAssignItem: handleAssignItem,
        })
      );
    }
  }

  if (boughtItems.length > 0) {
    contentEl.appendChild(
      renderCategoryGroup({
        title: "تم شراؤه",
        items: boughtItems,
        membersById: state.membersById,
        currentMember: state.currentMember,
        collapsed: state.collapsedGroups.has("__bought__"),
        onToggleCollapse: () => {
          if (state.collapsedGroups.has("__bought__")) {
            state.collapsedGroups.delete("__bought__");
          } else {
            state.collapsedGroups.add("__bought__");
          }
          renderList();
        },
        onToggleItem: handleToggleItem,
        onEditItem: openEditDialog,
        onAssignItem: handleAssignItem,
      })
    );
  }
}

async function handleAssignItem(item, memberId) {
  try {
    errorEl.hidden = true;
    const updated = memberId
      ? await assignItem(item.id, memberId)
      : await unassignItem(item.id);
    state.items = state.items.map((i) => (i.id === updated.id ? updated : i));
    state.etag = null;
    renderList();
  } catch (err) {
    errorEl.textContent = err.message || "تعذر تحديث التعيين.";
    errorEl.hidden = false;
  }
}

async function handleToggleItem(item) {
  const previousStatus = item.status;
  const nextStatus = previousStatus === "bought" ? "open" : "bought";

  state.items = state.items.map((i) =>
    i.id === item.id ? { ...i, status: nextStatus } : i
  );
  renderList();

  try {
    const updated = await setItemStatus(item.id, nextStatus);
    state.items = state.items.map((i) => (i.id === item.id ? updated : i));
    state.etag = null;
    renderList();

    if (nextStatus === "bought") {
      showToast(toastRoot, `تم شراؤه: ${item.name}`, {
        actionLabel: "تراجع",
        onAction: () => handleToggleItem(updated),
      });
    }
  } catch (err) {
    state.items = state.items.map((i) =>
      i.id === item.id ? { ...i, status: previousStatus } : i
    );
    renderList();
    errorEl.textContent = err.message || "تعذر تحديث حالة الغرض.";
    errorEl.hidden = false;
  }
}

async function submitQuickAdd({ keepOpen = false } = {}) {
  quickError.hidden = true;
  quickDup.hidden = true;

  const name = quickName.value.trim();
  if (!name) {
    quickError.textContent = "اكتب اسم الغرض أولاً.";
    quickError.hidden = false;
    quickName.focus();
    return;
  }

  try {
    const created = await createItem({
      name,
      quantity_text: quickQty.value.trim() || null,
      note: quickNote.value.trim() || null,
      category: quickCategory.value || "other",
      urgency: state.quickUrgent ? "urgent" : "normal",
      assigned_to_member_id: quickAssignee.value || null,
    });
    state.items = [created, ...state.items];
    state.etag = null;
    renderList();
    addToSuggestions(created.name);

    quickName.value = "";
    quickQty.value = "";
    quickNote.value = "";
    quickAssignee.value = "";
    state.quickUrgent = false;
    state.quickCategoryTouched = false;
    quickUrgentBtn.setAttribute("aria-pressed", "false");
    quickCategory.value = "other";

    if (keepOpen) {
      quickExtras.hidden = false;
      quickName.focus();
    } else {
      quickExtras.hidden = true;
    }
  } catch (err) {
    if (err.status === 409 && err.existingItemId) {
      state.duplicateItemId = err.existingItemId;
      quickDup.hidden = false;
    } else {
      quickError.textContent = err.message || "تعذر إضافة الغرض.";
      quickError.hidden = false;
    }
  }
}

function openEditDialog(item) {
  state.editingItem = item;
  editName.value = item.name;
  editQty.value = item.quantity_text || "";
  editNote.value = item.note || "";
  editCategory.value = item.category || "other";
  populateAssigneeSelect(editAssignee, item.assigned_to_member_id || "");
  state.editUrgent = item.urgency === "urgent";
  editUrgentBtn.setAttribute("aria-pressed", String(state.editUrgent));
  editError.hidden = true;
  editBackdrop.hidden = false;
  editName.focus();
}

function closeEditDialog() {
  editBackdrop.hidden = true;
  state.editingItem = null;
}

quickName.addEventListener("input", () => {
  const val = quickName.value.trim();
  quickExtras.hidden = val.length === 0;
  quickDup.hidden = true;
  quickError.hidden = true;
  if (!state.quickCategoryTouched) {
    quickCategory.value = suggestCategory(val);
  }
});

quickCategory.addEventListener("change", () => {
  state.quickCategoryTouched = true;
});

quickUrgentBtn.addEventListener("click", () => {
  state.quickUrgent = !state.quickUrgent;
  quickUrgentBtn.setAttribute("aria-pressed", String(state.quickUrgent));
});

quickForm.addEventListener("submit", (e) => {
  e.preventDefault();
  submitQuickAdd({ keepOpen: false });
});

quickMoreBtn.addEventListener("click", () => {
  submitQuickAdd({ keepOpen: true });
});

quickDupEdit.addEventListener("click", () => {
  const existing = state.items.find((i) => i.id === state.duplicateItemId);
  quickDup.hidden = true;
  if (existing) {
    openEditDialog(existing);
  }
});

quickDupCancel.addEventListener("click", () => {
  quickDup.hidden = true;
  state.duplicateItemId = null;
});

fabAdd.addEventListener("click", () => {
  quickExtras.hidden = false;
  quickName.focus();
  quickForm.scrollIntoView({ behavior: "smooth", block: "center" });
});

editUrgentBtn.addEventListener("click", () => {
  state.editUrgent = !state.editUrgent;
  editUrgentBtn.setAttribute("aria-pressed", String(state.editUrgent));
});

editCancelBtn.addEventListener("click", closeEditDialog);
editCloseBtn.addEventListener("click", closeEditDialog);
editBackdrop.addEventListener("click", (e) => {
  if (e.target === editBackdrop) closeEditDialog();
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !editBackdrop.hidden) {
    closeEditDialog();
  }
});

editForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.editingItem) return;

  const name = editName.value.trim();
  if (!name) {
    editError.textContent = "اكتب اسم الغرض.";
    editError.hidden = false;
    editName.focus();
    return;
  }

  try {
    const updated = await updateItem(state.editingItem.id, {
      name,
      quantity_text: editQty.value.trim() || null,
      note: editNote.value.trim() || null,
      category: editCategory.value,
      urgency: state.editUrgent ? "urgent" : "normal",
      assigned_to_member_id: editAssignee.value || null,
    });
    state.items = state.items.map((i) => (i.id === updated.id ? updated : i));
    state.etag = null;
    closeEditDialog();
    renderList();
  } catch (err) {
    editError.textContent = err.message || "تعذر حفظ التعديلات.";
    editError.hidden = false;
  }
});

editDeleteBtn.addEventListener("click", async () => {
  if (!state.editingItem) return;
  const target = state.editingItem;
  closeEditDialog();

  try {
    await deleteItem(target.id);
    state.items = state.items.filter((i) => i.id !== target.id);
    state.etag = null;
    renderList();

    const isAdmin = state.currentMember && state.currentMember.role === "admin";
    showToast(toastRoot, `تم حذف: ${target.name}`, {
      durationMs: 5000,
      actionLabel: isAdmin ? "تراجع" : null,
      onAction: isAdmin
        ? async () => {
            const restored = await restoreItem(target.id);
            state.items = [restored, ...state.items];
            state.etag = null;
            renderList();
          }
        : null,
    });
  } catch (err) {
    errorEl.textContent = err.message || "تعذر حذف الغرض.";
    errorEl.hidden = false;
  }
});

async function fetchItems({ force = false } = {}) {
  try {
    errorEl.hidden = true;
    const res = await listItems(force ? null : state.etag);
    if (res.notModified) return;
    state.items = res.data.items;
    state.etag = res.etag;
    renderList();
  } catch (err) {
    errorEl.textContent = err.message || "تعذر تحميل القائمة.";
    errorEl.hidden = false;
  }
}

function startPolling() {
  stopPolling();
  if (document.hidden) return;
  state.pollTimer = setInterval(() => {
    if (!document.hidden) {
      fetchItems();
    }
  }, POLL_INTERVAL_MS);
}

function stopPolling() {
  if (state.pollTimer) {
    clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    stopPolling();
  } else {
    fetchItems();
    startPolling();
  }
});

window.addEventListener("pageshow", (event) => {
  if (event.persisted) {
    fetchItems({ force: true });
    startPolling();
  }
});

listSortEl.addEventListener("change", () => {
  state.sort = listSortEl.value || "default";
  renderList();
});

if (listFiltersEl) {
  listFiltersEl.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-filter]");
    if (!btn) return;
    state.filter = btn.dataset.filter || "all";
    for (const chip of listFiltersEl.querySelectorAll("[data-filter]")) {
      const active = chip === btn;
      chip.classList.toggle("is-active", active);
      chip.setAttribute("aria-pressed", String(active));
    }
    renderList();
  });
}

async function init() {
  if (!requireAuth()) return;
  populateCategorySelect(quickCategory);
  populateCategorySelect(editCategory);
  const me = await initShell("list");
  if (me) {
    state.currentMember = me.member || null;
  }
  if (me && Array.isArray(me.members)) {
    state.membersById = new Map(me.members.map((m) => [m.id, m]));
  }
  populateAssigneeSelect(quickAssignee);
  populateAssigneeSelect(editAssignee);
  buildAutocomplete(quickName);
  loadSuggestions();
  await fetchItems({ force: true });
  startPolling();
}

init();

// --- WhatsApp Paste Modal ---
const pasteOpenBtn = document.getElementById("paste-open-btn");
const pasteBackdrop = document.getElementById("paste-dialog-backdrop");
const pasteDialogTitle = document.getElementById("paste-dialog-title");
const pasteCloseBtn = document.getElementById("paste-dialog-close");
const pasteCancelBtn = document.getElementById("paste-cancel-btn");
const pasteTextareaLabel = document.getElementById("paste-textarea-label");
const pasteTextarea = document.getElementById("paste-textarea");
const pasteError = document.getElementById("paste-error");
const pasteExtractBtn = document.getElementById("paste-extract-btn");
const pasteConfirmBtn = document.getElementById("paste-confirm-btn");
const pastePreviewSection = document.getElementById("paste-preview-section");
const pastePreviewList = document.getElementById("paste-preview-list");
const pastePreviewCount = document.getElementById("paste-preview-count");
const pasteEngineBadge = document.getElementById("paste-engine-badge");

function openPasteModal(source = "paste") {
  const isVoice = source === "voice";
  pasteDialogTitle.textContent = isVoice ? "استخراج الطلبات من الصوت" : "لصق رسائل الواتساب";
  pasteTextareaLabel.textContent = isVoice
    ? "النص المسموع (لا يتم حفظ التسجيل)"
    : "الصق الرسائل هنا (لا يتم حفظ النص الأصلي)";
  state.pastePreviewItems = [];
  pasteTextarea.value = "";
  pasteError.hidden = true;
  pastePreviewSection.hidden = true;
  pastePreviewList.replaceChildren();
  pasteConfirmBtn.hidden = true;
  pasteBackdrop.hidden = false;
  pasteTextarea.focus();
}

function closePasteModal() {
  pasteBackdrop.hidden = true;
  state.pastePreviewItems = [];
}

function renderPastePreview(data) {
  pastePreviewList.replaceChildren();
  state.pastePreviewItems = (data.items || []).map((item) => ({ ...item, selected: true }));

  if (state.pastePreviewItems.length === 0) {
    pastePreviewSection.hidden = true;
    pasteConfirmBtn.hidden = true;
    pasteError.textContent = "ما لقينا أغراض واضحة في النص. جرّب صياغة ثانية.";
    pasteError.hidden = false;
    return;
  }

  pastePreviewCount.textContent = `الأغراض المستخرجة (${state.pastePreviewItems.length})`;
  pasteEngineBadge.textContent = data.engine === "llm" ? "ذكاء اصطناعي" : "استخراج سريع";

  state.pastePreviewItems.forEach((item, idx) => {
    const row = document.createElement("label");
    row.className = "paste-preview-row";

    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.checked = true;
    cb.addEventListener("change", () => {
      state.pastePreviewItems[idx].selected = cb.checked;
      const anySelected = state.pastePreviewItems.some((i) => i.selected);
      pasteConfirmBtn.disabled = !anySelected;
    });

    const info = document.createElement("div");
    info.className = "paste-preview-info";

    const title = document.createElement("div");
    title.className = "paste-preview-title";
    title.textContent = item.name;

    const meta = document.createElement("div");
    meta.className = "paste-preview-meta";

    if (item.quantity_text) {
      const qtySpan = document.createElement("span");
      qtySpan.textContent = item.quantity_text;
      meta.appendChild(qtySpan);
    }

    const catMeta = CATEGORY_META[item.category] || CATEGORY_META.other;
    const catSpan = document.createElement("span");
    catSpan.textContent = catMeta.label;
    meta.appendChild(catSpan);

    if (item.urgency === "urgent") {
      const urgSpan = document.createElement("span");
      urgSpan.textContent = "مستعجل";
      meta.appendChild(urgSpan);
    }

    if (item.merge_with_item_id) {
      const mergeBadge = document.createElement("span");
      mergeBadge.className = "badge-merge";
      mergeBadge.textContent = "موجود — سيتم دمجه";
      meta.appendChild(mergeBadge);
    }

    const noteInput = document.createElement("input");
    noteInput.type = "text";
    noteInput.maxLength = 200;
    noteInput.className = "input paste-note-input";
    noteInput.placeholder = "ملاحظة (اختياري)";
    noteInput.value = item.note || "";
    noteInput.setAttribute("aria-label", `ملاحظة ${item.name}`);
    noteInput.addEventListener("input", () => {
      state.pastePreviewItems[idx].note = noteInput.value.trim() || null;
    });

    const assigneeSelect = document.createElement("select");
    assigneeSelect.className = "input paste-assignee-select";
    assigneeSelect.setAttribute("aria-label", `من يجيب ${item.name}`);
    populateAssigneeSelect(assigneeSelect);
    assigneeSelect.addEventListener("change", () => {
      state.pastePreviewItems[idx].assigned_to_member_id = assigneeSelect.value || null;
    });

    info.appendChild(title);
    info.appendChild(meta);
    info.appendChild(noteInput);
    info.appendChild(assigneeSelect);
    row.appendChild(cb);
    row.appendChild(info);
    pastePreviewList.appendChild(row);
  });

  pastePreviewSection.hidden = false;
  pasteConfirmBtn.hidden = false;
  pasteConfirmBtn.disabled = false;
}

pasteOpenBtn.addEventListener("click", () => openPasteModal("paste"));
pasteCloseBtn.addEventListener("click", closePasteModal);
pasteCancelBtn.addEventListener("click", closePasteModal);
pasteBackdrop.addEventListener("click", (e) => {
  if (e.target === pasteBackdrop) closePasteModal();
});

pasteExtractBtn.addEventListener("click", async () => {
  const text = pasteTextarea.value.trim();
  if (!text) {
    pasteError.textContent = "الصق نص الرسائل أولاً";
    pasteError.hidden = false;
    return;
  }
  pasteError.hidden = true;
  pasteExtractBtn.disabled = true;
  pasteExtractBtn.textContent = "جاري الاستخراج…";
  try {
    const data = await previewPaste(text);
    renderPastePreview(data);
  } catch (err) {
    pasteError.textContent = err.message || "تعذر استخراج الأغراض";
    pasteError.hidden = false;
  } finally {
    pasteExtractBtn.disabled = false;
    pasteExtractBtn.textContent = "استخرج الأغراض";
  }
});

pasteConfirmBtn.addEventListener("click", async () => {
  const selected = state.pastePreviewItems
    .filter((i) => i.selected)
    .map(({ selected: _s, source_snippet: _sn, confidence: _c, ...rest }) => rest);
  if (selected.length === 0) return;

  pasteError.hidden = true;
  pasteConfirmBtn.disabled = true;
  pasteConfirmBtn.textContent = "جاري الإضافة…";
  try {
    const res = await confirmPaste(selected);
    const count = (res.items || []).length;
    closePasteModal();
    await fetchItems({ force: true });
    showToast(`تمت إضافة ${count} غرض للقائمة`);
  } catch (err) {
    pasteError.textContent = err.message || "تعذر حفظ الأغراض";
    pasteError.hidden = false;
  } finally {
    pasteConfirmBtn.disabled = false;
    pasteConfirmBtn.textContent = "أضف المحدد";
  }
});

// --- WhatsApp Share ---
const shareListBtn = document.getElementById("share-list-btn");

function formatShareText(items) {
  const openItems = items.filter((i) => i.status === "open");
  if (openItems.length === 0) return "";

  const grouped = new Map();
  for (const cat of CATEGORY_ORDER) {
    grouped.set(cat, []);
  }
  for (const item of openItems) {
    const cat = grouped.has(item.category) ? item.category : "other";
    grouped.get(cat).push(item);
  }

  const lines = ["طلبات البيت:"];
  for (const cat of CATEGORY_ORDER) {
    const groupItems = grouped.get(cat);
    if (!groupItems || groupItems.length === 0) continue;
    const label = (CATEGORY_META[cat] || CATEGORY_META.other).label;
    lines.push(`\n*${label}*`);
    for (const item of groupItems) {
      const qty = item.quantity_text ? ` (${item.quantity_text})` : "";
      const urgent = item.urgency === "urgent" ? " [مستعجل]" : "";
      lines.push(`- ${item.name}${qty}${urgent}`);
    }
  }
  return lines.join("\n");
}

shareListBtn.addEventListener("click", async () => {
  const text = formatShareText(state.items);
  if (!text) {
    showToast("القائمة فاضية حالياً");
    return;
  }

  if (navigator.share) {
    try {
      await navigator.share({ title: "طلبات البيت", text });
      return;
    } catch (err) {
      if (err && err.name === "AbortError") return;
    }
  }

  try {
    await navigator.clipboard.writeText(text);
    showToast("تم نسخ القائمة للمشاركة");
  } catch {
    window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, "_blank", "noopener,noreferrer");
  }
});
