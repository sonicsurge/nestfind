import { expect, test } from "@playwright/test";
import { as, signIn, unique } from "../demo.ts";

test("a new user registers, signs in and signs out", async ({ page, context }) => {
  const email = `${unique("e2e").replace(" ", "-")}@example.com`;
  const password = "Quiet-River-7204";

  await page.goto("/register");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Register" }).click();
  await expect(page).toHaveURL(/\/login/);

  await signIn(page, email, password);
  await expect(page).toHaveURL(/\/dashboard\/seeker/);

  // Scripts on the page must never be able to read the session.
  const session = (await context.cookies()).filter((c) =>
    ["nestfind_access", "nestfind_refresh"].includes(c.name),
  );
  expect(session).toHaveLength(2);
  expect(session.every((c) => c.httpOnly && c.secure && c.sameSite === "Lax")).toBe(true);
  const readable = await page.evaluate(
    () => document.cookie + JSON.stringify({ ...localStorage, ...sessionStorage }),
  );
  expect(readable).not.toContain(session[0].value);

  // Signing out in one tab must also hide private pages in the others.
  const otherTab = await context.newPage();
  await otherTab.goto("/dashboard/seeker/briefs/new");
  await expect(otherTab.getByLabel("Preferred areas")).toBeVisible();

  await page.getByRole("button", { name: "Log out" }).last().click();
  await expect(page).not.toHaveURL(/\/dashboard/);
  await expect(otherTab).not.toHaveURL(/\/dashboard/);
  await expect(otherTab.getByRole("link", { name: "Log in" })).toBeVisible();
  await expect.poll(async () => (await page.request.get("/api/v1/auth/me/")).status()).toBe(401);
  await page.goto("/dashboard/seeker");
  await expect(page).toHaveURL(/\/login/);
});

test("a wrong password is refused without saying what was wrong", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("nobody@example.com");
  await page.getByLabel("Password", { exact: true }).fill("not-the-password");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByText(/invalid email or password/i)).toBeVisible();
  await expect(page).toHaveURL(/\/login/);
});

test("every tab knows who is signed in, and open tabs stay quiet", async ({ browser }) => {
  const first = await as(browser, "SEEKER");
  await first.goto("/dashboard/seeker");
  const second = await first.context().newPage();
  await second.goto("/browse/general");
  await expect(second.getByRole("link", { name: "Dashboard" })).toBeVisible();
  const third = await first.context().newPage();
  await third.goto("/privacy");
  await expect(third.getByRole("link", { name: "Dashboard" })).toBeVisible();

  // Tabs once answered each other without end, with 200 requests a second.
  await third.waitForTimeout(1000);
  let checks = 0;
  first.context().on("request", (request) => {
    if (request.url().includes("/auth/me")) checks += 1;
  });
  await third.waitForTimeout(3000);
  expect(checks).toBeLessThan(5);
});
