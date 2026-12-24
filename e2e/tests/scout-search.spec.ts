import { expect, test } from "@playwright/test";
import { as, unique } from "../demo.ts";

test("no fee can be recorded before a viewing that both sides confirm", async ({ browser }) => {
  test.slow();
  const area = unique("Embakasi");

  const seeker = await as(browser, "SEEKER");
  await seeker.goto("/dashboard/seeker/briefs/new");
  await seeker.getByLabel("Budget min (KSh)").fill("20000");
  await seeker.getByLabel("Budget max (KSh)").fill("30000");
  await seeker.getByLabel("Preferred areas").fill(area);
  await seeker.getByRole("button", { name: "Submit brief" }).click();
  await expect(seeker.getByRole("heading", { name: area })).toBeVisible();
  const briefUrl = seeker.url();

  const admin = await as(browser, "ADMIN");
  await admin.goto("/dashboard/admin");
  const brief = admin.getByRole("listitem").filter({ hasText: area });
  await brief.getByRole("button", { name: "Assign scout" }).click();
  await expect(admin.getByText("Scout assigned.")).toBeVisible();

  const payFee = async () => {
    await brief.getByLabel(/Financial-change reason/).fill("Paid in cash at the office.");
    await brief.getByRole("button", { name: "Mark fee paid" }).click();
  };
  await payFee();
  await expect(admin.getByText(/completed.*viewing/i).last()).toBeVisible();
  await expect(brief.getByRole("button", { name: "Mark fee paid" })).toBeVisible();

  const scout = await as(browser, "SCOUT");
  await scout.goto("/dashboard/scout");
  await scout.getByRole("button", { name: new RegExp(area) }).click();
  await scout.getByRole("combobox", { name: "Stage", exact: true }).selectOption("viewings");
  await scout.getByLabel(/Private notes/).fill("One flat matches the budget.");
  await scout.getByRole("button", { name: "Save update" }).click();
  const homes = await scout.request.get("/api/v1/listings/?mode=general&page_size=1");
  await scout.getByLabel("Published listing ID").fill((await homes.json()).results[0].id);
  await scout.getByLabel("Scheduled for").fill("2030-01-15T10:00");
  await scout.getByRole("button", { name: "Schedule viewing" }).click();
  await scout.getByRole("textbox", { name: /Attendance evidence/ }).fill("Met the client at the main gate.");
  await scout.getByRole("button", { name: "Record attendance" }).click();

  await seeker.goto(briefUrl);
  await expect(async () => {
    await seeker.getByRole("button", { name: "Refresh" }).click();
    await expect(
      seeker.getByRole("button", { name: "Confirm accompanied viewing" }),
    ).toBeVisible({ timeout: 2000 });
  }).toPass();
  await seeker.getByRole("button", { name: "Confirm accompanied viewing" }).click();
  await expect(seeker.getByText(/^completed/i)).toBeVisible();

  await admin.reload();
  await payFee();
  await expect(brief.getByRole("button", { name: "Clear fee paid" })).toBeVisible();
});
