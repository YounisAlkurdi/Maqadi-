/**
 * Shared Asia/Amman time formatting for Maqadi (Release 2 F19).
 * All timestamps stored as UTC in DB; displayed in Asia/Amman via formatWhen().
 */

export const TIMEZONE = "Asia/Amman";
export const OLD_ITEM_DAYS = 3;
const OLD_ITEM_MS = OLD_ITEM_DAYS * 24 * 60 * 60 * 1000;

const WEEKDAY_AR = {
  Sun: "الأحد",
  Mon: "الإثنين",
  Tue: "الثلاثاء",
  Wed: "الأربعاء",
  Thu: "الخميس",
  Fri: "الجمعة",
  Sat: "السبت",
};

const _ammanFormatter = new Intl.DateTimeFormat("en-US", {
  timeZone: TIMEZONE,
  weekday: "short",
  hour: "numeric",
  minute: "2-digit",
  hour12: true,
});

export function formatWhen(isoString) {
  if (!isoString) return "—";
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return "—";

  const parts = _ammanFormatter.formatToParts(date);
  const byType = {};
  for (const part of parts) {
    byType[part.type] = part.value;
  }

  const dayAr = WEEKDAY_AR[byType.weekday] || "—";
  const hour = byType.hour || "12";
  const minute = byType.minute || "00";
  const period = (byType.dayPeriod || "").toUpperCase() === "AM" ? "ص" : "م";
  return `${dayAr} ${hour}:${minute} ${period}`;
}

export function formatDuration(startIso, endIso) {
  if (!startIso || !endIso) return "";
  const start = new Date(startIso).getTime();
  const end = new Date(endIso).getTime();
  if (Number.isNaN(start) || Number.isNaN(end)) return "";

  const totalMinutes = Math.max(0, Math.floor((end - start) / 60000));
  const days = Math.floor(totalMinutes / (60 * 24));
  const hours = Math.floor((totalMinutes % (60 * 24)) / 60);
  const mins = totalMinutes % 60;

  if (days > 0) {
    return hours > 0 ? `بعد ${days} يوم و${hours} ساعة` : `بعد ${days} يوم`;
  }
  if (hours > 0) {
    return `بعد ${hours} ساعة`;
  }
  if (mins > 0) {
    return `بعد ${mins} دقيقة`;
  }
  return "فوراً";
}

export function isOldItem(createdAtIso, nowMs = Date.now()) {
  if (!createdAtIso) return false;
  const createdMs = new Date(createdAtIso).getTime();
  if (Number.isNaN(createdMs)) return false;
  return nowMs - createdMs > OLD_ITEM_MS;
}
