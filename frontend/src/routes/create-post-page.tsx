import { useTranslation } from "react-i18next";
import { CreateDraftForm } from "../features/posts/components/create-draft-form";

export function CreatePostPage() {
  const { t } = useTranslation();

  return (
    <section className="ui-page">
      <div className="ui-card">
        <p className="ui-kicker">{t("createPost.title")}</p>
        <h2 className="ui-title mt-2">{t("createPost.title")}</h2>
        <p className="ui-subtitle mt-2">{t("createPost.description")}</p>
      </div>
      <div className="ui-card">
        <CreateDraftForm />
      </div>
    </section>
  );
}
