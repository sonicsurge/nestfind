import { expect, test } from "@playwright/test";
import { as, unique } from "../demo.ts";

test("a guardian link works without an account until it is revoked", async ({ browser, page: guardian }) => {
  const area = unique("Kikuyu");
  const seeker = await as(browser, "SEEKER");
  await seeker.goto("/dashboard/seeker/briefs/new");
  await seeker.getByLabel("Preferred areas").fill(area);
  await seeker.getByRole("button", { name: "Submit brief" }).click();
  await seeker.getByRole("button", { name: "Create share link" }).click();
  const link = await seeker.getByLabel("Share link").inputValue();

  await guardian.goto(new URL(link).pathname);
  await expect(guardian.getByText("Parent / guardian view")).toBeVisible();
  await expect(guardian.getByText(area)).toBeVisible();
  await expect(guardian.locator("body")).not.toContainText("demo.seeker@nestfind.local");

  await seeker.getByRole("button", { name: "Revoke" }).click();
  await expect(seeker.getByText("Share link revoked.")).toBeVisible();
  await guardian.reload();
  await expect(guardian.getByText(/new share link/i)).toBeVisible();
  await expect(guardian.getByText(area)).toBeHidden();
});
