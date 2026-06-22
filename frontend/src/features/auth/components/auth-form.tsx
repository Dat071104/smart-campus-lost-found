import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { z } from "zod";

import { useAuth, getAuthMessageKey } from "../auth-context";
import type { LocaleCode } from "../types";

const loginSchema = z.object({
  email: z
    .string({ message: "auth.form.validation.emailRequired" })
    .min(1, "auth.form.validation.emailRequired")
    .email("auth.form.validation.emailInvalid"),
  password: z
    .string({ message: "auth.form.validation.passwordRequired" })
    .min(8, "auth.form.validation.passwordMin")
});

const registerSchema = loginSchema.extend({
  locale: z.enum(["vi", "en"])
});

type LoginValues = z.infer<typeof loginSchema>;
type RegisterValues = z.infer<typeof registerSchema>;

interface AuthFormProps {
  mode: "login" | "register";
}

export function AuthForm({ mode }: AuthFormProps) {
  const { t, i18n } = useTranslation();
  const auth = useAuth();
  const navigate = useNavigate();
  const [errorKey, setErrorKey] = useState<string | null>(null);
  const isRegister = mode === "register";

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting }
  } = useForm<LoginValues | RegisterValues>({
    resolver: zodResolver(isRegister ? registerSchema : loginSchema),
    defaultValues: isRegister
      ? {
          email: "",
          password: "",
          locale: (i18n.resolvedLanguage === "en" ? "en" : "vi") as LocaleCode
        }
      : {
          email: "",
          password: ""
        }
  });

  const onSubmit = async (values: LoginValues | RegisterValues) => {
    setErrorKey(null);

    try {
      if (isRegister) {
        const registerValues = values as RegisterValues;
        await auth.register({
          email: registerValues.email,
          password: registerValues.password,
          locale: registerValues.locale as LocaleCode
        });
        navigate("/profile");
        return;
      }

      const loginValues = values as LoginValues;
      await auth.login(loginValues);
      navigate("/profile");
    } catch (error) {
      setErrorKey(getAuthMessageKey(error, "auth.errors.request_failed"));
    }
  };

  return (
    <form className="space-y-4" onSubmit={handleSubmit(onSubmit)}>
      <div className="space-y-2">
        <label htmlFor={`${mode}-email`} className="block text-sm font-medium">
          {t("auth.form.emailLabel")}
        </label>
        <input
          id={`${mode}-email`}
          type="email"
          {...register("email")}
          className="w-full rounded-2xl border border-line bg-white px-4 py-3 outline-none transition focus:border-accent"
          placeholder={t("auth.form.emailPlaceholder")}
        />
        {errors.email ? <p className="text-sm text-rose-600">{t(errors.email.message ?? "auth.form.validation.emailRequired")}</p> : null}
      </div>

      <div className="space-y-2">
        <label htmlFor={`${mode}-password`} className="block text-sm font-medium">
          {t("auth.form.passwordLabel")}
        </label>
        <input
          id={`${mode}-password`}
          type="password"
          {...register("password")}
          className="w-full rounded-2xl border border-line bg-white px-4 py-3 outline-none transition focus:border-accent"
          placeholder={t("auth.form.passwordPlaceholder")}
        />
        {errors.password ? <p className="text-sm text-rose-600">{t(errors.password.message ?? "auth.form.validation.passwordRequired")}</p> : null}
      </div>

      {isRegister ? (
        <div className="space-y-2">
          <label htmlFor="register-locale" className="block text-sm font-medium">
            {t("auth.form.localeLabel")}
          </label>
          <select
            id="register-locale"
            {...register("locale")}
            className="w-full rounded-2xl border border-line bg-white px-4 py-3 outline-none transition focus:border-accent"
          >
            <option value="vi">{t("language.vi")}</option>
            <option value="en">{t("language.en")}</option>
          </select>
        </div>
      ) : null}

      {errorKey ? <p className="text-sm text-rose-600">{t(errorKey)}</p> : null}

      <button
        type="submit"
        disabled={isSubmitting}
        className="w-full rounded-2xl bg-accent px-4 py-3 text-sm font-semibold text-white disabled:opacity-70"
      >
        {t(isRegister ? "auth.register.submit" : "auth.login.submit")}
      </button>

      <p className="text-sm text-slate-600">
        {t(isRegister ? "auth.register.switchPrompt" : "auth.login.switchPrompt")}{" "}
        <Link className="font-semibold text-accent" to={isRegister ? "/login" : "/register"}>
          {t(isRegister ? "auth.register.switchLink" : "auth.login.switchLink")}
        </Link>
      </p>
    </form>
  );
}
