import { test, expect } from "@playwright/test";

import { E2E_ADMIN_EMAIL, E2E_ADMIN_PASSWORD, createAndPublishPost, registerAndLogin, reportPostViaApi } from "./support/api";
import { loginViaUi, setSessionToken } from "./support/ui";

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

test.describe("Report -> admin moderation", () => {
  test("user reports a post via UI", async ({ page, request }) => {
    const owner = await registerAndLogin(request, uniqueEmail("e2e-reported-owner"));
    const reporter = await registerAndLogin(request, uniqueEmail("e2e-reporter"));
    const post = await createAndPublishPost(request, owner.token, {
      description: "E2E fake synthetic post to be reported"
    });

    await setSessionToken(page, reporter.token);
    await page.goto(`/posts/${post.id}`);

    await page.getByRole("button", { name: "Report post" }).click();
    await expect(page.getByRole("heading", { name: "Report Post" })).toBeVisible();
    // Reason label is not htmlFor-associated; select is the only <select> in the modal form.
    await page.locator("form").locator("select").selectOption("spam");
    await page.getByRole("button", { name: "Submit Report", exact: true }).click();

    await expect(page.getByText("Reported successfully.")).toBeVisible();
  });

  test("admin can view the open report queue and hide the reported post", async ({ page, request }) => {
    const owner = await registerAndLogin(request, uniqueEmail("e2e-admin-flow-owner"));
    const reporter = await registerAndLogin(request, uniqueEmail("e2e-admin-flow-reporter"));
    const post = await createAndPublishPost(request, owner.token, {
      description: "E2E fake synthetic post for admin hide flow"
    });
    await reportPostViaApi(request, reporter.token, post.id, "abusive");

    await loginViaUi(page, E2E_ADMIN_EMAIL, E2E_ADMIN_PASSWORD);
    await page.goto("/admin");

    await expect(page.getByText("Admin backend access is available.")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Open reports" })).toBeVisible();

    await expect(page.getByRole("heading", { name: post.title_public }).first()).toBeVisible();

    const alertText = new Promise<string>((resolve) => {
      page.once("dialog", (dialog) => {
        resolve(dialog.message());
        void dialog.accept();
      });
    });
    await page.getByRole("button", { name: "Hide post" }).first().click();
    expect(await alertText).toBe("Post hidden successfully.");
  });

  test("hidden post is excluded from the public feed API", async ({ request }) => {
    const owner = await registerAndLogin(request, uniqueEmail("e2e-hide-exclude-owner"));
    const reporter = await registerAndLogin(request, uniqueEmail("e2e-hide-exclude-reporter"));
    const admin = await registerLoginExistingAdmin(request);

    const post = await createAndPublishPost(request, owner.token, {
      description: "E2E fake synthetic post excluded after hide"
    });
    const report = await reportPostViaApi(request, reporter.token, post.id, "privacy");

    const hideResponse = await request.post(
      `http://localhost:8000/api/v1/admin/reports/${report.id}/hide`,
      { headers: { Authorization: `Bearer ${admin.token}` } }
    );
    expect(hideResponse.ok()).toBeTruthy();

    const detailResponse = await request.get(`http://localhost:8000/api/v1/posts/${post.id}`);
    expect(detailResponse.status()).toBe(404);
  });
});

async function registerLoginExistingAdmin(request: Parameters<typeof registerAndLogin>[0]) {
  const loginResponse = await request.post("http://localhost:8000/api/v1/auth/login", {
    data: { email: E2E_ADMIN_EMAIL, password: E2E_ADMIN_PASSWORD }
  });
  const body = await loginResponse.json();
  return { token: body.access_token as string };
}
