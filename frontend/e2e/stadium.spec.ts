import { test, expect } from "@playwright/test";

for (const width of [390, 1440]) {
  test("stadium checkout at " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await page.goto("/stadium", { waitUntil: "domcontentloaded" });
    const button = (name: string) =>
      page.getByRole("button", { name, exact: true });
    await button("Floor A").click({ timeout: 45000 });
    await expect(button("Row A, seat 3")).toBeDisabled();
    await button("Row B, seat 5").click();
    await expect(button("View from Floor A · B5")).toBeVisible();
    await expect(page.getByText("₹7,999", { exact: true })).toBeVisible();
    await button("Row B, seat 5").click();
    await button("Row C, seat 6").click();
    await button("Confirm booking").click();
    await expect(page.getByText("Floor A · C6")).toBeVisible();
    await page.getByText("View my bookings").click();
    await expect(page.getByText("Floor A · C6")).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBe(width);
  });
}

test("rotate the 3D stadium and look around from an upper seat", async ({
  page,
}) => {
  await page.setViewportSize({ width: 960, height: 740 });
  await page.goto("/stadium", { waitUntil: "domcontentloaded" });
  test.setTimeout(150000);
  const scene = page.getByLabel("3D concert stadium");
  await expect(scene).toBeVisible({ timeout: 45000 });
  await page.getByLabel("Pause show").click();
  const initial = await scene.screenshot();
  await page.getByRole("button", { name: "Rotate right" }).click();
  await expect
    .poll(async () => initial.equals(await scene.screenshot()), {
      timeout: 45000,
    })
    .toBe(false);
  await page.getByRole("button", { name: "Upper East", exact: true }).click();
  await page.getByLabel("Row F, seat 8").click();
  await page.getByRole("button", { name: /View from Upper East/ }).click();
  const view = page.locator('canvas[aria-label="View from your seat"]');
  await expect(view).toBeVisible();
  await page.getByLabel("Pause show").click();
  const front = await view.screenshot();
  await page.getByRole("button", { name: "Look left" }).click();
  await expect
    .poll(async () => front.equals(await view.screenshot()), { timeout: 45000 })
    .toBe(false);
  await page.getByLabel("Close preview").click();
  await expect(page.getByText("₹2,499", { exact: true })).toBeVisible();
});

test("concert motion can pause and respects reduced motion", async ({
  page,
}) => {
  // Capturing multiple WebGL frames with a software renderer can take over a minute.
  test.setTimeout(150_000);
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 960, height: 740 });
  await page.goto("/stadium", { waitUntil: "domcontentloaded" });
  const canvas = page.getByLabel("3D concert stadium");
  const play = page.getByRole("button", { name: "Play show" });
  await expect(play).toBeVisible({ timeout: 45000 });
  await page.waitForLoadState("load");
  await play.click();
  const still = await canvas.screenshot();
  await expect
    .poll(async () => still.equals(await canvas.screenshot()), {
      timeout: 45000,
    })
    .toBe(false);
  await page.getByRole("button", { name: "Pause show" }).click();
  const frozen = await canvas.screenshot();
  await page.waitForTimeout(350);
  expect(frozen.equals(await canvas.screenshot())).toBe(true);
  await page.getByRole("button", { name: "Floor A", exact: true }).click();
  await page.getByLabel("Row B, seat 5").click();
  await page.getByRole("button", { name: /View from Floor A/ }).click();
  await expect(play).toBeVisible();
});
