import { formatDuration, formatWhen, isOldItem } from "./time.js?v=27";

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

function canUnassignItem(currentMember, item) {
  if (!currentMember) return false;
  if (currentMember.role === "admin") return true;
  return (
    item.assigned_to_member_id === currentMember.id ||
    item.assigned_by_member_id === currentMember.id
  );
}

export function renderItemRow(
  item,
  membersById,
  { onToggle, onEdit, onAssign = null, currentMember = null }
) {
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
  if (requester) {
    const dot = document.createElement("span");
    dot.className = "member-dot";
    dot.style.backgroundColor = requester.color;
    dot.setAttribute("aria-hidden", "true");
    timingEl.appendChild(dot);
  }
  const reqName = requester ? requester.display_name : "—";
  const reqWhen = formatWhen(item.created_at);
  let timingText = ` طلبه ${reqName} · ${reqWhen}`;
  if (isBought) {
    const buyName = buyer ? buyer.display_name : "—";
    const buyWhen = formatWhen(item.bought_at);
    const dur = formatDuration(item.created_at, item.bought_at);
    timingText = dur
      ? ` اشتراه ${buyName} · ${buyWhen} · ${dur}`
      : ` اشتراه ${buyName} · ${buyWhen}`;
  }
  timingEl.appendChild(document.createTextNode(timingText));

  const meta = document.createElement("div");
  meta.className = "item-meta";

  const assignee = item.assigned_to_member_id
    ? membersById.get(item.assigned_to_member_id)
    : null;
  if (!isBought && assignee) {
    const chip = document.createElement("span");
    chip.className = "assignee-chip";
    const dot = document.createElement("span");
    dot.className = "member-dot";
    dot.style.backgroundColor = assignee.color;
    dot.setAttribute("aria-hidden", "true");
    chip.appendChild(dot);

    const isMine = currentMember && currentMember.id === assignee.id;
    const label = document.createElement("span");
    label.textContent = isMine ? "أنا بجيبه" : `بيجيبه ${assignee.display_name}`;
    chip.appendChild(label);

    if (onAssign && canUnassignItem(currentMember, item)) {
      const clearBtn = document.createElement("button");
      clearBtn.type = "button";
      clearBtn.className = "assignee-unassign-btn";
      clearBtn.setAttribute("aria-label", `إلغاء تعيين ${item.name}`);
      clearBtn.textContent = "✕";
      clearBtn.addEventListener("click", () => onAssign(item, null));
      chip.appendChild(clearBtn);
    }
    meta.appendChild(chip);
  } else if (!isBought && !item.assigned_to_member_id && onAssign && currentMember) {
    const claimBtn = document.createElement("button");
    claimBtn.type = "button";
    claimBtn.className = "btn-claim-item";
    claimBtn.textContent = "أنا بجيبه";
    claimBtn.addEventListener("click", () => onAssign(item, currentMember.id));
    meta.appendChild(claimBtn);
  }

  meta.appendChild(timingEl);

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
