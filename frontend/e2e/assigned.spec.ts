import { test, expect } from "@playwright/test";
test("last chair is assigned once, then cancellation reopens it", async ({
  page,
}) => {
  const path = "/events/curated-founders";
  await page.goto(path);
  const button = page.getByRole("button", { name: /Confirm booking/ });
  await expect(button).toBeDisabled();
  const free = page.locator(".chair:enabled");
  await expect(free).toHaveCount(1);
  await free.click();
  await button.click();
  await page.getByText("View my bookings").click();
  await expect(page.getByText(/A10/)).toBeVisible();
  await page.goto(path);
  await expect(page.locator(".chair:disabled")).toHaveCount(10);
  await page.goto("/bookings");
  await page.getByRole("button", { name: "Cancel booking" }).click();
  await expect(page.getByText("CANCELLED", { exact: true })).toBeVisible();
  await page.goto(path);
  await expect(free).toHaveCount(1);
});
for (const width of [360, 1440]) {
  test("each chair receives its own hit at " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/events/curated-evt-204");
    await expect(page.locator(".chair")).toHaveCount(80);
    const misses = () =>
      page.locator(".chair").evaluateAll((chairs) =>
        chairs
          .filter((c) => {
            const rect = c.getBoundingClientRect();
            return (
              document.elementFromPoint(
                rect.x + rect.width / 2,
                rect.y + rect.height / 2,
              ) !== c
            );
          })
          .map((c) => c.getAttribute("aria-label")),
      );
    await expect.poll(misses).toEqual([]);
    await page.getByLabel("Rotate right").click();
    await page
      .locator(".auditorium")
      .evaluate(async (el) =>
        Promise.all(el.getAnimations().map((a) => a.finished)),
      );
    await expect.poll(misses).toEqual([]);
    await page.getByLabel("Row D, seat 5", { exact: true }).click();
    await expect(
      page.getByRole("button", { name: "View from D5" }),
    ).toBeVisible();
  });
}
