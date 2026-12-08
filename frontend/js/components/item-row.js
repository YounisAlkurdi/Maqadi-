import { formatDuration, formatWhen, isOldItem } from "./time.js";

function canEditItem(currentMember, item) {
  if (!currentMember) return true;
  if (currentMember.role === "admin") return true;
  const ownerId = item.added_by_member_id || item.requested_by_member_id;
  return item.status === "open" && ownerId === currentMember.id;
}

function canUndoBought(currentMember, item) {
  if (!currentMember) return true;
  if (currentMember.role === "admin") return true;
  return item.bought_by_member_id === currentMember.id;
}

export function renderItemRow(item, membersById, { onToggle, onEdit, currentMember = null }) {
  const isBought = item.status === "bought";
  const row = document.createElement("li");
  row.className = isBought ? "item-row item-row--bought" : "item-row";
  row.dataset.itemId = item.id;

  const allowToggle = !isBought || canUndoBought(currentMember, item);
  const checkBtn = document.createElement(allowToggle ? "button" : "span");
  if (allowToggle) {
    checkBtn.type = "button";
    checkBtn.setAttribute("role", "checkbox");
    checkBtn.setAttribute("aria-checked", String(isBought));
    checkBtn.setAttribute(
      "aria-label",
      isBought ? `إلغاء شراء ${item.name}` : `تحديد ${item.name} كمُشترى`
    );
    checkBtn.addEventListener("click", () => onToggle(item));
  } else {
    checkBtn.setAttribute("aria-hidden", "true");
  }
  checkBtn.className = isBought ? "item-check item-check--checked" : "item-check";
  if (isBought) {
    checkBtn.textContent = "✓";
  }

  const main = document.createElement("div");
  main.className = "item-main";

  const nameSpan = document.createElement("span");
  nameSpan.className = "item-name";
  nameSpan.textContent = item.name;
  main.appendChild(nameSpan);

  if (item.quantity_text) {
    const qtySpan = document.createElement("span");
    qtySpan.className = "item-qty";
    qtySpan.textContent = item.quantity_text;
    main.appendChild(qtySpan);
  }

  if (item.urgency === "urgent" && !isBought) {
    const urgentChip = document.createElement("span");
    urgentChip.className = "chip chip-urgent";
    urgentChip.textContent = "مستعجل";
    main.appendChild(urgentChip);
  }

  if (!isBought && isOldItem(item.created_at)) {
    const oldChip = document.createElement("span");
    oldChip.className = "chip chip-old";
    oldChip.textContent = "قديم";
    main.appendChild(oldChip);
  }

  if (item.note) {
    const noteEl = document.createElement("div");
    noteEl.className = "item-note";
    noteEl.textContent = item.note;
    main.appendChild(noteEl);
  }

  const requester = item.requested_by_member_id
    ? membersById.get(item.requested_by_member_id)
    : null;
  const buyer = item.bought_by_member_id
    ? membersById.get(item.bought_by_member_id)
    : null;

  const timingEl = document.createElement("div");
  timingEl.className = "item-timing";
  const reqName = requester ? requester.display_name : "—";
  const reqWhen = formatWhen(item.created_at);
  let timingText = `طلبه ${reqName} · ${reqWhen}`;
  if (isBought) {
    const buyName = buyer ? buyer.display_name : "—";
    const buyWhen = formatWhen(item.bought_at);
    const dur = formatDuration(item.created_at, item.bought_at);
    timingText = dur
      ? `اشتراه ${buyName} · ${buyWhen} · ${dur}`
      : `اشتراه ${buyName} · ${buyWhen}`;
  }
  timingEl.textContent = timingText;
  main.appendChild(timingEl);

  const meta = document.createElement("div");
  meta.className = "item-meta";

  if (requester) {
    const memberWrap = document.createElement("span");
    memberWrap.className = "item-member";

    const dot = document.createElement("span");
    dot.className = "member-dot";
    dot.style.backgroundColor = requester.color;
    dot.setAttribute("aria-hidden", "true");

    const memberName = document.createElement("span");
    memberName.textContent = requester.display_name;

    memberWrap.appendChild(dot);
    memberWrap.appendChild(memberName);
    meta.appendChild(memberWrap);
  }

  if (onEdit && canEditItem(currentMember, item)) {
    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "item-edit-btn";
    editBtn.setAttribute("aria-label", `تعديل ${item.name}`);
    editBtn.textContent = "⋮";
    editBtn.addEventListener("click", () => onEdit(item));
    meta.appendChild(editBtn);
  }

  row.appendChild(checkBtn);
  row.appendChild(main);
  row.appendChild(meta);
  return row;
}
