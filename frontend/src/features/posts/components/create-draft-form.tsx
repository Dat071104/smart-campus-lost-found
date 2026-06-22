import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";

import { useAuth } from "../../auth/auth-context";
import { createDraft, generatePreview, confirmPublish } from "../api/posts-api";
import type { PostType, PostCategory, DraftCreateRequest, DraftPreviewResponse } from "../api/posts-api";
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
  const [submittedDraft, setSubmittedDraft] = useState<boolean>(false);
  const [previewData, setPreviewData] = useState<DraftPreviewResponse | null>(null);
  const [previewToken, setPreviewToken] = useState<string | null>(null);
  const [isConfirmed, setIsConfirmed] = useState<boolean>(false);
  const [isPublishing, setIsPublishing] = useState<boolean>(false);
  const [publishedPost, setPublishedPost] = useState<boolean>(false);

  const {
    register,
    handleSubmit,
    watch,
    trigger,
    formState: { errors, isSubmitting },
    getValues,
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

  if (!token) {
    return (
      <div className="rounded-2xl border border-line bg-panel p-6 text-center">
        <h2 className="text-lg font-semibold mb-2">{t("createPost.authRequired.title")}</h2>
        <p className="text-sm text-ink/70 mb-4">{t("createPost.authRequired.message")}</p>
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
      await confirmPublish(previewData.id, previewToken, token!);
      setPublishedPost(true);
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
      <div className="rounded-2xl border border-line bg-panel p-6 text-center space-y-4">
        <h2 className="text-xl font-bold text-green-700">
          {t("createPost.publishSuccess.title")}
        </h2>
        <p className="text-sm text-ink/70">{t("createPost.publishSuccess.message")}</p>
      </div>
    );
  }

  if (submittedDraft) {
    return (
      <div className="rounded-2xl border border-line bg-panel p-6 text-center">
        <h2 className="text-lg font-semibold mb-2 text-green-700">
          {t("createPost.success.title")}
        </h2>
        <p className="text-sm text-ink/70">{t("createPost.success.message")}</p>
      </div>
    );
  }

  if (previewData) {
    return (
      <div className="rounded-2xl border border-line bg-panel p-6 space-y-6">
        <div className="space-y-2 text-left">
          <h2 className="text-lg font-semibold text-accent">
            {t("createPost.preview.title")}
          </h2>
          <p className="text-sm text-ink/70 bg-accentSoft p-3.5 rounded-xl border border-accent/25">
            {t("createPost.preview.help")}
          </p>
        </div>

        <div className="space-y-4 rounded-xl border border-line bg-white p-4 text-left">
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-ink/50 mb-1">
              {t("createPost.preview.publicTitle")}
            </h3>
            <p className="text-sm font-semibold text-ink bg-slate-50 p-2.5 rounded-lg border border-slate-100">
              {previewData.title_public}
            </p>
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-ink/50 mb-1">
              {t("createPost.preview.publicDescription")}
            </h3>
            <p className="text-sm text-ink bg-slate-50 p-2.5 rounded-lg border border-slate-100 whitespace-pre-wrap min-h-[80px]">
              {previewData.description_public || "—"}
            </p>
          </div>
        </div>

        {serverError && (
          <p className="text-sm text-red-600 font-medium text-left">{serverError}</p>
        )}

        <label className="flex items-start gap-3 cursor-pointer group text-left">
          <input
            type="checkbox"
            checked={isConfirmed}
            onChange={(e) => setIsConfirmed(e.target.checked)}
            className="mt-1 h-4 w-4 rounded border-line text-accent focus:ring-accent"
          />
          <span className="text-sm text-ink/80 group-hover:text-ink transition-colors font-medium">
            {t("createPost.preview.confirmCheckbox")}
          </span>
        </label>

        <div className="flex gap-3">
          <button
            type="button"
            onClick={handleKeepDraft}
            className="flex-1 rounded-full border border-line bg-white py-2.5 text-sm font-medium text-ink hover:bg-slate-50 transition-colors"
          >
            {t("createPost.preview.saveDraftButton")}
          </button>
          <button
            type="button"
            onClick={handlePublish}
            disabled={!isConfirmed || isPublishing}
            className="flex-1 rounded-full bg-accent py-2.5 text-sm font-medium text-white hover:bg-accent/90 disabled:opacity-50 transition-all shadow-sm"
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
    } else if (step === 2) {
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
      const draft = await createDraft(payload, token!);
      const preview = await generatePreview(draft.id, token!);
      setPreviewData(preview);
      setPreviewToken(preview.preview_token);
    } catch (error) {
      setServerError(getAuthMessageKey(error, "errors.request_failed"));
    }
  };

  return (
    <div className="space-y-4">
      {/* Step indicator */}
      <div className="flex items-center gap-2">
        {[1, 2, 3].map((s) => (
          <div
            key={s}
            className={`flex-1 h-1.5 rounded-full ${
              s <= step ? "bg-accent" : "bg-line"
            }`}
          />
        ))}
      </div>

      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        {/* Step 1: post_type + category */}
        {step === 1 && (
          <fieldset className="rounded-2xl border border-line bg-panel p-4 space-y-4">
            <legend className="text-sm font-semibold text-accent">
              {t("createPost.step1.label")}
            </legend>

            <div>
              <label className="block text-sm font-medium mb-1.5">
                {t("createPost.step1.postType")}
              </label>
              <div className="grid grid-cols-2 gap-2">
                {postTypes.map((pt) => (
                  <label
                    key={pt}
                    className={`flex items-center justify-center rounded-xl border p-3 text-sm font-medium cursor-pointer transition-colors ${
                      formValues.post_type === pt
                    ? "border-accent bg-accentSoft text-ink font-semibold"
                    : "border-line bg-white text-ink/70"
                    }`}
                  >
                    <input
                      type="radio"
                      value={pt}
                      className="sr-only"
                      {...register("post_type")}
                    />
                    {t(`createPost.step1.${pt}`)}
                  </label>
                ))}
              </div>
              {errors.post_type && (
                <p className="text-xs text-red-600 mt-1">
                  {t("createPost.validation.postTypeRequired")}
                </p>
              )}
            </div>

            <div>
              <label className="block text-sm font-medium mb-1.5">
                {t("createPost.step1.category")}
              </label>
              <select
                className="w-full rounded-xl border border-line bg-white p-3 text-sm"
                {...register("category")}
              >
                <option value="">--</option>
                {categories.map((c) => (
                  <option key={c} value={c}>
                    {t(`createPost.step1.categories.${c}`)}
                  </option>
                ))}
              </select>
              {errors.category && (
                <p className="text-xs text-red-600 mt-1">
                  {t("createPost.validation.categoryRequired")}
                </p>
              )}
            </div>
          </fieldset>
        )}

        {/* Step 2: description, location, times */}
        {step === 2 && (
          <fieldset className="rounded-2xl border border-line bg-panel p-4 space-y-4">
            <legend className="text-sm font-semibold text-accent">
              {t("createPost.step2.label")}
            </legend>

            <div>
              <label className="block text-sm font-medium mb-1.5">
                {t("createPost.step2.description")}
              </label>
              <textarea
                className="w-full rounded-xl border border-line bg-white p-3 text-sm min-h-[100px]"
                placeholder={t("createPost.step2.descriptionPlaceholder")}
                {...register("description")}
              />
            </div>

            <div>
              <label className="block text-sm font-medium mb-1.5">
                {t("createPost.step2.location")}
              </label>
              <input
                type="text"
                className="w-full rounded-xl border border-line bg-white p-3 text-sm"
                placeholder={t("createPost.step2.locationPlaceholder")}
                {...register("location_text")}
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium mb-1.5">
                  {t("createPost.step2.eventTimeStart")}
                </label>
                <input
                  type="datetime-local"
                  className="w-full rounded-xl border border-line bg-white p-3 text-sm"
                  {...register("event_time_start")}
                />
              </div>
              <div>
                <label className="block text-sm font-medium mb-1.5">
                  {t("createPost.step2.eventTimeEnd")}
                </label>
                <input
                  type="datetime-local"
                  className="w-full rounded-xl border border-line bg-white p-3 text-sm"
                  {...register("event_time_end")}
                />
              </div>
            </div>
            {errors.event_time_end && (
              <p className="text-xs text-red-600">
                {t("createPost.validation.timeEndBeforeStart")}
              </p>
            )}
          </fieldset>
        )}

        {/* Step 3: private info + review */}
        {step === 3 && (
          <fieldset className="rounded-2xl border border-line bg-panel p-4 space-y-4">
            <legend className="text-sm font-semibold text-accent">
              {t("createPost.step3.label")}
            </legend>

            <div>
              <label className="block text-sm font-medium mb-1.5">
                {t("createPost.step3.privateInfo")}
              </label>
              <textarea
                className="w-full rounded-xl border border-line bg-white p-3 text-sm min-h-[80px]"
                placeholder={t("createPost.step3.privateInfoPlaceholder")}
                {...register("private_identifying_info")}
              />
              <p className="text-xs text-ink/50 mt-1">
                {t("createPost.step3.privateInfoHelp")}
              </p>
            </div>

            {/* Review summary */}
            <div className="rounded-xl bg-slate-50 p-3 space-y-2 text-sm">
              <h3 className="font-semibold">{t("createPost.step3.reviewTitle")}</h3>
              <div className="grid grid-cols-2 gap-x-3 gap-y-1">
                <span className="text-ink/50">{t("createPost.step3.reviewPostType")}</span>
                <span>{formValues.post_type ? t(`createPost.step1.${formValues.post_type}`) : "—"}</span>

                <span className="text-ink/50">{t("createPost.step3.reviewCategory")}</span>
                <span>{formValues.category ? t(`createPost.step1.categories.${formValues.category}`) : "—"}</span>

                <span className="text-ink/50">{t("createPost.step3.reviewDescription")}</span>
                <span>{formValues.description || "—"}</span>

                <span className="text-ink/50">{t("createPost.step3.reviewLocation")}</span>
                <span>{formValues.location_text || "—"}</span>

                <span className="text-ink/50">{t("createPost.step3.reviewTimeStart")}</span>
                <span>{formValues.event_time_start || "—"}</span>

                <span className="text-ink/50">{t("createPost.step3.reviewTimeEnd")}</span>
                <span>{formValues.event_time_end || "—"}</span>

                <span className="text-ink/50">{t("createPost.step3.reviewPrivate")}</span>
                <span>{formValues.private_identifying_info ? "✔" : "—"}</span>
              </div>
            </div>

            {serverError && (
              <p className="text-sm text-red-600">{serverError}</p>
            )}
          </fieldset>
        )}

        {/* Navigation buttons */}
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
