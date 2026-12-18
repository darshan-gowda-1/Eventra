import { test, expect } from "@playwright/test";

test.describe("EVENTRA E2E", () => {
  test("renders discover page and searches upcoming events", async ({
    page,
  }) => {
    await page.goto("/discover");
    await expect(
      page.getByRole("heading", { name: /Eclipse World Tour/i }),
    ).toBeVisible();
    await page.getByRole("button", { name: "Search events" }).click();
    await page.getByPlaceholder("Event or artist").fill("Nocturne");
    await page.getByRole("button", { name: /Explore/i }).click();
    await expect(page).toHaveURL(/\/events\?search=Nocturne/);
    await expect(page.getByText("Nocturne Chamber Ensemble")).toBeVisible();
  });

  test("filters events by category on /events", async ({ page }) => {
    await page.goto("/events");
    await page.getByLabel("Filter by category").selectOption("Workshop");
    await expect(
      page.getByText("Analog Film & Sound Retrospective"),
    ).toBeVisible();
  });

  test("completes demo checkout and displays booking confirmation", async ({
    page,
  }) => {
    await page.goto("/events/curated-evt-101");
    await expect(
      page.getByText("This demo ticket is saved in your browser"),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: /Confirm booking/ }),
    ).toBeDisabled();
    await page.locator(".chair:enabled").first().click();
    await page.getByRole("button", { name: /Confirm booking/i }).click();
    await expect(page.getByText("Your digital ticket is ready")).toBeVisible();
    await expect(page.getByText("CONFIRMED", { exact: true })).toBeVisible();
  });

  test("renders privacy policy and terms of service with real disclosures", async ({
    page,
  }) => {
    await page.goto("/privacy");
    await expect(
      page.getByRole("heading", { name: "Privacy policy" }),
    ).toBeVisible();
    await expect(page.getByText(/darshangowdads647@gmail\.com/i)).toBeVisible();

    await page.goto("/terms");
    await expect(
      page.getByRole("heading", { name: "Terms of service" }),
    ).toBeVisible();
    await expect(page.getByText(/no real financial payment/i)).toBeVisible();
  });

  test("renders custom 404 page for unknown routes", async ({ page }) => {
    await page.goto("/this-route-does-not-exist");
    await expect(page.getByText("404")).toBeVisible();
    await expect(
      page.getByRole("link", { name: /Back to home/i }),
    ).toBeVisible();
  });
});
