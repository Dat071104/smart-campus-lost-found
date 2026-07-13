import type { Page } from "@playwright/test";

/** Logs in via the real UI login form (auth smoke path). */
export async function loginViaUi(page: Page, email: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("Campus email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Login", exact: true }).click();
  await page.waitForURL("**/profile");
}

/** Seeds localStorage with an existing token so a spec can start authenticated without UI login. */
export async function setSessionToken(page: Page, token: string) {
  await page.addInitScript((t) => {
    window.localStorage.setItem("campus-lost-found.token", t as string);
  }, token);
}
