/**
 * Stage H2 — privacy-safe browser-local draft resume (final fail-closed design).
 *
 * Single storage helper. Never stores private proof, tokens, images, AI metadata,
 * or arbitrary free-text description/location (names, phones, emails, etc.).
 *
 * Only non-free-text fields may be persisted:
 *   post_type, category, event_time_start, event_time_end.
 *
 * Backend rule-based sanitizer remains the sole public-content privacy authority.
 * This helper deliberately does NOT reimplement name/PII heuristics in TypeScript.
 */

export const DRAFT_RESUME_SCHEMA_VERSION = 1;
export const DRAFT_RESUME_TTL_MS = 7 * 24 * 60 * 60 * 1000;
const STORAGE_KEY_PREFIX = "campus-lost-found.draft-resume.v1";

/** Fields that may legally appear in localStorage for H2. */
export type SafeDraftFields = {
  post_type: "lost" | "found";
  category:
    | "student_card"
    | "wallet"
    | "phone"
    | "key"
    | "electronics"
    | "vehicle_related"
    | "other";
  /** Always null in final H2 design — kept for restore typing only. */
  description: null;
  /** Always null in final H2 design — kept for restore typing only. */
  location_text: null;
  event_time_start: string | null;
  event_time_end: string | null;
};

/** Non-sensitive metadata only — never stores raw free text. */
export type DraftResumePrivacyNotes = {
  /** Always true under the final H2 design. */
  free_text_not_stored: true;
  description_omitted: true;
  location_text_omitted: true;
};

export type DraftResumeRecord = {
  v: number;
  userId: string;
  savedAt: string;
  /** Content revision for H3 session dedupe. */
  revision: string;
  fields: SafeDraftFields;
  privacy_notes: DraftResumePrivacyNotes;
};

export type SaveDraftResumeResult = {
  record: DraftResumeRecord | null;
  privacy_notes: DraftResumePrivacyNotes;
};

const ALWAYS_PRIVACY_NOTES: DraftResumePrivacyNotes = {
  free_text_not_stored: true,
  description_omitted: true,
  location_text_omitted: true,
};

/** Keys allowed on the persisted `fields` object. Free text is never allowed. */
const ALLOWED_FIELD_KEYS = [
  "post_type",
  "category",
  "event_time_start",
  "event_time_end",
  // Legacy keys may appear in old records; they are stripped and never rewritten.
  "description",
  "location_text",
] as const;

const PERSISTED_FIELD_KEYS = [
  "post_type",
  "category",
  "event_time_start",
  "event_time_end",
] as const;

const CATEGORIES: SafeDraftFields["category"][] = [
  "student_card",
  "wallet",
  "phone",
  "key",
  "electronics",
  "vehicle_related",
  "other",
];

function storageKey(userId: string): string {
  return `${STORAGE_KEY_PREFIX}:${userId}`;
}

function dismissKey(userId: string, revision: string): string {
  return `${STORAGE_KEY_PREFIX}:dismissed:${userId}:${revision}`;
}

function emptyToNull(value: string | null | undefined): string | null {
  if (value == null) return null;
  const trimmed = value.trim();
  return trimmed.length === 0 ? null : trimmed;
}

/**
 * Build the only legal persisted field set. Free-text description/location are
 * always forced to null regardless of caller input.
 */
export function prepareFieldsForLocalResume(input: {
  post_type?: string | null;
  category?: string | null;
  description?: string | null;
  location_text?: string | null;
  event_time_start?: string | null;
  event_time_end?: string | null;
}): { fields: SafeDraftFields; privacy_notes: DraftResumePrivacyNotes } | null {
  if (input.post_type !== "lost" && input.post_type !== "found") {
    return null;
  }
  if (!input.category || !CATEGORIES.includes(input.category as SafeDraftFields["category"])) {
    return null;
  }

  // Explicitly ignore description / location_text — never persist free text.
  void input.description;
  void input.location_text;

  return {
    fields: {
      post_type: input.post_type,
      category: input.category as SafeDraftFields["category"],
      description: null,
      location_text: null,
      event_time_start: emptyToNull(input.event_time_start ?? null),
      event_time_end: emptyToNull(input.event_time_end ?? null),
    },
    privacy_notes: ALWAYS_PRIVACY_NOTES,
  };
}

/** @deprecated Use prepareFieldsForLocalResume — free text is never persisted. */
export function pickSafeDraftFields(input: {
  post_type?: string | null;
  category?: string | null;
  description?: string | null;
  location_text?: string | null;
  event_time_start?: string | null;
  event_time_end?: string | null;
}): SafeDraftFields | null {
  return prepareFieldsForLocalResume(input)?.fields ?? null;
}

/**
 * Type + category alone is enough to resume (free text is intentionally omitted).
 */
export function hasResumableContent(fields: SafeDraftFields): boolean {
  return Boolean(fields.post_type && fields.category);
}

export function hasPrivacyOmissions(notes?: DraftResumePrivacyNotes | null): boolean {
  return Boolean(notes?.free_text_not_stored || notes?.description_omitted || notes?.location_text_omitted);
}

function makeRevision(userId: string, fields: SafeDraftFields, savedAt: string): string {
  const base = [
    userId,
    fields.post_type,
    fields.category,
    fields.event_time_start ?? "",
    fields.event_time_end ?? "",
    savedAt,
  ].join("|");
  let hash = 0;
  for (let i = 0; i < base.length; i += 1) {
    hash = (hash * 31 + base.charCodeAt(i)) >>> 0;
  }
  return `r${hash.toString(16)}`;
}

function isBrowser(): boolean {
  return typeof window !== "undefined" && typeof window.localStorage !== "undefined";
}

function readRaw(userId: string): unknown | null {
  if (!isBrowser() || !userId) return null;
  try {
    const raw = window.localStorage.getItem(storageKey(userId));
    if (!raw) return null;
    return JSON.parse(raw) as unknown;
  } catch {
    return null;
  }
}

/**
 * Serialize only legal fields. Never write description/location free text.
 */
function toPersistedPayload(record: DraftResumeRecord): Record<string, unknown> {
  return {
    v: record.v,
    userId: record.userId,
    savedAt: record.savedAt,
    revision: record.revision,
    privacy_notes: ALWAYS_PRIVACY_NOTES,
    fields: {
      post_type: record.fields.post_type,
      category: record.fields.category,
      event_time_start: record.fields.event_time_start,
      event_time_end: record.fields.event_time_end,
      // Explicit nulls only if needed for readers; free text never held.
      description: null,
      location_text: null,
    },
  };
}

function parseRecord(raw: unknown, expectedUserId: string): DraftResumeRecord | null {
  if (!raw || typeof raw !== "object") return null;
  const obj = raw as Record<string, unknown>;
  if (obj.v !== DRAFT_RESUME_SCHEMA_VERSION) return null;
  if (obj.userId !== expectedUserId || typeof obj.userId !== "string") return null;
  if (typeof obj.savedAt !== "string" || typeof obj.revision !== "string") return null;
  if (!obj.fields || typeof obj.fields !== "object") return null;

  const fieldsObj = obj.fields as Record<string, unknown>;
  const forbidden = [
    "private_identifying_info",
    "raw_form_json_private",
    "token",
    "access_token",
    "image",
    "image_url",
    "image_id",
    "image_ids",
    "preview_token",
    "provider",
    "source",
    "ai",
  ];
  for (const key of Object.keys(fieldsObj)) {
    if ((ALLOWED_FIELD_KEYS as readonly string[]).includes(key)) continue;
    if (forbidden.some((f) => key.toLowerCase().includes(f))) {
      return null;
    }
    return null;
  }

  // Scrub free text: never accept description/location values from storage.
  const prepared = prepareFieldsForLocalResume({
    post_type: typeof fieldsObj.post_type === "string" ? fieldsObj.post_type : null,
    category: typeof fieldsObj.category === "string" ? fieldsObj.category : null,
    description: null,
    location_text: null,
    event_time_start:
      typeof fieldsObj.event_time_start === "string" ? fieldsObj.event_time_start : null,
    event_time_end: typeof fieldsObj.event_time_end === "string" ? fieldsObj.event_time_end : null,
  });
  if (!prepared || !hasResumableContent(prepared.fields)) return null;

  return {
    v: DRAFT_RESUME_SCHEMA_VERSION,
    userId: expectedUserId,
    savedAt: obj.savedAt,
    revision: obj.revision,
    fields: prepared.fields,
    privacy_notes: ALWAYS_PRIVACY_NOTES,
  };
}

export function isDraftResumeExpired(record: DraftResumeRecord, nowMs = Date.now()): boolean {
  const saved = Date.parse(record.savedAt);
  if (Number.isNaN(saved)) return true;
  return nowMs - saved > DRAFT_RESUME_TTL_MS;
}

export function clearDraftResume(userId: string): void {
  if (!isBrowser() || !userId) return;
  try {
    window.localStorage.removeItem(storageKey(userId));
  } catch {
    // ignore
  }
}

/**
 * Load a same-user resume record. Scrubs free text from legacy records and
 * rewrites storage so description/location never remain on disk.
 */
export function loadDraftResume(userId: string, nowMs = Date.now()): DraftResumeRecord | null {
  if (!userId) return null;
  const raw = readRaw(userId);
  if (raw == null) return null;
  const record = parseRecord(raw, userId);
  if (!record) {
    clearDraftResume(userId);
    return null;
  }
  if (isDraftResumeExpired(record, nowMs)) {
    clearDraftResume(userId);
    return null;
  }

  // Always rewrite to the scrubbed schema (removes legacy free text permanently).
  try {
    window.localStorage.setItem(storageKey(userId), JSON.stringify(toPersistedPayload(record)));
  } catch {
    // ignore
  }

  return record;
}

/**
 * Persist only non-free-text fields. Caller may still pass description/location;
 * they are discarded and never written.
 */
export function saveDraftResume(
  userId: string,
  input: {
    post_type?: string | null;
    category?: string | null;
    description?: string | null;
    location_text?: string | null;
    event_time_start?: string | null;
    event_time_end?: string | null;
  },
  nowMs = Date.now(),
): SaveDraftResumeResult {
  if (!isBrowser() || !userId) {
    return { record: null, privacy_notes: ALWAYS_PRIVACY_NOTES };
  }

  const prepared = prepareFieldsForLocalResume(input);
  if (!prepared || !hasResumableContent(prepared.fields)) {
    return { record: null, privacy_notes: ALWAYS_PRIVACY_NOTES };
  }

  const savedAt = new Date(nowMs).toISOString();
  const record: DraftResumeRecord = {
    v: DRAFT_RESUME_SCHEMA_VERSION,
    userId,
    savedAt,
    revision: makeRevision(userId, prepared.fields, savedAt),
    fields: prepared.fields,
    privacy_notes: ALWAYS_PRIVACY_NOTES,
  };
  try {
    window.localStorage.setItem(storageKey(userId), JSON.stringify(toPersistedPayload(record)));
    return { record, privacy_notes: ALWAYS_PRIVACY_NOTES };
  } catch {
    return { record: null, privacy_notes: ALWAYS_PRIVACY_NOTES };
  }
}

/** H3: mark this revision dismissed for the current browser session only. */
export function markDraftReminderDismissed(userId: string, revision: string): void {
  if (!isBrowser() || !userId || !revision) return;
  try {
    window.sessionStorage.setItem(dismissKey(userId, revision), "1");
  } catch {
    // ignore
  }
}

export function isDraftReminderDismissed(userId: string, revision: string): boolean {
  if (!isBrowser() || !userId || !revision) return false;
  try {
    return window.sessionStorage.getItem(dismissKey(userId, revision)) === "1";
  } catch {
    return false;
  }
}

export function draftResumeStorageKey(userId: string): string {
  return storageKey(userId);
}

/** @deprecated Removed: free-text PII regex is no longer used. Always treat free text as unstored. */
export function containsRawPiiForLocalResume(_text: string | null | undefined): boolean {
  // Fail closed for any free-text persistence decision: free text is never stored.
  return true;
}

export function gateFreeTextForLocalResume(_text: string | null | undefined): {
  value: null;
  omitted: true;
} {
  return { value: null, omitted: true };
}

void PERSISTED_FIELD_KEYS;
