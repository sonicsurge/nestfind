import { expect, test } from "@playwright/test";

test("a visitor filters homes and opens one without seeing private details", async ({ page }) => {
  await page.goto("/browse/general");
  const cards = page.locator("li[data-listing-id]");
  await expect(cards.first()).toBeVisible();
  const before = await cards.count();

  await page.getByLabel("Budget max (KSh)").fill("40000");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect.poll(() => cards.count()).toBeLessThan(before);
  for (const text of await cards.allInnerTexts()) {
    const rent = Number(text.match(/KSh ([\d,]+)\s*\/ mo/)?.[1].replace(",", ""));
    expect(rent).toBeLessThanOrEqual(40000);
  }

  await cards.filter({ hasText: "One-bedroom with polished floors" }).getByRole("link").click();
  await expect(page).toHaveURL(/\/listings\//);
  await expect(page.getByRole("heading", { name: "About this place" })).toBeVisible();
  await expect(page.getByText(/Approximate location/)).toBeVisible();
  await expect(page.locator("body")).not.toContainText(/\+254|caretaker/i);

  const id = page.url().match(/listings\/([0-9a-f-]{36})/)?.[1];
  const contact = await page.request.get(`/api/v1/listings/${id}/contact/`);
  expect(contact.status()).toBe(401);
});

test("the map shows every price, on a phone too", async ({ page, isMobile }) => {
  await page.goto("/browse/general");
  if (isMobile) await page.getByRole("button", { name: "Map", exact: true }).click();
  const map = page.locator(".leaflet-container");
  await map.scrollIntoViewIfNeeded();
  await expect(page.locator(".nestfind-price-pin").first()).toBeVisible();
  await expect
    .poll(() =>
      map.evaluate((node) => {
        const frame = node.getBoundingClientRect();
        return [...node.querySelectorAll(".nestfind-price-pin__label")].filter((pin) => {
          const box = pin.getBoundingClientRect();
          const middle = [box.left + box.width / 2, box.top + box.height / 2];
          return (
            middle[0] < frame.left || middle[0] > frame.right ||
            middle[1] < frame.top || middle[1] > frame.bottom
          );
        }).length;
      }),
    )
    .toBe(0);
});

test("the photo gallery shows every photo", async ({ page }) => {
  const list = await page.request.get("/api/v1/listings/?mode=general&page_size=50");
  const homes: { id: string; photos: unknown[] }[] = (await list.json()).results;
  const home = homes.reduce((a, b) => (b.photos.length > a.photos.length ? b : a));

  await page.goto(`/listings/${home.id}`);
  await page.getByRole("button", { name: "Show all photos" }).click();
  const gallery = page.getByRole("dialog", { name: "All photos" });
  await expect(gallery.locator("img")).toHaveCount(home.photos.length);
  await page.keyboard.press("Escape");
  await expect(gallery).toBeHidden();
});
