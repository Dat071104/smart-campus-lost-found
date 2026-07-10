import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useSearchParams } from "react-router-dom";
import { z } from "zod";

import { useAuth } from "../../auth/auth-context";
import {
  confirmPublish,
  createDraft,
  fetchCapabilities,
  generatePreview,
  previewMatchCandidates,
  suggestFromImage,
  suggestFromText,
  uploadPostImage,
} from "../api/posts-api";
import { MatchAlertModal } from "../../../components/match-alert-modal";
import { ImageRedactionEditor } from "./image-redaction-editor";
import type {
  DraftCreateRequest,
  DraftPreviewResponse,
  MatchPreviewItem,
  PostCategory,
  PostType,
} from "../api/posts-api";
import { getAuthMessageKey } from "../../auth/auth-context";
import {
  mapSuggestionToFormValues,
  type ApplySuggestionResult,
  type SuggestionApplyInput,
} from "../utils/apply-suggestion";
import {
  clearDraftResume,
  hasPrivacyOmissions,
  loadDraftResume,
  markDraftReminderDismissed,
  saveDraftResume,
  type DraftResumePrivacyNotes,
  type DraftResumeRecord,
  type SafeDraftFields,
} from "../utils/draft-local-resume";

const postTypes: PostType[] = ["lost", "found"];

const categories: PostCategory[] = [
  "student_card",
  "wallet",
  "phone",
  "key",
  "electronics",
  "vehicle_related",
  "other",
];

const draftSchema = z
  .object({
    post_type: z.enum(["lost", "found"]),
    category: z.enum([
      "student_card",
      "wallet",
      "phone",
      "key",
      "electronics",
      "vehicle_related",
      "other",
    ]),
    description: z.string().max(2000).nullable().optional(),
    location_text: z.string().max(255).nullable().optional(),
    event_time_start: z.string().nullable().optional(),
    event_time_end: z.string().nullable().optional(),
    private_identifying_info: z.string().max(2000).nullable().optional(),
  })
  .refine(
    (data) => {
      if (data.event_time_start && data.event_time_end) {
        return data.event_time_end >= data.event_time_start;
      }
      return true;
    },
    { message: "timeEndBeforeStart", path: ["event_time_end"] },
  );

type DraftFormValues = z.infer<typeof draftSchema>;

type AiUiState = "idle" | "loading" | "suggested" | "empty" | "error";
/** Stage D adds enabled `match` intent on top of Stage C lost/found draft intents. */
type AssistantIntent = "match" | "lost" | "found" | null;

export function CreateDraftForm() {
  const { t } = useTranslation();
  const { token, currentUser } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const [step, setStep] = useState(1);
  const [serverError, setServerError] = useState<string | null>(null);
  const [submittedDraft, setSubmittedDraft] = useState(false);
  const [previewData, setPreviewData] = useState<DraftPreviewResponse | null>(null);
  const [previewToken, setPreviewToken] = useState<string | null>(null);
  const [isConfirmed, setIsConfirmed] = useState(false);
  const [isPublishing, setIsPublishing] = useState(false);
  const [publishedPost, setPublishedPost] = useState(false);
  const [selectedImage, setSelectedImage] = useState<File | null>(null);
  const [textAiState, setTextAiState] = useState<AiUiState>("idle");
  // Fail closed: keep the affordance hidden until capabilities explicitly say
  // text AI is available for this authenticated session.
  const [aiAvailable, setAiAvailable] = useState(false);
  const [visionAiState, setVisionAiState] = useState<AiUiState>("idle");
  // Fail closed: same gating pattern as text AI, keyed off vision_suggest.
  const [visionAvailable, setVisionAvailable] = useState(false);
  const [showMatchReassurance, setShowMatchReassurance] = useState(false);
  // Stage H2: opt-in restore of browser-local safe fields only.
  const [pendingResume, setPendingResume] = useState<DraftResumeRecord | null>(null);
  const [privacyOmitNotes, setPrivacyOmitNotes] = useState<DraftResumePrivacyNotes | null>(null);
  const resumeAppliedRef = useRef(false);
  const skipNextSaveRef = useRef(false);

  // Stage C/D — guided assistant shell (product entry), layered on the manual wizard.
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [assistantIntent, setAssistantIntent] = useState<AssistantIntent>(null);
  const [assistantText, setAssistantText] = useState("");
  const [assistantState, setAssistantState] = useState<AiUiState>("idle");
  const [assistantHint, setAssistantHint] = useState<string | null>(null);
  const [missingFields, setMissingFields] = useState<string[]>([]);
  const [datetimeSkipNote, setDatetimeSkipNote] = useState(false);
  // Stage D match-first: orientation for opposite-type search (default lost → search found).
  const [matchOrientation, setMatchOrientation] = useState<PostType>("lost");
  const [matchPreviewItems, setMatchPreviewItems] = useState<MatchPreviewItem[] | null>(null);
  const [matchPreviewRan, setMatchPreviewRan] = useState(false);
  const [matchNeedCategory, setMatchNeedCategory] = useState(false);
  const [pendingMatchMapped, setPendingMatchMapped] = useState<ApplySuggestionResult | null>(null);
  const [pendingMatchDescription, setPendingMatchDescription] = useState<string>("");

  const {
    register,
    handleSubmit,
    watch,
    trigger,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<DraftFormValues>({
    resolver: zodResolver(draftSchema),
    defaultValues: {
      post_type: undefined,
      category: undefined,
      description: "",
      location_text: "",
      event_time_start: "",
      event_time_end: "",
      private_identifying_info: "",
    },
  });

  const formValues = watch();
  const shellAvailable = aiAvailable || visionAvailable;

  const applySafeResumeFields = (fields: SafeDraftFields) => {
    skipNextSaveRef.current = true;
    const opts = { shouldValidate: true, shouldDirty: true } as const;
    setValue("post_type", fields.post_type, opts);
    setValue("category", fields.category, opts);
    // Final H2: free-text is never stored or restored (privacy fail-closed).
    setValue("description", "", opts);
    setValue("location_text", "", opts);
    setValue("event_time_start", fields.event_time_start ?? "", opts);
    setValue("event_time_end", fields.event_time_end ?? "", opts);
    // Never restore private_identifying_info or any image/AI state.
    setValue("private_identifying_info", "", opts);
    // Type/category are on step 1; land on step 1 so the user re-enters free text.
    setStep(1);
  };

  // Stage H2/H3: load local resume offer (opt-in unless user already chose Resume).
  useEffect(() => {
    if (!currentUser?.id || resumeAppliedRef.current || publishedPost || previewData) {
      return;
    }
    const loaded = loadDraftResume(currentUser.id);
    if (!loaded) {
      setPendingResume(null);
      setPrivacyOmitNotes(null);
      return;
    }
    if (loaded.privacy_notes && hasPrivacyOmissions(loaded.privacy_notes)) {
      setPrivacyOmitNotes(loaded.privacy_notes);
    }
    const fromReminder = searchParams.get("resume") === "1";
    if (fromReminder) {
      applySafeResumeFields(loaded.fields);
      markDraftReminderDismissed(currentUser.id, loaded.revision);
      resumeAppliedRef.current = true;
      setPendingResume(null);
      const next = new URLSearchParams(searchParams);
      next.delete("resume");
      setSearchParams(next, { replace: true });
      return;
    }
    setPendingResume(loaded);
  }, [currentUser?.id, publishedPost, previewData, searchParams, setSearchParams]);

  // Stage H2: debounced persist of non-free-text fields only (type/category/times).
  useEffect(() => {
    if (!currentUser?.id || publishedPost || previewData || submittedDraft) {
      return;
    }
    if (skipNextSaveRef.current) {
      skipNextSaveRef.current = false;
      return;
    }
    if (!formValues.post_type || !formValues.category) {
      return;
    }
    const timer = window.setTimeout(() => {
      const result = saveDraftResume(currentUser.id, {
        post_type: formValues.post_type,
        category: formValues.category,
        // Passed only to document intentional discard; helper never stores free text.
        description: formValues.description ?? null,
        location_text: formValues.location_text ?? null,
        event_time_start: formValues.event_time_start ?? null,
        event_time_end: formValues.event_time_end ?? null,
      });
      // Free text is never stored under final H2 design.
      setPrivacyOmitNotes(result.privacy_notes);
    }, 400);
    return () => window.clearTimeout(timer);
  }, [
    currentUser?.id,
    formValues.post_type,
    formValues.category,
    formValues.description,
    formValues.location_text,
    formValues.event_time_start,
    formValues.event_time_end,
    publishedPost,
    previewData,
    submittedDraft,
  ]);

  useEffect(() => {
    if (!token) {
      setAiAvailable(false);
      setVisionAvailable(false);
      return;
    }

    let isActive = true;
    setAiAvailable(false);
    setVisionAvailable(false);

    void fetchCapabilities(token)
      .then((capabilities) => {
        if (!isActive) return;
        setAiAvailable(capabilities.text_ai_suggest);
        setVisionAvailable(capabilities.vision_suggest);
      })
      .catch(() => {
        if (!isActive) return;
        setAiAvailable(false);
        setVisionAvailable(false);
      });

    return () => {
      isActive = false;
    };
  }, [token]);

  const getImageUploadErrorMessage = (error: unknown) => {
    const code = (error as { error_code?: string } | null)?.error_code;
    if (code === "unsupported_image_type") return t("images.invalidType");
    if (code === "image_too_large") return t("images.tooLarge");
    if (code === "authentication_required") return t("auth.errors.authentication_required");
    return t("images.uploadError");
  };

  const clearGuidance = () => {
    setAssistantHint(null);
    setMissingFields([]);
    setDatetimeSkipNote(false);
  };

  const clearMatchPreview = () => {
    setMatchPreviewItems(null);
    setMatchPreviewRan(false);
    setMatchNeedCategory(false);
    setPendingMatchMapped(null);
    setPendingMatchDescription("");
  };

  /**
   * Apply Stage B expanded suggestion fields into the draft form.
   * Never writes private_identifying_info. Never surfaces provider names/raw reasons.
   */
  const applySuggestionToForm = (source: SuggestionApplyInput | ApplySuggestionResult) => {
    const mapped =
      "applied" in source && Array.isArray(source.applied)
        ? (source as ApplySuggestionResult)
        : mapSuggestionToFormValues(source as SuggestionApplyInput);
    const opts = { shouldValidate: true, shouldDirty: true } as const;

    if (mapped.category) {
      setValue("category", mapped.category, opts);
    }
    if (mapped.description !== undefined) {
      setValue("description", mapped.description, opts);
    }
    if (mapped.location_text !== undefined) {
      setValue("location_text", mapped.location_text, opts);
    }
    if (mapped.event_time_start !== undefined) {
      setValue("event_time_start", mapped.event_time_start, opts);
    }
    if (mapped.event_time_end !== undefined) {
      setValue("event_time_end", mapped.event_time_end, opts);
    }

    setAssistantHint(mapped.assistantHint);
    setMissingFields(mapped.missingFields);
    setDatetimeSkipNote(mapped.skippedDatetime.length > 0);
    return mapped;
  };

  const handleRedactedFile = (file: File) => {
    setServerError(null);
    setSelectedImage(file);
    setVisionAiState("idle");
  };

  const handleRemoveImage = () => {
    setSelectedImage(null);
    setVisionAiState("idle");
  };

  const handleSelectIntent = (intent: AssistantIntent) => {
    if (!intent) return;
    setAssistantIntent(intent);
    setAssistantState("idle");
    clearGuidance();
    clearMatchPreview();
    if (intent === "match") {
      // Default orientation: user lost an item → search found posts.
      setMatchOrientation("lost");
      setValue("post_type", "lost", { shouldValidate: true, shouldDirty: true });
      return;
    }
    setValue("post_type", intent, { shouldValidate: true, shouldDirty: true });
  };

  const handleMatchOrientation = (orientation: PostType) => {
    setMatchOrientation(orientation);
    setValue("post_type", orientation, { shouldValidate: true, shouldDirty: true });
    clearMatchPreview();
    if (assistantState === "suggested" || assistantState === "error") {
      setAssistantState("idle");
    }
  };

  const handleContinueWithDraft = () => {
    if (pendingMatchMapped) {
      applySuggestionToForm(pendingMatchMapped);
      if (!pendingMatchMapped.description && pendingMatchDescription) {
        setValue("description", pendingMatchDescription, {
          shouldValidate: true,
          shouldDirty: true,
        });
      }
    } else if (pendingMatchDescription) {
      setValue("description", pendingMatchDescription, {
        shouldValidate: true,
        shouldDirty: true,
      });
    }
    setValue("post_type", matchOrientation, { shouldValidate: true, shouldDirty: true });
    setAssistantState("suggested");
    setTextAiState("suggested");
    setStep(2);
  };

  const handleAssistantSubmit = async () => {
    if (!token || !aiAvailable) return;
    const description = assistantText.trim();
    if (!description) {
      setAssistantState("empty");
      return;
    }
    setAssistantState("loading");
    clearGuidance();

    // Stage D match-first: extract public hints, then deterministic preview (no draft yet).
    if (assistantIntent === "match") {
      clearMatchPreview();
      try {
        const result = await suggestFromText(description, token);
        if (result.source === "disabled") {
          setAiAvailable(false);
          setAssistantState("idle");
          setAssistantOpen(false);
          return;
        }
        if (!result.ok) {
          setAssistantState("error");
          return;
        }

        const mapped = mapSuggestionToFormValues(result);
        setPendingMatchMapped(mapped);
        setPendingMatchDescription(description);
        setAssistantHint(mapped.assistantHint);
        setMissingFields(mapped.missingFields);
        setDatetimeSkipNote(mapped.skippedDatetime.length > 0);

        if (!mapped.category) {
          // Honest: without category hard-filter cannot run a truthful search.
          setMatchNeedCategory(true);
          setMatchPreviewItems([]);
          setMatchPreviewRan(true);
          setAssistantState("suggested");
          return;
        }

        const preview = await previewMatchCandidates(
          {
            post_type: matchOrientation,
            category: mapped.category,
            description: mapped.description ?? description,
            location_text: mapped.location_text ?? null,
            event_time_start: mapped.event_time_start ?? null,
            event_time_end: mapped.event_time_end ?? null,
          },
          token,
        );
        setMatchPreviewItems(preview.items);
        setMatchPreviewRan(true);
        setMatchNeedCategory(false);
        setAssistantState("suggested");
      } catch {
        setAssistantState("error");
      }
      return;
    }

    try {
      const result = await suggestFromText(description, token);
      if (result.source === "disabled") {
        setAiAvailable(false);
        setAssistantState("idle");
        setAssistantOpen(false);
        return;
      }
      if (!result.ok) {
        setAssistantState("error");
        return;
      }
      applySuggestionToForm(result);
      // Keep the free-text description visible if the model only filled category/location/time.
      if (!result.description?.trim() && description) {
        setValue("description", description, { shouldValidate: true, shouldDirty: true });
      }
      setAssistantState("suggested");
      setTextAiState("suggested");
      setStep(2);
    } catch {
      setAssistantState("error");
    }
  };

  const handleSuggestFromText = async () => {
    if (!token) return;
    const description = formValues.description?.trim();
    if (!description) {
      setTextAiState("empty");
      return;
    }
    setTextAiState("loading");
    clearGuidance();
    try {
      const result = await suggestFromText(description, token);
      if (result.source === "disabled") {
        // AI is off (Mode 0): hide the button for the rest of this session.
        setAiAvailable(false);
        setTextAiState("idle");
        return;
      }
      if (!result.ok) {
        setTextAiState("error");
        return;
      }
      applySuggestionToForm(result);
      setTextAiState("suggested");
      setAssistantState("suggested");
    } catch {
      setTextAiState("error");
    }
  };

  const handleSuggestFromImage = async () => {
    if (!token || !selectedImage) return;
    setVisionAiState("loading");
    clearGuidance();
    try {
      const result = await suggestFromImage(selectedImage, token);
      if (result.source === "disabled") {
        // AI is off (Mode 0): hide the button for the rest of this session.
        setVisionAvailable(false);
        setVisionAiState("idle");
        return;
      }
      if (!result.ok) {
        setVisionAiState("error");
        return;
      }
      applySuggestionToForm(result);
      setVisionAiState("suggested");
      setAssistantState("suggested");
    } catch {
      setVisionAiState("error");
    }
  };

  if (!token) {
    return (
      <div className="rounded-2xl border border-line bg-panel p-6 text-center">
        <h2 className="mb-2 text-lg font-semibold">{t("createPost.authRequired.title")}</h2>
        <p className="mb-4 text-sm text-ink/70">{t("createPost.authRequired.message")}</p>
        <a
          href="/login"
          className="inline-block rounded-full bg-accent px-5 py-2 text-sm font-medium text-white"
        >
          {t("createPost.authRequired.login")}
        </a>
      </div>
    );
  }

  const handleRestoreLocalDraft = () => {
    if (!pendingResume || !currentUser?.id) return;
    applySafeResumeFields(pendingResume.fields);
    markDraftReminderDismissed(currentUser.id, pendingResume.revision);
    resumeAppliedRef.current = true;
    setPendingResume(null);
  };

  const handleDiscardLocalDraft = () => {
    if (currentUser?.id) {
      clearDraftResume(currentUser.id);
      if (pendingResume) {
        markDraftReminderDismissed(currentUser.id, pendingResume.revision);
      }
    }
    setPendingResume(null);
  };

  const handlePublish = async () => {
    if (!isConfirmed || !previewData || !previewToken || !token) return;
    setIsPublishing(true);
    setServerError(null);
    try {
      await confirmPublish(previewData.id, previewToken, token);
      if (currentUser?.id) {
        clearDraftResume(currentUser.id);
      }
      setPublishedPost(true);
      setShowMatchReassurance(true);
    } catch (error) {
      setServerError(getAuthMessageKey(error, "errors.request_failed"));
    } finally {
      setIsPublishing(false);
    }
  };

  const handleKeepDraft = () => {
    setSubmittedDraft(true);
  };

  if (publishedPost) {
    return (
      <div className="space-y-4 rounded-2xl border border-line bg-panel p-6 text-center">
        <h2 className="text-xl font-bold text-green-700">{t("createPost.publishSuccess.title")}</h2>
        <p className="text-sm text-ink/70">{t("createPost.publishSuccess.message")}</p>
        {showMatchReassurance && (
          <MatchAlertModal
            title={t("createPost.publishSuccess.matchReassurance.title")}
            message={t("createPost.publishSuccess.matchReassurance.message")}
            primaryLabel={t("createPost.publishSuccess.matchReassurance.dismiss")}
            onPrimary={() => setShowMatchReassurance(false)}
          />
        )}
      </div>
    );
  }

  if (submittedDraft) {
    return (
      <div className="rounded-2xl border border-line bg-panel p-6 text-center">
        <h2 className="mb-2 text-lg font-semibold text-green-700">{t("createPost.success.title")}</h2>
        <p className="text-sm text-ink/70">{t("createPost.success.message")}</p>
      </div>
    );
  }

  if (previewData) {
    return (
      <div className="space-y-6 rounded-2xl border border-line bg-panel p-6">
        <div className="space-y-2 text-left">
          <h2 className="text-lg font-semibold text-accent">{t("createPost.preview.title")}</h2>
          <p className="rounded-xl border border-accent/25 bg-accentSoft p-3.5 text-sm text-ink/70">
            {t("createPost.preview.help")}
          </p>
        </div>

        <div className="space-y-4 rounded-xl border border-line bg-white p-4 text-left">
          <div>
            <h3 className="mb-1 text-xs font-semibold uppercase tracking-wider text-ink/50">
              {t("createPost.preview.publicTitle")}
            </h3>
            <p className="rounded-lg border border-slate-100 bg-slate-50 p-2.5 text-sm font-semibold text-ink">
              {previewData.title_public}
            </p>
          </div>

          <div>
            <h3 className="mb-1 text-xs font-semibold uppercase tracking-wider text-ink/50">
              {t("createPost.preview.publicDescription")}
            </h3>
            <p className="min-h-[80px] whitespace-pre-wrap rounded-lg border border-slate-100 bg-slate-50 p-2.5 text-sm text-ink">
              {previewData.description_public || "-"}
            </p>
          </div>
        </div>

        {serverError && <p className="text-left text-sm font-medium text-red-600">{serverError}</p>}

        <label className="group flex cursor-pointer items-start gap-3 text-left">
          <input
            type="checkbox"
            checked={isConfirmed}
            onChange={(event) => setIsConfirmed(event.target.checked)}
            className="mt-1 h-4 w-4 rounded border-line text-accent focus:ring-accent"
          />
          <span className="text-sm font-medium text-ink/80 transition-colors group-hover:text-ink">
            {t("createPost.preview.confirmCheckbox")}
          </span>
        </label>

        <div className="flex gap-3">
          <button
            type="button"
            onClick={handleKeepDraft}
            className="flex-1 rounded-full border border-line bg-white py-2.5 text-sm font-medium text-ink transition-colors hover:bg-slate-50"
          >
            {t("createPost.preview.saveDraftButton")}
          </button>
          <button
            type="button"
            onClick={handlePublish}
            disabled={!isConfirmed || isPublishing}
            className="flex-1 rounded-full bg-accent py-2.5 text-sm font-medium text-white shadow-sm transition-all hover:bg-accent/90 disabled:opacity-50"
          >
            {isPublishing ? "..." : t("createPost.preview.publishButton")}
          </button>
        </div>
      </div>
    );
  }

  const nextStep = async () => {
    if (step === 1) {
      const valid = await trigger(["post_type", "category"]);
      if (!valid) return;
      setStep(2);
      return;
    }

    if (step === 2) {
      setStep(3);
    }
  };

  const prevStep = () => {
    if (step > 1) setStep(step - 1);
  };

  const onSubmit = async (data: DraftFormValues) => {
    setServerError(null);

    const payload: DraftCreateRequest = {
      post_type: data.post_type,
      category: data.category,
      description: data.description || null,
      location_text: data.location_text || null,
      event_time_start: data.event_time_start || null,
      event_time_end: data.event_time_end || null,
      private_identifying_info: data.private_identifying_info || null,
    };

    try {
      const draft = await createDraft(payload, token);
      if (selectedImage) {
        await uploadPostImage(draft.id, selectedImage, "public", token);
      }
      const preview = await generatePreview(draft.id, token);
      setPreviewData(preview);
      setPreviewToken(preview.preview_token);
    } catch (error) {
      const code = (error as { error_code?: string } | null)?.error_code;
      if (code === "unsupported_image_type" || code === "image_too_large") {
        setServerError(getImageUploadErrorMessage(error));
        return;
      }
      setServerError(getAuthMessageKey(error, "errors.request_failed"));
    }
  };

  const missingFieldLabel = (field: string) => {
    const key = `createPost.assistant.missing.${field}`;
    const label = t(key);
    return label === key ? field : label;
  };

  return (
    <div className="space-y-4">
      {pendingResume && (
        <section
          className="rounded-2xl border border-amber-300 bg-amber-50 p-4 text-left"
          data-testid="draft-local-resume-banner"
          role="region"
          aria-label={t("draftResume.banner.title")}
        >
          <h2 className="text-sm font-semibold text-amber-900">{t("draftResume.banner.title")}</h2>
          <p className="mt-1 text-xs text-amber-900/80">{t("draftResume.banner.message")}</p>
          <p className="mt-1 text-xs text-amber-900/60">{t("draftResume.banner.localOnly")}</p>
          {(hasPrivacyOmissions(pendingResume.privacy_notes) ||
            hasPrivacyOmissions(privacyOmitNotes)) && (
            <p
              className="mt-1 text-xs text-amber-900/70"
              data-testid="draft-local-privacy-omit-note"
            >
              {t("draftResume.banner.privacyOmitNote")}
            </p>
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={handleRestoreLocalDraft}
              className="rounded-full bg-accent px-4 py-1.5 text-xs font-semibold text-white"
              data-testid="draft-local-restore"
            >
              {t("draftResume.banner.restore")}
            </button>
            <button
              type="button"
              onClick={handleDiscardLocalDraft}
              className="rounded-full border border-line bg-white px-4 py-1.5 text-xs font-semibold text-ink"
              data-testid="draft-local-discard"
            >
              {t("draftResume.banner.discard")}
            </button>
          </div>
        </section>
      )}
      {!pendingResume && hasPrivacyOmissions(privacyOmitNotes) && (
        <p
          className="rounded-xl border border-line bg-panel px-3 py-2 text-xs text-ink/60"
          data-testid="draft-local-privacy-omit-note"
        >
          {t("draftResume.banner.privacyOmitNote")}
        </p>
      )}
      {shellAvailable && (
        <section
          className="rounded-2xl border border-accent/30 bg-accentSoft/40 p-4"
          data-testid="ai-assistant-shell"
          aria-label={t("createPost.assistant.title")}
        >
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-accent">{t("createPost.assistant.title")}</h2>
              <p className="mt-0.5 text-xs text-ink/60">{t("createPost.assistant.subtitle")}</p>
            </div>
            <button
              type="button"
              data-testid="ai-assistant-launcher"
              onClick={() => setAssistantOpen((open) => !open)}
              className="shrink-0 rounded-full border border-accent/40 bg-white px-3 py-1.5 text-xs font-semibold text-accent transition-colors hover:bg-accent/10"
            >
              {assistantOpen ? t("createPost.assistant.close") : t("createPost.assistant.open")}
            </button>
          </div>

          {assistantOpen && (
            <div className="mt-3 space-y-3">
              <p className="text-xs font-medium text-ink/70">{t("createPost.assistant.howCanWeHelp")}</p>

              <div
                className="grid gap-2 sm:grid-cols-3"
                role="group"
                aria-label={t("createPost.assistant.howCanWeHelp")}
                data-testid="ai-assistant-intents"
              >
                <button
                  type="button"
                  data-testid="assistant-intent-match"
                  onClick={() => handleSelectIntent("match")}
                  className={`rounded-xl border px-3 py-2.5 text-left text-xs font-medium transition-colors ${
                    assistantIntent === "match"
                      ? "border-accent bg-white font-semibold text-ink shadow-sm"
                      : "border-line bg-white text-ink/80 hover:border-accent/40"
                  }`}
                >
                  {t("createPost.assistant.intents.findMatch")}
                </button>
                <button
                  type="button"
                  data-testid="assistant-intent-lost"
                  onClick={() => handleSelectIntent("lost")}
                  className={`rounded-xl border px-3 py-2.5 text-left text-xs font-medium transition-colors ${
                    assistantIntent === "lost"
                      ? "border-accent bg-white font-semibold text-ink shadow-sm"
                      : "border-line bg-white text-ink/80 hover:border-accent/40"
                  }`}
                >
                  {t("createPost.assistant.intents.lost")}
                </button>
                <button
                  type="button"
                  data-testid="assistant-intent-found"
                  onClick={() => handleSelectIntent("found")}
                  className={`rounded-xl border px-3 py-2.5 text-left text-xs font-medium transition-colors ${
                    assistantIntent === "found"
                      ? "border-accent bg-white font-semibold text-ink shadow-sm"
                      : "border-line bg-white text-ink/80 hover:border-accent/40"
                  }`}
                >
                  {t("createPost.assistant.intents.found")}
                </button>
              </div>

              <p
                className="text-[11px] leading-relaxed text-ink/50"
                data-testid="assistant-helper"
              >
                {assistantIntent === "match"
                  ? t("createPost.assistant.findMatchHelper")
                  : t("createPost.assistant.helperTips")}
              </p>
              <p className="text-[11px] leading-relaxed text-ink/50" data-testid="assistant-helper-tips">
                {t("createPost.assistant.helperTips")}
              </p>

              {assistantIntent === "match" && aiAvailable && (
                <div
                  className="flex flex-wrap gap-2"
                  role="group"
                  aria-label={t("createPost.assistant.matchOrientationLabel")}
                  data-testid="assistant-match-orientation"
                >
                  <span className="w-full text-[11px] font-medium text-ink/60">
                    {t("createPost.assistant.matchOrientationLabel")}
                  </span>
                  <button
                    type="button"
                    data-testid="match-orientation-lost"
                    onClick={() => handleMatchOrientation("lost")}
                    className={`rounded-full border px-3 py-1 text-[11px] font-semibold transition-colors ${
                      matchOrientation === "lost"
                        ? "border-accent bg-white text-accent"
                        : "border-line bg-white text-ink/70 hover:border-accent/40"
                    }`}
                  >
                    {t("createPost.assistant.matchOrientationLost")}
                  </button>
                  <button
                    type="button"
                    data-testid="match-orientation-found"
                    onClick={() => handleMatchOrientation("found")}
                    className={`rounded-full border px-3 py-1 text-[11px] font-semibold transition-colors ${
                      matchOrientation === "found"
                        ? "border-accent bg-white text-accent"
                        : "border-line bg-white text-ink/70 hover:border-accent/40"
                    }`}
                  >
                    {t("createPost.assistant.matchOrientationFound")}
                  </button>
                </div>
              )}

              {assistantIntent && aiAvailable && (
                <div className="space-y-2">
                  <label className="block text-xs font-medium text-ink/80" htmlFor="ai-assistant-input">
                    {t("createPost.assistant.inputLabel")}
                  </label>
                  <textarea
                    id="ai-assistant-input"
                    data-testid="ai-assistant-input"
                    className="min-h-[88px] w-full rounded-xl border border-line bg-white p-3 text-sm"
                    placeholder={t("createPost.assistant.inputPlaceholder")}
                    value={assistantText}
                    onChange={(event) => {
                      setAssistantText(event.target.value);
                      if (
                        assistantState === "suggested" ||
                        assistantState === "empty" ||
                        assistantState === "error"
                      ) {
                        setAssistantState("idle");
                      }
                    }}
                  />
                  <button
                    type="button"
                    data-testid="ai-assistant-submit"
                    onClick={handleAssistantSubmit}
                    disabled={assistantState === "loading"}
                    className="rounded-full border border-accent/40 bg-white px-3.5 py-1.5 text-xs font-semibold text-accent transition-colors hover:bg-accent/10 disabled:opacity-50"
                  >
                    {assistantState === "loading"
                      ? assistantIntent === "match"
                        ? t("createPost.assistant.loadingMatch")
                        : t("createPost.assistant.loading")
                      : assistantIntent === "match"
                        ? t("createPost.assistant.submitMatch")
                        : t("createPost.assistant.submit")}
                  </button>
                  {assistantState === "empty" && (
                    <p className="text-xs text-ink/50">{t("createPost.assistant.emptyNote")}</p>
                  )}
                  {assistantState === "error" && (
                    <p className="text-xs text-red-600" data-testid="ai-assistant-error" role="alert">
                      {assistantIntent === "match"
                        ? t("createPost.assistant.matchErrorNote")
                        : t("createPost.assistant.errorNote")}
                    </p>
                  )}
                </div>
              )}

              {assistantIntent && !aiAvailable && (
                <p className="text-xs text-ink/50">{t("createPost.assistant.textUnavailable")}</p>
              )}

              {assistantIntent === "match" && matchPreviewRan && (
                <div
                  className="space-y-2 rounded-xl border border-line bg-white p-3"
                  data-testid="assistant-match-preview"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="text-xs font-semibold text-ink">
                        {t("createPost.assistant.matchResultsTitle")}
                      </h3>
                      <p className="mt-0.5 text-[11px] leading-relaxed text-ink/55">
                        {t("createPost.assistant.matchResultsIntro")}
                      </p>
                    </div>
                    <span
                      className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-ink/60"
                      data-testid="assistant-match-preview-badge"
                    >
                      {t("createPost.assistant.matchPreviewRan")}
                    </span>
                  </div>

                  {matchNeedCategory && (
                    <p className="text-xs text-amber-800" data-testid="assistant-match-need-category">
                      {t("createPost.assistant.matchNeedCategory")}
                    </p>
                  )}

                  {!matchNeedCategory && matchPreviewItems && matchPreviewItems.length === 0 && (
                    <p className="text-xs text-ink/60" data-testid="assistant-match-empty">
                      {t("createPost.assistant.matchNoResults")}
                    </p>
                  )}

                  {matchPreviewItems && matchPreviewItems.length > 0 && (
                    <ul className="space-y-2" data-testid="assistant-match-list">
                      {matchPreviewItems.map((item) => (
                        <li
                          key={item.candidate_post_id}
                          className="rounded-xl border border-line bg-surface p-3 space-y-2"
                          data-testid="assistant-match-item"
                          data-candidate-id={item.candidate_post_id}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <h4 className="text-xs font-bold leading-tight text-ink">
                              {item.candidate_post.title_public}
                            </h4>
                            <span
                              className={`inline-block shrink-0 rounded px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide border ${
                                item.score_level === "high"
                                  ? "bg-emerald-50 text-emerald-600 border-emerald-100"
                                  : item.score_level === "medium"
                                    ? "bg-blue-50 text-blue-600 border-blue-100"
                                    : "bg-slate-50 text-slate-600 border-slate-100"
                              }`}
                              data-testid="assistant-match-score"
                            >
                              {t(`matching.levels.${item.score_level}`, {
                                defaultValue: item.score_level,
                              })}{" "}
                              ({item.score}%)
                            </span>
                          </div>
                          {item.candidate_post.description_public && (
                            <p className="line-clamp-2 text-[11px] text-slate-500">
                              {item.candidate_post.description_public}
                            </p>
                          )}
                          {item.candidate_post.location_public && (
                            <p className="text-[11px] text-slate-500">
                              {item.candidate_post.location_public}
                            </p>
                          )}
                          <div
                            className={`grid gap-1 rounded-lg border border-line bg-slate-50/50 p-1.5 text-center text-[10px] font-semibold uppercase tracking-wider text-slate-400 ${
                              item.score_breakdown_json.semantic_score !== undefined &&
                              item.score_breakdown_json.semantic_score !== null
                                ? "grid-cols-6"
                                : "grid-cols-5"
                            }`}
                            data-testid="assistant-match-breakdown"
                          >
                            <div>
                              <div className="text-slate-500">{t("matching.breakdown.category")}</div>
                              <div className="font-bold text-slate-700">
                                {item.score_breakdown_json.category_score}%
                              </div>
                            </div>
                            <div>
                              <div className="text-slate-500">{t("matching.breakdown.location")}</div>
                              <div className="font-bold text-slate-700">
                                {item.score_breakdown_json.location_score}%
                              </div>
                            </div>
                            <div>
                              <div className="text-slate-500">{t("matching.breakdown.time")}</div>
                              <div className="font-bold text-slate-700">
                                {item.score_breakdown_json.time_score}%
                              </div>
                            </div>
                            <div>
                              <div className="text-slate-500">{t("matching.breakdown.keyword")}</div>
                              <div className="font-bold text-slate-700">
                                {item.score_breakdown_json.keyword_score}%
                              </div>
                            </div>
                            {item.score_breakdown_json.semantic_score !== undefined &&
                              item.score_breakdown_json.semantic_score !== null && (
                                <div>
                                  <div className="text-slate-500">
                                    {t("matching.breakdown.semantic")}
                                  </div>
                                  <div className="font-bold text-slate-700">
                                    {item.score_breakdown_json.semantic_score}%
                                  </div>
                                </div>
                              )}
                            <div>
                              <div className="text-slate-500">{t("matching.breakdown.identity")}</div>
                              <div className="font-bold text-slate-700">
                                {item.score_breakdown_json.identity_score_if_available}%
                              </div>
                            </div>
                          </div>
                          <div className="flex justify-end">
                            <a
                              href={`/posts/${item.candidate_post_id}`}
                              target="_blank"
                              rel="noreferrer"
                              className="rounded border border-accent/20 bg-accent/10 px-2 py-1 text-[11px] font-semibold text-accent hover:bg-accent/20"
                              data-testid="assistant-match-view-post"
                            >
                              {t("createPost.assistant.matchViewPost")}
                            </a>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}

                  <button
                    type="button"
                    data-testid="assistant-match-continue-draft"
                    onClick={handleContinueWithDraft}
                    className="w-full rounded-full border border-line bg-white px-3 py-2 text-xs font-semibold text-ink transition-colors hover:border-accent/40 hover:bg-accent/5"
                  >
                    {t("createPost.assistant.matchContinueDraft")}
                  </button>
                </div>
              )}
            </div>
          )}

          {(assistantHint || missingFields.length > 0 || datetimeSkipNote || (assistantState === "suggested" && assistantIntent !== "match")) && (
            <div className="mt-3 space-y-1.5 rounded-xl border border-accent/20 bg-white/80 p-3">
              {assistantState === "suggested" && assistantIntent !== "match" && (
                <p className="text-xs font-medium text-accent" data-testid="ai-assistant-badge">
                  {t("createPost.assistant.badge")}
                </p>
              )}
              {assistantHint && (
                <p className="text-xs text-ink/70" data-testid="assistant-hint">
                  {assistantHint}
                </p>
              )}
              {missingFields.length > 0 && (
                <div data-testid="assistant-missing-fields" className="flex flex-wrap gap-1.5">
                  <span className="text-[11px] text-ink/50">{t("createPost.assistant.missingLabel")}</span>
                  {missingFields.map((field) => (
                    <span
                      key={field}
                      data-testid={`ai-missing-${field}`}
                      className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-ink/70"
                    >
                      {missingFieldLabel(field)}
                    </span>
                  ))}
                </div>
              )}
              {datetimeSkipNote && (
                <p className="text-[11px] text-amber-700" data-testid="ai-assistant-datetime-skip">
                  {t("createPost.assistant.datetimeSkipNote")}
                </p>
              )}
            </div>
          )}
        </section>
      )}

      <div className="flex items-center gap-2">
        {[1, 2, 3].map((currentStep) => (
          <div
            key={currentStep}
            className={`h-1.5 flex-1 rounded-full ${currentStep <= step ? "bg-accent" : "bg-line"}`}
          />
        ))}
      </div>

      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        {step === 1 && (
          <fieldset className="space-y-4 rounded-2xl border border-line bg-panel p-4">
            <legend className="text-sm font-semibold text-accent">{t("createPost.step1.label")}</legend>

            <div>
              <label className="mb-1.5 block text-sm font-medium">{t("createPost.step1.postType")}</label>
              <div className="grid grid-cols-2 gap-2">
                {postTypes.map((postType) => (
                  <label
                    key={postType}
                    className={`flex cursor-pointer items-center justify-center rounded-xl border p-3 text-sm font-medium transition-colors ${
                      formValues.post_type === postType
                        ? "border-accent bg-accentSoft font-semibold text-ink"
                        : "border-line bg-white text-ink/70"
                    }`}
                  >
                    <input type="radio" value={postType} className="sr-only" {...register("post_type")} />
                    {t(`createPost.step1.${postType}`)}
                  </label>
                ))}
              </div>
              {errors.post_type && (
                <p className="mt-1 text-xs text-red-600">{t("createPost.validation.postTypeRequired")}</p>
              )}
            </div>

            <div>
              <label className="mb-1.5 block text-sm font-medium">{t("createPost.step1.category")}</label>
              <select className="w-full rounded-xl border border-line bg-white p-3 text-sm" {...register("category")}>
                <option value="">--</option>
                {categories.map((category) => (
                  <option key={category} value={category}>
                    {t(`createPost.step1.categories.${category}`)}
                  </option>
                ))}
              </select>
              {errors.category && (
                <p className="mt-1 text-xs text-red-600">{t("createPost.validation.categoryRequired")}</p>
              )}
            </div>
          </fieldset>
        )}

        {step === 2 && (
          <fieldset className="space-y-4 rounded-2xl border border-line bg-panel p-4">
            <legend className="text-sm font-semibold text-accent">{t("createPost.step2.label")}</legend>

            <div>
              <label className="mb-1.5 block text-sm font-medium">{t("createPost.step2.description")}</label>
              <textarea
                className="min-h-[100px] w-full rounded-xl border border-line bg-white p-3 text-sm"
                placeholder={t("createPost.step2.descriptionPlaceholder")}
                {...register("description", {
                  onChange: () => {
                    if (textAiState === "suggested" || textAiState === "empty" || textAiState === "error") {
                      setTextAiState("idle");
                    }
                  },
                })}
              />
              {!selectedImage && aiAvailable && (
                <div className="mt-2 space-y-1.5">
                  <button
                    type="button"
                    onClick={handleSuggestFromText}
                    disabled={textAiState === "loading"}
                    className="rounded-full border border-accent/40 bg-accentSoft px-3.5 py-1.5 text-xs font-semibold text-accent transition-colors hover:bg-accent/10 disabled:opacity-50"
                  >
                    {textAiState === "loading"
                      ? t("createPost.step2.textAi.loading")
                      : t("createPost.step2.textAi.suggestButton")}
                  </button>
                  {textAiState === "suggested" && (
                    <p className="text-xs font-medium text-accent">{t("createPost.step2.textAi.badge")}</p>
                  )}
                  {textAiState === "empty" && (
                    <p className="text-xs text-ink/50">{t("createPost.step2.textAi.emptyNote")}</p>
                  )}
                  {textAiState === "error" && (
                    <p className="text-xs text-red-600">{t("createPost.step2.textAi.errorNote")}</p>
                  )}
                </div>
              )}
            </div>

            <div>
              <label className="mb-1.5 block text-sm font-medium">{t("createPost.step2.location")}</label>
              <input
                type="text"
                className="w-full rounded-xl border border-line bg-white p-3 text-sm"
                placeholder={t("createPost.step2.locationPlaceholder")}
                {...register("location_text")}
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1.5 block text-sm font-medium">{t("createPost.step2.eventTimeStart")}</label>
                <input
                  type="datetime-local"
                  className="w-full rounded-xl border border-line bg-white p-3 text-sm"
                  {...register("event_time_start")}
                />
              </div>
              <div>
                <label className="mb-1.5 block text-sm font-medium">{t("createPost.step2.eventTimeEnd")}</label>
                <input
                  type="datetime-local"
                  className="w-full rounded-xl border border-line bg-white p-3 text-sm"
                  {...register("event_time_end")}
                />
              </div>
            </div>
            {errors.event_time_end && (
              <p className="text-xs text-red-600">{t("createPost.validation.timeEndBeforeStart")}</p>
            )}

            <ImageRedactionEditor
              onRedactedFile={handleRedactedFile}
              onCancel={handleRemoveImage}
              initialImage={selectedImage}
            />

            {selectedImage && visionAvailable && (
              <div className="space-y-1.5">
                <p className="text-xs text-ink/50">{t("createPost.step2.visionAi.consentNotice")}</p>
                <button
                  type="button"
                  onClick={handleSuggestFromImage}
                  disabled={visionAiState === "loading"}
                  className="rounded-full border border-accent/40 bg-accentSoft px-3.5 py-1.5 text-xs font-semibold text-accent transition-colors hover:bg-accent/10 disabled:opacity-50"
                >
                  {visionAiState === "loading"
                    ? t("createPost.step2.visionAi.loading")
                    : t("createPost.step2.visionAi.suggestButton")}
                </button>
                {visionAiState === "suggested" && (
                  <p className="text-xs font-medium text-accent">{t("createPost.step2.visionAi.badge")}</p>
                )}
                {visionAiState === "error" && (
                  <p className="text-xs text-red-600">{t("createPost.step2.visionAi.errorNote")}</p>
                )}
              </div>
            )}
          </fieldset>
        )}

        {step === 3 && (
          <fieldset className="space-y-4 rounded-2xl border border-line bg-panel p-4">
            <legend className="text-sm font-semibold text-accent">{t("createPost.step3.label")}</legend>

            <div>
              <label className="mb-1.5 block text-sm font-medium">{t("createPost.step3.privateInfo")}</label>
              <textarea
                className="min-h-[80px] w-full rounded-xl border border-line bg-white p-3 text-sm"
                placeholder={t("createPost.step3.privateInfoPlaceholder")}
                {...register("private_identifying_info")}
              />
              <p className="mt-1 text-xs text-ink/50">{t("createPost.step3.privateInfoHelp")}</p>
            </div>

            <div className="space-y-2 rounded-xl bg-slate-50 p-3 text-sm">
              <h3 className="font-semibold">{t("createPost.step3.reviewTitle")}</h3>
              <div className="grid grid-cols-2 gap-x-3 gap-y-1">
                <span className="text-ink/50">{t("createPost.step3.reviewPostType")}</span>
                <span>{formValues.post_type ? t(`createPost.step1.${formValues.post_type}`) : "-"}</span>

                <span className="text-ink/50">{t("createPost.step3.reviewCategory")}</span>
                <span>{formValues.category ? t(`createPost.step1.categories.${formValues.category}`) : "-"}</span>

                <span className="text-ink/50">{t("createPost.step3.reviewDescription")}</span>
                <span>{formValues.description || "-"}</span>

                <span className="text-ink/50">{t("createPost.step3.reviewLocation")}</span>
                <span>{formValues.location_text || "-"}</span>

                <span className="text-ink/50">{t("createPost.step3.reviewTimeStart")}</span>
                <span>{formValues.event_time_start || "-"}</span>

                <span className="text-ink/50">{t("createPost.step3.reviewTimeEnd")}</span>
                <span>{formValues.event_time_end || "-"}</span>

                <span className="text-ink/50">{t("createPost.step3.reviewPrivate")}</span>
                <span>{formValues.private_identifying_info ? t("createPost.step3.reviewYes") : t("createPost.step3.reviewNo")}</span>

                <span className="text-ink/50">{t("createPost.step3.reviewImage")}</span>
                <span>{selectedImage ? t("createPost.step3.reviewYes") : t("createPost.step3.reviewNo")}</span>
              </div>
            </div>

            {serverError && <p className="text-sm text-red-600">{serverError}</p>}
          </fieldset>
        )}

        <div className="flex gap-3">
          {step > 1 && (
            <button
              type="button"
              onClick={prevStep}
              className="flex-1 rounded-full border border-line bg-white py-2.5 text-sm font-medium text-ink"
            >
              {t("createPost.back")}
            </button>
          )}
          {step < 3 ? (
            <button
              type="button"
              onClick={nextStep}
              className="flex-1 rounded-full bg-accent py-2.5 text-sm font-medium text-white"
            >
              {t("createPost.next")}
            </button>
          ) : (
            <button
              type="submit"
              disabled={isSubmitting}
              className="flex-1 rounded-full bg-accent py-2.5 text-sm font-medium text-white disabled:opacity-50"
            >
              {isSubmitting ? "..." : t("createPost.submit")}
            </button>
          )}
        </div>
      </form>
    </div>
  );
}
