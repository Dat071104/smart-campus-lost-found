import { useTranslation } from "react-i18next";
import { CreateDraftForm } from "../features/posts/components/create-draft-form";

export function CreatePostPage() {
  const { t } = useTranslation();

  return (
    <section className="space-y-3">
      <p className="text-xs font-semibold uppercase tracking-[0.24em] text-accent">
        {t("createPost.title")}
      </p>
      <div className="rounded-3xl border border-line bg-panel p-4">
        <h2 className="text-lg font-semibold">{t("createPost.title")}</h2>
        <p className="mt-2 mb-4 text-sm text-ink/70">{t("createPost.description")}</p>
        <CreateDraftForm />
      </div>
    </section>
  );
}
