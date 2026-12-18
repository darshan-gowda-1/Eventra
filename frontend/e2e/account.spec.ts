import { expect, test } from "@playwright/test";
// Use the project's deterministic FastAPI harness, never a public deployment.
test("customer signs in, reserves, reloads and cancels through the API", async ({
  page,
}) => {
  test.skip(
    process.env.EVENTRA_HARNESS !== "1",
    "Requires backend/tests/e2e_server.py",
  );
  await page.goto("/login");
  await page.getByLabel("Email").fill("customer@eventra.dev");
  await page.getByLabel("Password").fill("CustomerPass!2026");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("link", { name: /Cloud Architecture Summit/ }).click();
  await expect(
    page.getByRole("button", { name: /Confirm booking/ }),
  ).toBeDisabled();
  await page.locator(".chair:enabled").first().click();
  await page.getByRole("button", { name: /Confirm booking/ }).click();
  await page.getByText("View my bookings").click();
  await page.reload();
  await expect(page.getByText("Cloud Architecture Summit")).toBeVisible();
  await expect(page.getByText("D1", { exact: true })).toBeVisible();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Cancel booking" }).first().click();
  await expect(
    page.getByText("CANCELLED", { exact: true }).first(),
  ).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("link", { name: "Sign in", exact: true }).first(),
  ).toBeVisible();
});
test("admin checks analytics and adds seats through the API", async ({
  page,
}) => {
  test.skip(
    process.env.EVENTRA_HARNESS !== "1",
    "Requires a disposable local API",
  );
  await page.goto("/login");
  await page.getByLabel("Email").fill("admin@eventra.dev");
  await page.getByLabel("Password").fill("AdminPass!2026");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  const analytics = page.waitForResponse((r) =>
    r.url().endsWith("/api/admin/analytics"),
  );
  await page.getByRole("link", { name: "Studio", exact: true }).click();
  expect((await analytics).ok()).toBe(true);
  await page.getByRole("link", { name: "Manage events" }).click();
  const row = page
    .getByRole("row")
    .filter({ hasText: "Midnight Acoustic Jazz" });
  const initial = await row.getByText(/\d+ \/ \d+/).innerText();
  const [available, capacity] = initial.split(" / ").map(Number);
  await row.getByText("+10 seats").click();
  await expect(
    row.getByText(available + 10 + " / " + (capacity + 10)),
  ).toBeVisible();
});
