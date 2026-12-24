import { expect, test } from "@playwright/test";
import { as } from "../demo.ts";

test("a refused chat picture is explained, and the reason stays", async ({ browser }) => {
  const page = await as(browser, "SEEKER");
  const briefs = await (await page.request.get("/api/v1/seeker/briefs/")).json();
  const withScout = briefs.find((brief: { assigned_scout: unknown }) => brief.assigned_scout);
  await page.goto(`/dashboard/seeker/briefs/${withScout.id}/chat`);

  await page.locator('input[type="file"][accept*="image"]').setInputFiles({
    name: "room.png",
    mimeType: "image/png",
    buffer: Buffer.from("this is not a picture"),
  });
  const reason = page.getByText("Image signature does not match declared media type.", { exact: true });
  await expect(reason).toBeVisible();

  // The page asks for new messages every few seconds. That must not hide it.
  const newMessages = () =>
    page.waitForResponse((answer) => answer.url().includes("/chat/") && answer.request().method() === "GET");
  await newMessages();
  await newMessages();
  await expect(reason).toBeVisible();

  await page.getByPlaceholder("Type a message").fill("Can we meet at ten?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText("Can we meet at ten?").last()).toBeVisible();
  await expect(reason).toBeHidden();
});
