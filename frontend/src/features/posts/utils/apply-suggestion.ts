import type { PostCategory } from "../api/posts-api";

/** Fields the Stage B AI contract may suggest for public draft autofill. */
export type SuggestionApplyInput = {
  category?: string | null;
  description?: string | null;
  location_text?: string | null;
  event_time_start?: string | null;
  event_time_end?: string | null;
  assistant_hint?: string | null;
  missing_fields?: string[] | null;
};

export type AppliedField =
  | "category"
  | "description"
  | "location_text"
  | "event_time_start"
  | "event_time_end";

export type ApplySuggestionResult = {
  category?: PostCategory;
  description?: string;
  location_text?: string;
  event_time_start?: string;
  event_time_end?: string;
  applied: AppliedField[];
  skippedDatetime: Array<"event_time_start" | "event_time_end">;
  assistantHint: string | null;
  missingFields: string[];
};

const CATEGORY_SET = new Set<PostCategory>([
  "student_card",
  "wallet",
  "phone",
  "key",
  "electronics",
  "vehicle_related",
  "other",
]);

const KNOWN_MISSING = new Set([
  "category",
  "description",
  "location_text",
  "event_time_start",
  "event_time_end",
  "image",
  "post_type",
]);

/**
 * Normalize an AI datetime string into a value acceptable by <input type="datetime-local">.
 * Returns null when the value is missing, unparseable, or out of calendar range.
 * Never invents a time — invalid inputs stay blank for manual entry.
 */
export function toDatetimeLocalValue(raw: string | null | undefined): string | null {
  if (raw == null) return null;
  const trimmed = String(raw).trim();
  if (!trimmed) return null;

  // Prefer an already-local-looking prefix; validate calendar components strictly.
  const localMatch = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?/.exec(trimmed);
  if (localMatch) {
    const year = Number(localMatch[1]);
    const month = Number(localMatch[2]);
    const day = Number(localMatch[3]);
    const hour = Number(localMatch[4]);
    const minute = Number(localMatch[5]);
    if (
      !Number.isFinite(year) ||
      month < 1 ||
      month > 12 ||
      day < 1 ||
      day > 31 ||
      hour > 23 ||
      minute > 59
    ) {
      return null;
    }
    const probe = new Date(year, month - 1, day, hour, minute);
    if (
      probe.getFullYear() !== year ||
      probe.getMonth() !== month - 1 ||
      probe.getDate() !== day ||
      probe.getHours() !== hour ||
      probe.getMinutes() !== minute
    ) {
      return null;
    }
    const pad = (n: number) => String(n).padStart(2, "0");
    return `${year}-${pad(month)}-${pad(day)}T${pad(hour)}:${pad(minute)}`;
  }

  // Fallback: full ISO with offset/Z — only accept if Date can parse it.
  const ms = Date.parse(trimmed);
  if (Number.isNaN(ms)) return null;
  const d = new Date(ms);
  if (Number.isNaN(d.getTime())) return null;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/**
 * Map a Stage B suggestion payload into safe form values.
 * Does not touch private_identifying_info. Does not surface provider metadata.
 */
export function mapSuggestionToFormValues(input: SuggestionApplyInput): ApplySuggestionResult {
  const applied: AppliedField[] = [];
  const skippedDatetime: Array<"event_time_start" | "event_time_end"> = [];
  const result: ApplySuggestionResult = {
    applied,
    skippedDatetime,
    assistantHint: null,
    missingFields: [],
  };

  if (input.category && CATEGORY_SET.has(input.category as PostCategory)) {
    result.category = input.category as PostCategory;
    applied.push("category");
  }

  if (typeof input.description === "string") {
    const description = input.description.trim();
    if (description) {
      result.description = description;
      applied.push("description");
    }
  }

  if (typeof input.location_text === "string") {
    const location = input.location_text.trim();
    if (location) {
      result.location_text = location;
      applied.push("location_text");
    }
  }

  if (input.event_time_start != null && String(input.event_time_start).trim() !== "") {
    const start = toDatetimeLocalValue(input.event_time_start);
    if (start) {
      result.event_time_start = start;
      applied.push("event_time_start");
    } else {
      skippedDatetime.push("event_time_start");
    }
  }

  if (input.event_time_end != null && String(input.event_time_end).trim() !== "") {
    const end = toDatetimeLocalValue(input.event_time_end);
    if (end) {
      result.event_time_end = end;
      applied.push("event_time_end");
    } else {
      skippedDatetime.push("event_time_end");
    }
  }

  // Do not force an inverted range into the form — drop the end side and guide review.
  if (
    result.event_time_start &&
    result.event_time_end &&
    result.event_time_end < result.event_time_start
  ) {
    delete result.event_time_end;
    const endIdx = applied.indexOf("event_time_end");
    if (endIdx >= 0) applied.splice(endIdx, 1);
    if (!skippedDatetime.includes("event_time_end")) {
      skippedDatetime.push("event_time_end");
    }
  }

  if (typeof input.assistant_hint === "string") {
    const hint = input.assistant_hint.trim();
    result.assistantHint = hint || null;
  }

  if (Array.isArray(input.missing_fields)) {
    result.missingFields = input.missing_fields
      .filter((key): key is string => typeof key === "string")
      .map((key) => key.trim())
      .filter((key) => key.length > 0 && KNOWN_MISSING.has(key));
  }

  // Surface skipped datetime fields as missing guidance when not already listed.
  for (const field of skippedDatetime) {
    if (!result.missingFields.includes(field)) {
      result.missingFields.push(field);
    }
  }

  return result;
}
