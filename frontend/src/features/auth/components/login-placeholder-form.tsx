import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { z } from "zod";

const schema = z.object({
  email: z
    .string({ message: "profile.login.form.validation.emailRequired" })
    .min(1, "profile.login.form.validation.emailRequired")
    .email("profile.login.form.validation.emailInvalid")
});

type LoginPlaceholderValues = z.infer<typeof schema>;

export function LoginPlaceholderForm() {
  const { t } = useTranslation();
  const [submittedEmail, setSubmittedEmail] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors }
  } = useForm<LoginPlaceholderValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      email: ""
    }
  });

  const onSubmit = ({ email }: LoginPlaceholderValues) => {
    setSubmittedEmail(email);
  };

  return (
    <form className="space-y-4" onSubmit={handleSubmit(onSubmit)}>
      <div className="space-y-2">
        <label htmlFor="email" className="block text-sm font-medium">
          {t("profile.login.form.emailLabel")}
        </label>
        <input
          id="email"
          type="email"
          {...register("email")}
          className="w-full rounded-2xl border border-line bg-white px-4 py-3 outline-none transition focus:border-accent"
          placeholder={t("profile.login.form.emailPlaceholder")}
        />
        {errors.email ? (
          <p className="text-sm text-rose-600">{t(errors.email.message ?? "profile.login.form.validation.emailRequired")}</p>
        ) : null}
      </div>

      <button
        type="submit"
        className="w-full rounded-2xl bg-accent px-4 py-3 text-sm font-semibold text-white"
      >
        {t("profile.login.form.submit")}
      </button>

      <div className="rounded-3xl border border-dashed border-line bg-surface px-4 py-3 text-sm text-slate-600">
        <p>{t("profile.login.placeholder")}</p>
        {submittedEmail ? <p className="mt-2 font-medium text-ink">{t("profile.login.capturedEmail", { email: submittedEmail })}</p> : null}
      </div>
    </form>
  );
}
