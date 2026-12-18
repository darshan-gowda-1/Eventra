import { expect, test } from "@playwright/test";
for (const width of [360, 1440]) {
  test(
    "feature carousel, saved events, guest ticket wallet at " + width,
    async ({ page }) => {
      await page.setViewportSize({ width, height: 844 });
      await page.goto("/");
      await expect(
        page.getByRole("heading", { name: /Eclipse World Tour/i }),
      ).toBeVisible({ timeout: 15000 });
      await page.getByRole("button", { name: "Next feature" }).click();
      await expect(page.getByRole("heading", { level: 1 })).not.toContainText(
        "Eclipse",
      );
      await page.getByRole("button", { name: "Previous feature" }).click();
      await page
        .getByRole("button", {
          name: "Save Nocturne Chamber Ensemble",
          exact: true,
        })
        .click();
      await page.goto("/saved");
      await page
        .getByRole("link", { name: /Nocturne Chamber Ensemble/ })
        .click();

      await expect(
        page.getByRole("button", { name: /Confirm booking/ }),
      ).toBeDisabled();
      await page.locator(".chair:enabled").first().click();
      await page.locator(".chair:enabled").nth(1).click();
      await page.getByRole("button", { name: /Confirm booking/ }).click();
      await page.getByText("View my bookings").click();
      await expect(page.getByText("Nocturne Chamber Ensemble")).toBeVisible();
      await expect(page.getByText("$130.00")).toBeVisible();
      await page.getByRole("button", { name: "Cancel booking" }).click();
      await expect(page.getByText("CANCELLED", { exact: true })).toBeVisible();
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBe(width);
    },
  );
}
test("preview offers a guided flight and a return to section selection", async ({
  page,
}) => {
  await page.goto("/");
  await page
    .getByRole("link", { name: /3D preview/i })
    .click({ timeout: 15000 });
  await expect(
    page.getByRole("button", { name: "Choose section" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Choose section" }).click();
  await expect(
    page.getByRole("button", { name: "Floor A", exact: true }),
  ).toBeVisible();
});
