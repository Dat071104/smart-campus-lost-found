import { test, expect } from "@playwright/test";

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

test.describe("Auth smoke", () => {
  test("register creates a session and lands on profile", async ({ page }) => {
    const email = uniqueEmail("e2e-register");

    await page.goto("/register");
    await page.getByLabel("Campus email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill("Password123!");
    await page.getByRole("button", { name: "Register", exact: true }).click();

    await page.waitForURL("**/profile");
    await expect(page.getByText(email)).toBeVisible();
  });

  test("login with correct credentials succeeds", async ({ page }) => {
    const email = uniqueEmail("e2e-login");

    await page.goto("/register");
    await page.getByLabel("Campus email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill("Password123!");
    await page.getByRole("button", { name: "Register", exact: true }).click();
    await page.waitForURL("**/profile");

    await page.evaluate(() => window.localStorage.removeItem("campus-lost-found.token"));
    await page.goto("/login");
    await page.getByLabel("Campus email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill("Password123!");
    await page.getByRole("button", { name: "Login", exact: true }).click();

    await page.waitForURL("**/profile");
    await expect(page.getByText(email)).toBeVisible();
  });

  test("password visibility toggle preserves the entered password", async ({ page }) => {
    await page.goto("/login");
    const password = page.getByLabel("Password", { exact: true });
    await password.fill("Password123!");

    await expect(password).toHaveAttribute("type", "password");
    await page.getByRole("button", { name: "Show password" }).click();
    await expect(password).toHaveAttribute("type", "text");
    await expect(password).toHaveValue("Password123!");

    await page.getByRole("button", { name: "Hide password" }).click();
    await expect(password).toHaveAttribute("type", "password");
  });

  test("login with wrong password shows an error and does not authenticate", async ({ page }) => {
    const email = uniqueEmail("e2e-badlogin");

    await page.goto("/register");
    await page.getByLabel("Campus email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill("Password123!");
    await page.getByRole("button", { name: "Register", exact: true }).click();
    await page.waitForURL("**/profile");
    await page.evaluate(() => window.localStorage.removeItem("campus-lost-found.token"));

    await page.goto("/login");
    await page.getByLabel("Campus email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill("WrongPassword123!");
    await page.getByRole("button", { name: "Login", exact: true }).click();

    await expect(page.getByText("Email or password is not correct.")).toBeVisible();
    await expect(page).toHaveURL(/\/login$/);
  });
});
