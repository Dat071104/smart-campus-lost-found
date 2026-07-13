/**
 * Unified Smart Draft — client-side merge of optional Vision + Text suggestions.
 *
 * Precedence (highest → lowest):
 *   1. Explicit user-locked fields (manually edited after load or after a prior suggestion)
 *   2. Safe structured AI results (Vision preferred for category/description; Text for note-derived location/time)
 *   3. Deterministic known-campus location allowlist from the note (never arbitrary free text)
 *   4. Deterministic UI defaults (locale-aware generic description; today+time-of-day assumption)
 *
 * Never mutates private_identifying_info. Never invents category. Never forces event_time_end.
 * Provider/model names are never surfaced here.
 */

import type { PostCategory, PostType } from "../api/posts-api";
import {
  mapSuggestionToFormValues,
  type ApplySuggestionResult,
  type SuggestionApplyInput,
} from "./apply-suggestion";

export type SmartDraftLocale = "vi" | "en";

export type LockedDraftFields = Partial<
  Record<
    "category" | "description" | "location_text" | "event_time_start" | "event_time_end",
    boolean
  >
>;

export type UnifiedDraftInputs = {
  postType: PostType;
  note: string;
  /** Explicit form values currently on the page (may be empty). */
  current: {
    category?: string | null;
    description?: string | null;
    location_text?: string | null;
    event_time_start?: string | null;
    event_time_end?: string | null;
  };
  /** Fields the user has manually edited — never overwritten. */
  locked: LockedDraftFields;
  vision?: SuggestionApplyInput | null;
  text?: SuggestionApplyInput | null;
  /** Optional "now" for deterministic time-of-day defaults (tests inject a fixed Date). */
  now?: Date;
  /**
   * UI locale for deterministic labels (location allowlist + generic description).
   * Must be passed explicitly — never read from hidden global i18n state.
   */
  locale?: SmartDraftLocale;
};

export type UnifiedDraftResult = {
  mapped: ApplySuggestionResult;
  /** Values ready to write into the form (already respect locks). */
  values: {
    category?: PostCategory;
    description?: string;
    location_text?: string;
    event_time_start?: string;
    /** Always left unset by Smart Draft (one event time only). */
    event_time_end?: undefined;
  };
  /** True when post_type + category + non-empty description are all present after merge. */
  canAutoAdvanceToReview: boolean;
  /** True when event_time_start came from a local time-of-day + today assumption. */
  timeAssumptionUsed: boolean;
  /** Category could not be established from Vision/Text or an existing locked value. */
  categoryMissing: boolean;
  /**
   * AI supplied the broad `other` bucket (not a user-locked choice).
   * Draft Details should show a confirmation badge and block Step 3 until confirmed.
   */
  needsCategoryConfirmation: boolean;
  /** Short user-safe status key hint (not a provider string). */
  status: "prepared" | "partial" | "empty" | "failed";
};

const CATEGORY_LABEL_EN: Record<PostCategory, string> = {
  student_card: "Student card",
  wallet: "Wallet",
  phone: "Phone",
  key: "Key",
  electronics: "Electronics",
  vehicle_related: "Vehicle-related item",
  other: "Item",
};

/** Lowercase natural labels for generic VI sentences (never invent brand/color). */
const CATEGORY_LABEL_VI: Record<PostCategory, string> = {
  student_card: "thẻ sinh viên",
  wallet: "ví",
  phone: "điện thoại",
  key: "chìa khóa",
  electronics: "thiết bị điện tử",
  vehicle_related: "đồ liên quan phương tiện",
  other: "đồ vật",
};

/** Explicit known-campus place allowlist only — never free-text copy. */
const KNOWN_CAMPUS_PLACES: Array<{
  patterns: string[];
  en: string;
  vi: string;
}> = [
  {
    patterns: ["thu vien", "library"],
    en: "Library",
    vi: "Thư viện",
  },
  {
    // After diacritic strip, "căn tin" / "căng tin" become "can tin" / "cang tin".
    patterns: ["can tin", "cang tin", "cafeteria", "canteen"],
    en: "Cafeteria",
    vi: "Căn tin",
  },
  {
    patterns: ["bai xe", "parking lot", "bike parking"],
    en: "Parking lot",
    vi: "Bãi xe",
  },
  {
    patterns: ["cong chinh", "main gate"],
    en: "Main gate",
    vi: "Cổng chính",
  },
];

function resolveLocale(locale?: SmartDraftLocale): SmartDraftLocale {
  return locale === "vi" ? "vi" : "en";
}

/**
 * Normalize for allowlist matching: trim, lowercase, strip Vietnamese diacritics safely.
 * Does not invent content — matching only.
 */
export function normalizeNoteForLocationMatch(note: string): string {
  return note
    .trim()
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "d");
}

/**
 * Deterministic known-campus location from a short note.
 * Returns a localized safe label for an explicit allowlist hit, otherwise null.
 * Never copies arbitrary free text. Never inspects private identifying information.
 * Never calls an AI provider.
 */
export function inferKnownCampusLocationFromNote(
  note: string,
  locale: SmartDraftLocale = "en",
): string | null {
  const normalized = normalizeNoteForLocationMatch(note);
  if (!normalized) return null;
  const loc = resolveLocale(locale);
  for (const place of KNOWN_CAMPUS_PLACES) {
    if (place.patterns.some((p) => normalized.includes(p))) {
      return loc === "vi" ? place.vi : place.en;
    }
  }
  return null;
}

/**
 * Parse a simple time-of-day phrase from a user note.
 * Supports: "5 PM", "5pm", "17:30", "5:30pm", "5g chiều", "5g chieu", "17g30",
 * "12 giờ trưa", "5 giờ chiều", "9 giờ sáng".
 * Returns null when no usable time is found — never invents a clock value.
 * Never invents a calendar date (caller applies "today" via todayAtLocalTime).
 */
export function parseTimeOfDayFromNote(
  note: string,
): { hour: number; minute: number } | null {
  const raw = note.trim();
  if (!raw) return null;
  const lower = raw.toLowerCase();

  // Vietnamese full form: "12 giờ trưa", "5 giờ chiều", "9 giờ sáng"
  // (also accepts "gio" without diacritics). Optional minutes: "5 giờ 30 chiều".
  const viGio =
    /(\d{1,2})\s*giờ\s*(\d{1,2})?\s*(sáng|sang|trưa|trua|chiều|chieu|tối|toi)?/i.exec(
      raw,
    ) ??
    /(\d{1,2})\s*gio\s*(\d{1,2})?\s*(sáng|sang|trưa|trua|chiều|chieu|tối|toi)?/i.exec(
      raw,
    );
  if (viGio) {
    let hour = Number(viGio[1]);
    const minute = viGio[2] != null ? Number(viGio[2]) : 0;
    // Prefer the explicit period token next to the hour; fall back to a small
    // window around the match (avoids false hits on unrelated "tôi"/"sang").
    const noteNorm = lower.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    let period = (viGio[3] ?? "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    if (!period) {
      const idx = viGio.index ?? 0;
      const window = noteNorm.slice(Math.max(0, idx), Math.min(noteNorm.length, idx + 40));
      if (/\btrua\b/.test(window) || window.includes("trua")) period = "trua";
      else if (window.includes("chieu")) period = "chieu";
      else if (window.includes("sang")) period = "sang";
      else if (window.includes("toi")) period = "toi";
    }
    if (period === "trua") {
      // "12 giờ trưa" → 12:00 (noon). Other hour+trưa kept as written clock value.
      if (hour === 12) hour = 12;
    } else if ((period === "chieu" || period === "toi") && hour > 0 && hour < 12) {
      hour += 12;
    } else if (period === "sang" && hour === 12) {
      hour = 0;
    }
    if (hour >= 0 && hour <= 23 && minute >= 0 && minute <= 59) {
      return { hour, minute };
    }
  }

  // 17g30 / 5g30 / 5g chiều (Vietnamese short "g" hour marker; not "giờ")
  const viHour = /(\d{1,2})\s*g(?!i[oòóọõỏôốồỗộơớờỡợ])\s*(\d{2})?/i.exec(raw);
  if (viHour) {
    let hour = Number(viHour[1]);
    const minute = viHour[2] != null ? Number(viHour[2]) : 0;
    const idx = viHour.index ?? 0;
    const noteNorm = lower.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
    const window = noteNorm.slice(Math.max(0, idx), Math.min(noteNorm.length, idx + 24));
    const isAfternoon =
      window.includes("chieu") || window.includes("toi") || /\bpm\b/.test(window);
    const isMorning = window.includes("sang");
    const isNoon = window.includes("trua");
    if (isNoon && hour === 12) {
      hour = 12;
    } else if (isAfternoon && hour > 0 && hour < 12) {
      hour += 12;
    } else if (isMorning && hour === 12) {
      hour = 0;
    }
    if (hour >= 0 && hour <= 23 && minute >= 0 && minute <= 59) {
      return { hour, minute };
    }
  }

  // Explicit meridiem: 5:30 PM / 5 PM
  const enMeridiem = /\b(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)\b/i.exec(raw);
  if (enMeridiem) {
    let hour = Number(enMeridiem[1]);
    const minute = enMeridiem[2] != null ? Number(enMeridiem[2]) : 0;
    const meridiem = enMeridiem[3].toLowerCase().replace(/\./g, "");
    if (meridiem === "pm" && hour > 0 && hour < 12) hour += 12;
    if (meridiem === "am" && hour === 12) hour = 0;
    if (hour >= 0 && hour <= 23 && minute >= 0 && minute <= 59) {
      return { hour, minute };
    }
  }

  // 24h clock with minutes only: 17:30
  const h24 = /\b([01]?\d|2[0-3]):([0-5]\d)\b/.exec(raw);
  if (h24) {
    return { hour: Number(h24[1]), minute: Number(h24[2]) };
  }

  return null;
}

/** Build datetime-local value for today (local TZ) at the given clock time. */
export function todayAtLocalTime(
  hour: number,
  minute: number,
  now: Date = new Date(),
): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}T${pad(hour)}:${pad(minute)}`;
}

/**
 * Conservative editable description when category is known but Vision/Text descriptions are empty.
 * Location is included only when already known; never invents brand/color/owner detail.
 * Locale must be passed explicitly.
 */
export function buildGenericDescription(
  category: PostCategory,
  location: string | null | undefined,
  postType: PostType,
  locale: SmartDraftLocale = "en",
): string {
  const loc = resolveLocale(locale);
  const place = (location ?? "").trim();

  if (loc === "vi") {
    const label = CATEGORY_LABEL_VI[category] ?? "đồ vật";
    if (place) {
      return postType === "found"
        ? `Tìm thấy ${label} gần ${place}`
        : `Báo mất ${label} gần ${place}`;
    }
    return postType === "found"
      ? `Tìm thấy ${label} trên campus`
      : `Báo mất ${label} trên campus`;
  }

  const label = CATEGORY_LABEL_EN[category] ?? "Item";
  if (place) {
    // Preserve prior EN wording (same for found/lost with location) to minimize regression.
    return `${label} reported near ${place}`;
  }
  return postType === "found" ? `${label} found on campus` : `${label} lost on campus`;
}

function isFilled(value: string | null | undefined): boolean {
  return typeof value === "string" && value.trim().length > 0;
}

/**
 * Merge Vision + Text into a single safe draft suggestion.
 * event_time_end is intentionally never written by this helper.
 */
export function mergeUnifiedSmartDraft(input: UnifiedDraftInputs): UnifiedDraftResult {
  const locked = input.locked ?? {};
  const locale = resolveLocale(input.locale);
  const visionMapped = input.vision ? mapSuggestionToFormValues(input.vision) : null;
  const textMapped = input.text ? mapSuggestionToFormValues(input.text) : null;

  const values: UnifiedDraftResult["values"] = {};
  const applied: ApplySuggestionResult["applied"] = [];
  const missingFields: string[] = [];
  const skippedDatetime: ApplySuggestionResult["skippedDatetime"] = [];
  let timeAssumptionUsed = false;

  const pick = <K extends keyof UnifiedDraftResult["values"]>(
    field: K,
    candidates: Array<string | undefined | null>,
  ): string | undefined => {
    if (locked[field as keyof LockedDraftFields]) {
      const current = input.current[field as keyof typeof input.current];
      return isFilled(current as string) ? String(current).trim() : undefined;
    }
    for (const c of candidates) {
      if (isFilled(c)) return String(c).trim();
    }
    const current = input.current[field as keyof typeof input.current];
    if (isFilled(current as string)) return String(current).trim();
    return undefined;
  };

  // Category: Vision normally leads because it sees the object. The broad
  // `other` bucket is deliberately lower-confidence: a specific text category
  // such as vehicle_related must win over Vision's non-specific fallback.
  // Never fabricate either value; user-locked category remains absolute.
  const visionCategory = visionMapped?.category;
  const textCategory = textMapped?.category;
  const categoryRaw = pick(
    "category",
    visionCategory === "other" && textCategory && textCategory !== "other"
      ? [textCategory, visionCategory]
      : [visionCategory, textCategory],
  );
  if (categoryRaw) {
    values.category = categoryRaw as PostCategory;
    applied.push("category");
  }

  // Location precedence:
  // locked > Text AI > deterministic known-campus note allowlist > Vision > existing form value.
  // Never copies arbitrary free text from the note.
  const knownCampusLocation = inferKnownCampusLocationFromNote(input.note, locale);
  const location = pick("location_text", [
    textMapped?.location_text,
    knownCampusLocation,
    visionMapped?.location_text,
  ]);
  if (location) {
    values.location_text = location;
    applied.push("location_text");
  }

  // Description: Vision preferred, then text. Locale-aware generic only when category known and both empty.
  let description = pick("description", [visionMapped?.description, textMapped?.description]);
  if (!description && values.category && !locked.description) {
    description = buildGenericDescription(
      values.category,
      location ?? input.current.location_text,
      input.postType,
      locale,
    );
  }
  // Text-only path without category: do not use free-text note as category invention;
  // only keep note as description when text AI returned no structured description
  // and the user did not lock the field — and only if we already have a category
  // (conservative). Without category, leave description blank for honest partials.
  if (!description && values.category && isFilled(input.note) && !locked.description) {
    // Prefer a short note only as last resort after generic builder already ran.
    // Generic builder already filled; this branch is unused.
  }
  if (description) {
    values.description = description;
    applied.push("description");
  }

  // One event time only — never set event_time_end from Smart Draft.
  let eventStart = pick("event_time_start", [
    textMapped?.event_time_start,
    visionMapped?.event_time_start,
  ]);

  if (!eventStart && !locked.event_time_start) {
    const tod = parseTimeOfDayFromNote(input.note);
    if (tod) {
      eventStart = todayAtLocalTime(tod.hour, tod.minute, input.now ?? new Date());
      timeAssumptionUsed = true;
    }
  }
  if (eventStart) {
    values.event_time_start = eventStart;
    applied.push("event_time_start");
  }

  // Collect skipped datetime notes from AI mappers (start only; end ignored).
  for (const src of [visionMapped, textMapped]) {
    if (!src) continue;
    if (src.skippedDatetime.includes("event_time_start") && !skippedDatetime.includes("event_time_start")) {
      skippedDatetime.push("event_time_start");
    }
  }

  // Hints: prefer text, then vision.
  const assistantHint =
    textMapped?.assistantHint ?? visionMapped?.assistantHint ?? null;

  // Missing fields guidance — drop keys that the merge already satisfied.
  const knownMissing = new Set<string>();
  for (const src of [visionMapped, textMapped]) {
    for (const m of src?.missingFields ?? []) {
      if (m !== "event_time_end") knownMissing.add(m);
    }
  }
  if (!values.category && !(locked.category && isFilled(input.current.category))) {
    knownMissing.add("category");
  } else {
    knownMissing.delete("category");
  }
  if (!values.description && !(locked.description && isFilled(input.current.description))) {
    knownMissing.add("description");
  } else {
    knownMissing.delete("description");
  }
  if (values.location_text || isFilled(input.current.location_text) || locked.location_text) {
    knownMissing.delete("location_text");
  }
  if (values.event_time_start || isFilled(input.current.event_time_start)) {
    knownMissing.delete("event_time_start");
  } else if (skippedDatetime.includes("event_time_start")) {
    knownMissing.add("event_time_start");
  }
  knownMissing.delete("event_time_end");
  missingFields.push(...knownMissing);

  const categoryMissing = !values.category && !locked.category;
  const hasPostType = Boolean(input.postType);
  const hasCategory = Boolean(values.category || (locked.category && isFilled(input.current.category)));
  const hasDescription = Boolean(
    values.description || (locked.description && isFilled(input.current.description)),
  );
  // `other` from an AI response is intentionally low-confidence. Keep the
  // user on the editable form rather than treating a broad fallback bucket as
  // a completed draft. A user-locked `other` remains an explicit choice.
  const needsCategoryConfirmation =
    !locked.category &&
    values.category === "other" &&
    (visionCategory === "other" || textCategory === "other");
  const canAutoAdvanceToReview =
    hasPostType &&
    hasCategory &&
    hasDescription &&
    !categoryMissing &&
    !needsCategoryConfirmation;

  const anyApplied = applied.length > 0;
  const anySource = Boolean(input.vision || input.text);
  let status: UnifiedDraftResult["status"] = "empty";
  if (anySource && anyApplied && canAutoAdvanceToReview) status = "prepared";
  else if (anySource && anyApplied) status = "partial";
  else if (anySource && !anyApplied) status = "failed";
  else status = "empty";

  const mapped: ApplySuggestionResult = {
    category: values.category,
    description: values.description,
    location_text: values.location_text,
    event_time_start: values.event_time_start,
    // Intentionally omit event_time_end
    applied,
    skippedDatetime,
    assistantHint,
    missingFields: [...new Set(missingFields)],
  };

  return {
    mapped,
    values,
    canAutoAdvanceToReview,
    timeAssumptionUsed,
    categoryMissing,
    needsCategoryConfirmation,
    status,
  };
}
