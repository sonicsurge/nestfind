import { execFileSync } from "node:child_process";
import path from "node:path";
import { expect, type Browser, type Page } from "@playwright/test";

export type Role = "ADMIN" | "POSTER" | "SCOUT" | "SEEKER";
export const ROLES: Role[] = ["ADMIN", "POSTER", "SCOUT", "SEEKER"];

const ROOT = path.resolve(import.meta.dirname, "..");
export const PHOTO = path.join(
  ROOT,
  "backend/apps/listings/demo/photos/EGXWIV409M.jpg",
);

/** The demo creates new passwords on each machine; ask the running backend. */
export function demoLogins(): Record<string, string> {
  const file = execFileSync(
    "docker",
    ["compose", "exec", "-T", "backend", "cat", "/var/lib/nestfind/demo-credentials"],
    { cwd: ROOT, encoding: "utf8" },
  );
  return parseLogins(file);
}

/** Read the NAME=value lines of a demo login file. */
export function parseLogins(file: string): Record<string, string> {
  return Object.fromEntries(
    file
      .trim()
      .split("\n")
      .map((line) => [line.slice(0, line.indexOf("=")), line.slice(line.indexOf("=") + 1)]),
  );
}

export const sessionFile = (role: Role) =>
  path.join(import.meta.dirname, ".auth", `${role}.json`);

/** Open a page where this demo account is already signed in. */
export async function as(browser: Browser, role: Role): Promise<Page> {
  const context = await browser.newContext({ storageState: sessionFile(role) });
  return context.newPage();
}

export async function signIn(page: Page, email: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page).toHaveURL(/\/dashboard\//);
}

/** A readable marker that keeps repeated runs apart. */
export const unique = (label: string) => `${label} ${Date.now().toString(36)}`;
