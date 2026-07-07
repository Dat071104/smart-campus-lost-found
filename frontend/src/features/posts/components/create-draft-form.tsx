import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";

import { useAuth } from "../../auth/auth-context";
import {
  confirmPublish,
  createDraft,
  fetchCapabilities,
  generatePreview,
  suggestFromImage,
  suggestFromText,
  uploadPostImage,
} from "../api/posts-api";
import { MatchAlertModal } from "../../../components/match-alert-modal";
import { ImageRedactionEditor } from "./image-redaction-editor";
import type {
  DraftCreateRequest,
  DraftPreviewResponse,
  PostCategory,
  PostType,
} from "../api/posts-api";
import { getAuthMessageKey } from "../../auth/auth-context";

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

export function CreateDraftForm() {
  const { t } = useTranslation();
  const { token } = useAuth();
  const [step, setStep] = useState(1);
  const [serverError, setServerError] = useState<string | null>(null);
  const [submittedDraft, setSubmittedDraft] = useState(false);
  const [previewData, setPreviewData] = useState<DraftPreviewResponse | null>(null);
  const [previewToken, setPreviewToken] = useState<string | null>(null);
  const [isConfirmed, setIsConfirmed] = useState(false);
  const [isPublishing, setIsPublishing] = useState(false);
  const [publishedPost, setPublishedPost] = useState(false);
  const [selectedImage, setSelectedImage] = useState<File | null>(null);
  const [textAiState, setTextAiState] = useState<"idle" | "loading" | "suggested" | "empty" | "error">("idle");
  // Fail closed: keep the affordance hidden until capabilities explicitly say
  // text AI is available for this authenticated session.
  const [aiAvailable, setAiAvailable] = useState(false);
  const [visionAiState, setVisionAiState] = useState<"idle" | "loading" | "suggested" | "error">("idle");
  // Fail closed: same gating pattern as text AI, keyed off vision_suggest.
  const [visionAvailable, setVisionAvailable] = useState(false);
  const [showMatchReassurance, setShowMatchReassurance] = useState(false);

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

  useEffect(() => {
    if (!token) {
      setAiAvailable(false);
      return;
    }

    let isActive = true;
    setAiAvailable(false);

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

  const handleRedactedFile = (file: File) => {
    setServerError(null);
    setSelectedImage(file);
    setVisionAiState("idle");
  };

  const handleRemoveImage = () => {
    setSelectedImage(null);
    setVisionAiState("idle");
  };

  const handleSuggestFromText = async () => {
    if (!token) return;
    const description = formValues.description?.trim();
    if (!description) {
      setTextAiState("empty");
      return;
    }
    setTextAiState("loading");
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
      if (result.category) {
        setValue("category", result.category as DraftFormValues["category"], { shouldValidate: true });
      }
      if (result.description) {
        setValue("description", result.description, { shouldValidate: true });
      }
      setTextAiState("suggested");
    } catch {
      setTextAiState("error");
    }
  };

  const handleSuggestFromImage = async () => {
    if (!token || !selectedImage) return;
    setVisionAiState("loading");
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
      if (result.category) {
        setValue("category", result.category as DraftFormValues["category"], { shouldValidate: true });
      }
      if (result.description) {
        setValue("description", result.description, { shouldValidate: true });
      }
      setVisionAiState("suggested");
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

  const handlePublish = async () => {
    if (!isConfirmed || !previewData || !previewToken) return;
    setIsPublishing(true);
    setServerError(null);
    try {
      await confirmPublish(previewData.id, previewToken, token);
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

  return (
    <div className="space-y-4">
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
