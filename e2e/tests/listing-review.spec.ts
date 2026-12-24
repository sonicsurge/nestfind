import { expect, test } from "@playwright/test";
import { as, PHOTO, unique } from "../demo.ts";

test("a listing becomes public only after staff approve it", async ({ browser, page: visitor }) => {
  const title = unique("Courtyard studio");
  const publicSearch = async () => {
    const answer = await visitor.request.get("/api/v1/listings/?location=Langata&page_size=50");
    return (await answer.json()).results.map((home: { title: string }) => home.title);
  };

  const poster = await as(browser, "POSTER");
  await poster.goto("/dashboard/poster/listings/new");
  await poster.getByLabel("Title").fill(title);
  await poster.getByLabel("Description").fill("Quiet studio with a shared courtyard.");
  await poster.getByLabel("Property type").selectOption({ label: "Studio" });
  await poster.getByLabel("Rent (KSh / month)").fill("21000");
  await poster.getByLabel("Location").fill("Langata, Nairobi");
  await poster.getByLabel("Cover photo (optional)").setInputFiles(PHOTO);
  await poster.getByRole("button", { name: "Save draft" }).click();
  await expect(poster).toHaveURL(/\/listings\/[0-9a-f-]{36}/);
  await poster.getByRole("button", { name: "Submit for review" }).click();
  await expect(poster.getByText("Submitted for admin review.")).toBeVisible();
  expect(await publicSearch()).not.toContain(title);

  const admin = await as(browser, "ADMIN");
  await admin.goto("/dashboard/admin/listings");
  await admin.getByText(title).click();
  await expect(admin.getByRole("heading", { name: title })).toBeVisible();
  for (const box of await admin.getByRole("checkbox").all()) await box.check();
  await admin.getByRole("button", { name: "Approve" }).click();

  await expect.poll(publicSearch).toContain(title);
  await visitor.goto("/browse/general?location=Langata");
  await expect(visitor.getByText(title)).toBeVisible();
});
