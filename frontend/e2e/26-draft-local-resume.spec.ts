import { test, expect } from "@playwright/test";

import { registerAndLogin } from "./support/api";
import { setSessionToken } from "./support/ui";

function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 10000)}@example.edu`;
}

const STORAGE_PREFIX = "campus-lost-found.draft-resume.v1";

async function dumpAllStorage(page: import("@playwright/test").Page) {
  return page.evaluate((prefix) => {
    const localStorageDump: Record<string, string | null> = {};
    const sessionStorageDump: Record<string, string | null> = {};
    for (let i = 0; i < window.localStorage.length; i += 1) {
      const key = window.localStorage.key(i);
      if (key) localStorageDump[key] = window.localStorage.getItem(key);
    }
    for (let i = 0; i < window.sessionStorage.length; i += 1) {
      const key = window.sessionStorage.key(i);
      if (key) sessionStorageDump[key] = window.sessionStorage.getItem(key);
    }
    const draftLocal: Record<string, string | null> = {};
    Object.keys(localStorageDump).forEach((key) => {
      if (key.startsWith(prefix)) draftLocal[key] = localStorageDump[key];
    });
    return { localStorageDump, sessionStorageDump, draftLocal };
  }, STORAGE_PREFIX);
}

function assertForbiddenAbsent(blob: string, forbidden: string[]) {
  for (const value of forbidden) {
    expect(blob, `storage must not contain: ${value}`).not.toContain(value);
  }
}

async function dismissLocalOverlays(page: import("@playwright/test").Page) {
  const reminder = page.getByTestId("draft-resume-reminder");
  if (await reminder.count()) {
    await page.getByTestId("draft-resume-dismiss").click().catch(() => undefined);
  }
  const banner = page.getByTestId("draft-local-resume-banner");
  if (await banner.count()) {
    await page.getByTestId("draft-local-discard").click().catch(() => undefined);
  }
}

/**
 * Select type+category (and optionally free text / times). Free text must never
 * appear in browser storage under final H2.
 */
async function fillDraftBasics(
  page: import("@playwright/test").Page,
  opts?: {
    description?: string;
    location?: string;
    eventStart?: string;
    eventEnd?: string;
    goToStep2?: boolean;
  },
) {
  await page.goto("/create-post");
  await dismissLocalOverlays(page);
  const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
  await expect(step1).toBeVisible();
  // Radios are sr-only inside visible label cards. Playwright check({ force: true })
  // on the clipped input intermittently fails with "did not change its state"
  // under combined-batch load. Click the visible label (user-facing control).
  const lostRadio = step1.getByRole("radio", { name: "Lost item" });
  await expect(lostRadio).toBeAttached();
  if (!(await lostRadio.isChecked())) {
    await step1.locator('label:has(input[value="lost"])').click();
  }
  await expect(lostRadio).toBeChecked();
  await step1.locator("select").selectOption("wallet");

  if (opts?.goToStep2 !== false) {
    await page.getByRole("button", { name: "Next", exact: true }).click();
    const step2 = page.locator("fieldset", { has: page.getByText(/Step 2: Draft details|Step 2: Description/) });
    if (opts?.description !== undefined) {
      await step2.getByPlaceholder("Describe your item...").fill(opts.description);
    }
    if (opts?.location !== undefined) {
      await step2.getByPlaceholder("e.g. Library 1st floor").fill(opts.location);
    }
    if (opts?.eventStart) {
      await step2.locator('input[type="datetime-local"]').first().fill(opts.eventStart);
    }
    if (opts?.eventEnd) {
      const inputs = step2.locator('input[type="datetime-local"]');
      const count = await inputs.count();
      if (count > 1) {
        await inputs.nth(1).fill(opts.eventEnd);
      }
    }
  }
  await page.waitForTimeout(700);
}

test.describe("Stage H2/H3 final fail-closed local draft resume", () => {
  test("type/category/times restore; free text never stored or restored", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-h2-basics"));
    await setSessionToken(page, user.token);

    await fillDraftBasics(page, {
      description: "E2E ordinary brown wallet without identifiers",
      location: "E2E Library west wing",
      eventStart: "2026-06-22T08:00",
      eventEnd: "2026-06-22T12:00",
    });

    // Private proof must never be stored.
    await page.getByRole("button", { name: "Next", exact: true }).click();
    const step3 = page.locator("fieldset", { has: page.getByText("Step 3: Review & submit") });
    await step3
      .getByPlaceholder("Contact info, student ID, full name...")
      .fill("E2E SECRET private 0901111222 student 999");
    await page.waitForTimeout(700);

    const storage = await dumpAllStorage(page);
    const blob = JSON.stringify(storage);
    // Free text must be absent even when ordinary.
    assertForbiddenAbsent(blob, [
      "E2E ordinary brown wallet without identifiers",
      "E2E Library west wing",
      "private_identifying_info",
      "raw_form_json_private",
      "0901111222",
      "E2E SECRET private",
      "preview_token",
    ]);
    expect(blob).not.toMatch(/"access_token"|Bearer /i);
    // Non-free-text basics present (value is a JSON string in localStorage).
    const draftRaw = Object.values(storage.draftLocal)[0];
    expect(draftRaw).toBeTruthy();
    const draftParsed = JSON.parse(draftRaw as string) as {
      fields: { post_type: string; category: string; description: null; location_text: null };
    };
    expect(draftParsed.fields.post_type).toBe("lost");
    expect(draftParsed.fields.category).toBe("wallet");
    expect(draftParsed.fields.description).toBeNull();
    expect(draftParsed.fields.location_text).toBeNull();

    await page.reload();
    await expect(page.getByTestId("draft-local-resume-banner")).toBeVisible({ timeout: 10_000 });
    await expect(page.getByTestId("draft-local-privacy-omit-note")).toBeVisible();
    await page.getByTestId("draft-local-restore").click();

    // Type/category restored; free text empty.
    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await expect(step1.getByRole("radio", { name: "Lost item" })).toBeChecked();
    await expect(step1.locator("select")).toHaveValue("wallet");
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(page.getByPlaceholder("Describe your item...")).toHaveValue("");
    await expect(page.getByPlaceholder("e.g. Library 1st floor")).toHaveValue("");
  });

  test("Vietnamese full name in description never reaches browser storage", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-h2-vn-name"));
    await setSessionToken(page, user.token);
    const name = "Nguyễn Văn An";
    await fillDraftBasics(page, {
      description: `Lost wallet belonging to ${name}`,
      location: "E2E canteen",
    });
    const storage = await dumpAllStorage(page);
    const blob = JSON.stringify(storage);
    assertForbiddenAbsent(blob, [name, "Nguyễn", "Văn An", "Lost wallet belonging"]);
  });

  test("lowercase name in description never reaches browser storage", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-h2-lc-name"));
    await setSessionToken(page, user.token);
    const name = "nguyen van an";
    await fillDraftBasics(page, {
      description: `contact ${name} about the bag`,
      location: "E2E gym",
    });
    const storage = await dumpAllStorage(page);
    assertForbiddenAbsent(JSON.stringify(storage), [name, "nguyen van an", "contact "]);
  });

  test("full name in location_text never reaches browser storage", async ({ page, request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-h2-loc-name"));
    await setSessionToken(page, user.token);
    await fillDraftBasics(page, {
      description: "Brown wallet only",
      location: "Met Nguyễn Văn An near gate",
    });
    const storage = await dumpAllStorage(page);
    assertForbiddenAbsent(JSON.stringify(storage), [
      "Nguyễn Văn An",
      "Met ",
      "Brown wallet only",
    ]);
  });

  test("phone, email, MSSV-like values remain absent from all browser storage", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-h2-ids"));
    await setSessionToken(page, user.token);
    await fillDraftBasics(page, {
      description: "wallet phone 0901234567 email secret.owner@student.edu.vn",
      location: "locker 2251120345",
    });
    const storage = await dumpAllStorage(page);
    assertForbiddenAbsent(JSON.stringify(storage), [
      "0901234567",
      "secret.owner@student.edu.vn",
      "2251120345",
      "wallet phone",
      "locker ",
    ]);
  });

  test("legacy free-text record is scrubbed on load; free text not restored", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-h2-legacy"));
    await setSessionToken(page, user.token);
    await page.goto("/feed");

    await page.evaluate(
      ({ userId, prefix }) => {
        const key = `${prefix}:${userId}`;
        const record = {
          v: 1,
          userId,
          savedAt: new Date().toISOString(),
          revision: "rlegacy-free",
          fields: {
            post_type: "found",
            category: "phone",
            description: "Legacy free text with Nguyễn Văn An and nguyen van an and 0901234567",
            location_text: "Library near 2251120345 and secret.owner@student.edu.vn",
            event_time_start: "2026-06-22T09:00:00",
            event_time_end: "2026-06-22T11:00:00",
          },
        };
        window.localStorage.setItem(key, JSON.stringify(record));
      },
      { userId: user.userId, prefix: STORAGE_PREFIX },
    );

    await page.goto("/create-post");
    // The banner is rendered only after the load effect has scrubbed and
    // rewritten the legacy record, so wait for that privacy boundary first.
    await expect(page.getByTestId("draft-local-resume-banner")).toBeVisible({ timeout: 10_000 });
    const storage = await dumpAllStorage(page);
    const blob = JSON.stringify(storage);
    assertForbiddenAbsent(blob, [
      "Nguyễn Văn An",
      "nguyen van an",
      "0901234567",
      "2251120345",
      "secret.owner@student.edu.vn",
      "Legacy free text",
      "Library near",
    ]);
    // Scrubbed record may still offer type/category resume.
    await page.getByTestId("draft-local-restore").click();
    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await expect(step1.getByRole("radio", { name: "Found item" })).toBeChecked();
    await expect(step1.locator("select")).toHaveValue("phone");
    await page.getByRole("button", { name: "Next", exact: true }).click();
    await expect(page.getByPlaceholder("Describe your item...")).toHaveValue("");
    await expect(page.getByPlaceholder("e.g. Library 1st floor")).toHaveValue("");
  });

  test("discard clears; publish clears; user isolation holds", async ({ page, request }) => {
    const userA = await registerAndLogin(request, uniqueEmail("e2e-h2-isoA"));
    const userB = await registerAndLogin(request, uniqueEmail("e2e-h2-isoB"));
    await setSessionToken(page, userA.token);
    await fillDraftBasics(page, { description: "Should never store free text A" });

    await page.reload();
    await expect(page.getByTestId("draft-local-resume-banner")).toBeVisible({ timeout: 10_000 });
    await page.getByTestId("draft-local-discard").click();
    await expect(page.getByTestId("draft-local-resume-banner")).toHaveCount(0);
    let after = await page.evaluate(
      (prefix) => {
        for (let i = 0; i < window.localStorage.length; i += 1) {
          const key = window.localStorage.key(i);
          if (key && key.startsWith(prefix)) return window.localStorage.getItem(key);
        }
        return null;
      },
      STORAGE_PREFIX,
    );
    expect(after).toBeNull();

    await fillDraftBasics(page, { description: "Publish free text must not linger" });
    await page.getByRole("button", { name: "Next", exact: true }).click();
    const step3 = page.locator("fieldset", { has: page.getByText("Step 3: Review & submit") });
    await Promise.race([
      page.getByTestId("preview-post-cta").click().catch(() => undefined),
      page.getByRole("heading", { name: "Public Post Preview" }).waitFor({ timeout: 15_000 }),
    ]);
    await expect(page.getByRole("heading", { name: "Public Post Preview" })).toBeVisible({
      timeout: 15_000,
    });
    await page
      .getByRole("checkbox", { name: /I confirm that I have reviewed the preview/ })
      .check();
    await page.getByRole("button", { name: "Confirm and Publish", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Post Published!" })).toBeVisible();
    after = await page.evaluate(
      (prefix) => {
        for (let i = 0; i < window.localStorage.length; i += 1) {
          const key = window.localStorage.key(i);
          if (key && key.startsWith(prefix)) return window.localStorage.getItem(key);
        }
        return null;
      },
      STORAGE_PREFIX,
    );
    expect(after).toBeNull();

    // User B isolation: no restore from A.
    await fillDraftBasics(page, { description: "user A only text" });
    await setSessionToken(page, userB.token);
    await page.goto("/create-post");
    await expect(page.getByTestId("draft-local-resume-banner")).toHaveCount(0);
    await page.goto("/feed");
    await expect(page.getByTestId("draft-resume-reminder")).toHaveCount(0);
  });

  test("expired local draft is ignored and cleared", async ({ page, request }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-h2-expired"));
    await setSessionToken(page, user.token);
    await page.goto("/feed");
    await page.evaluate(
      ({ userId, prefix }) => {
        const key = `${prefix}:${userId}`;
        window.localStorage.setItem(
          key,
          JSON.stringify({
            v: 1,
            userId,
            savedAt: new Date(Date.now() - 8 * 24 * 60 * 60 * 1000).toISOString(),
            revision: "rexpired",
            fields: {
              post_type: "lost",
              category: "wallet",
              description: "E2E expired free text must not restore",
              location_text: "E2E expired loc",
              event_time_start: null,
              event_time_end: null,
            },
          }),
        );
      },
      { userId: user.userId, prefix: STORAGE_PREFIX },
    );
    await page.goto("/create-post");
    await expect(page.getByTestId("draft-local-resume-banner")).toHaveCount(0);
    await expect.poll(
      () =>
        page.evaluate(
          ({ userId, prefix }) => window.localStorage.getItem(`${prefix}:${userId}`),
          { userId: user.userId, prefix: STORAGE_PREFIX },
        ),
      { timeout: 5_000 },
    ).toBeNull();
  });

  test("H3 reminder is local-only; free-text copy truthful; dismiss dedupe; resume restores basics only", async ({
    page,
    request,
  }) => {
    const user = await registerAndLogin(request, uniqueEmail("e2e-h3-final"));
    await setSessionToken(page, user.token);
    await fillDraftBasics(page, {
      description: "Free text that must never appear in reminder storage",
      location: "Also free text location",
    });

    await page.goto("/feed");
    await expect(page.getByTestId("draft-resume-reminder")).toBeVisible({ timeout: 10_000 });
    await expect(
      page.getByTestId("draft-resume-reminder").getByText("This reminder is local only."),
    ).toBeVisible();
    await expect(
      page.getByTestId("draft-resume-reminder").getByText(/Free-text description and location are not saved/i),
    ).toBeVisible();
    await expect(page.getByText("Free text that must never appear in reminder storage")).toHaveCount(
      0,
    );

    const storage = await dumpAllStorage(page);
    assertForbiddenAbsent(JSON.stringify(storage), [
      "Free text that must never appear in reminder storage",
      "Also free text location",
    ]);

    await page.getByTestId("draft-resume-dismiss").click();
    await expect(page.getByTestId("draft-resume-reminder")).toHaveCount(0);
    await page.goto("/my-posts");
    await expect(page.getByTestId("draft-resume-reminder")).toHaveCount(0);

    await page.evaluate(() => {
      const keys: string[] = [];
      for (let i = 0; i < window.sessionStorage.length; i += 1) {
        const key = window.sessionStorage.key(i);
        if (key && key.includes("draft-resume") && key.includes("dismissed")) keys.push(key);
      }
      keys.forEach((k) => window.sessionStorage.removeItem(k));
    });
    await page.goto("/feed");
    await expect(page.getByTestId("draft-resume-reminder")).toBeVisible({ timeout: 10_000 });
    await page.getByTestId("draft-resume-resume").click();
    await page.waitForURL("**/create-post**");
    const step1 = page.locator("fieldset", { has: page.getByText("Step 1: Post type") });
    await expect(step1.getByRole("radio", { name: "Lost item" })).toBeChecked({ timeout: 10_000 });
    await expect(step1.locator("select")).toHaveValue("wallet");
  });
});
