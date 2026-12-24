/**
 * Take a fresh picture of every page, as every role, and write the gallery.
 *
 *   npm run screenshots -- --vm       the rehearsal VM (deploy/qemu/staging.sh start)
 *   npm run screenshots -- --docker   the Docker demo, for trying out changes
 *
 * Add --only name,name to retake some of them, and --out folder to keep the
 * published pictures as they are. --tour only cuts the README's four views from
 * the pictures that are there. The script reads pages and opens dialogs. It
 * submits nothing except the sign-in forms.
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { homedir } from "node:os";
import path from "node:path";
import { parseArgs } from "node:util";
import { chromium, type Browser, type Page } from "@playwright/test";
import { demoLogins, parseLogins } from "./demo.ts";

const ROOT = path.resolve(import.meta.dirname, "..");
// Next.js already brings this image library, so the tests need no copy.
const sharp = createRequire(path.join(ROOT, "frontend/package.json"))("sharp");

type Who = "VISITOR" | "SEEKER" | "STUDENT" | "POSTER" | "PENDING" | "SCOUT" | "ADMIN";
type Shot = {
  name: string;
  caption: string;
  /** An address, or steps that end on the right page. */
  open: string | ((page: Page) => Promise<void>);
  phone?: boolean;
  /** Keep the size of a normal window instead of showing the whole page. */
  window?: boolean;
  /** Start with this window height, so that a map is centred for it. */
  height?: number;
  /** HTTP errors that belong to this picture, such as a missing page. */
  expect?: number[];
};

const { values: options } = parseArgs({
  options: {
    vm: { type: "boolean" },
    docker: { type: "boolean" },
    tour: { type: "boolean" },
    only: { type: "string" },
    out: { type: "string" },
  },
});
const OUT = path.resolve(options.out ?? path.join(ROOT, "docs/screenshots"));

/** The README shows a closer view of these pages. The number is the first row to show. */
const TOUR = { listing: 146, "seeker-brief": 137, "scout-search": 545, "admin-listings": 70 };
async function cutTour() {
  mkdirSync(path.join(OUT, "tour"), { recursive: true });
  for (const [name, top] of Object.entries(TOUR)) {
    const source = path.join(OUT, `${name}.webp`);
    if (!existsSync(source)) continue;
    await sharp(source)
      .extract({ left: 140, top, width: 1160, height: 760 })
      .webp({ quality: 90 })
      .toFile(path.join(OUT, "tour", `${name}.webp`));
  }
}
if (options.tour) {
  await cutTour();
  process.exit(0);
}
if (options.vm === options.docker) {
  console.error("Choose one: --vm or --docker.");
  process.exit(2);
}

const settings = path.join(homedir(), ".config/nestfind");
if (options.vm && !existsSync(path.join(settings, "staging-url"))) {
  console.error("The rehearsal VM is not running. Start it with: deploy/qemu/staging.sh start");
  process.exit(2);
}
const BASE = options.vm
  ? readFileSync(path.join(settings, "staging-url"), "utf8").trim()
  : (process.env.NESTFIND_URL ?? "http://localhost:3000");
const logins = options.vm
  ? parseLogins(readFileSync(path.join(settings, "demo-credentials"), "utf8"))
  : demoLogins();
const only = options.only?.split(",");

/** How long a page may take. The rehearsal VM is reached through a slow tunnel. */
const PATIENCE = 60_000;
const HERO = "Modern one-bedroom, leafy living room";
const NOWHERE = "00000000-0000-4000-8000-000000000000";

async function api(page: Page, address: string): Promise<any[]> {
  const response = await page.request.get(`${BASE}/api/v1/${address}`);
  if (!response.ok()) throw new Error(`${address} answered ${response.status()}`);
  const data = await response.json();
  return data.results ?? data;
}
const listing = async (page: Page, title: string) =>
  `/listings/${(await api(page, "listings/?mode=general")).find((row) => row.title === title).id}`;
/** Scroll past the filters, once the homes are there. */
const toResults = async (page: Page) => {
  await page.locator('a[href^="/listings/"]').first().waitFor({ state: "attached" });
  await page.getByRole("heading", { name: /^Results/ }).evaluate((node) => {
    node.scrollIntoView();
    window.scrollBy(0, -20);
  });
};
const button = (page: Page, name: string | RegExp) =>
  page.getByRole("button", { name }).filter({ visible: true }).first();
const firstBrief = async (page: Page, address = "seeker/briefs/") =>
  (await api(page, address))[0].id;
const ownListing = async (page: Page, status: string) =>
  `/dashboard/poster/listings/${(await api(page, "poster/listings/")).find((row) => row.status === status).id}`;

const SHOTS: Record<Who, { title: string; shots: Shot[] }> = {
  VISITOR: {
    title: "Visitors, without an account",
    shots: [
      { name: "home", caption: "Home page", open: "/" },
      { name: "browse-homes", caption: "Homes for everyone, with an approximate map", window: true, open: async (page) => { await page.goto("/browse/general"); await toResults(page); } },
      { name: "browse-student", caption: "Student housing, with the distance to the campus", window: true, open: async (page) => { const campus = (await api(page, "universities/")).find((row) => row.name === "Kenyatta University"); await page.goto(`/browse/student?university_id=${campus.id}`); await toResults(page); } },
      { name: "browse-filtered", caption: "Filtered by rent and furniture", height: 1300, open: "/browse/general?budget_max=40000&furnished=true" },
      { name: "browse-no-results", caption: "A search with no results", open: "/browse/general?budget_max=100" },
      { name: "listing", caption: "A home, without the poster's contact details", open: async (page) => { await page.goto(await listing(page, HERO)); } },
      { name: "listing-photos", caption: "All photos of a home", window: true, open: async (page) => { await page.goto(await listing(page, HERO)); await button(page, "Show all photos").click(); } },
      { name: "listing-scout-sign-up", caption: "Asking for a scout leads to an account", window: true, open: async (page) => { await page.goto(await listing(page, HERO)); await button(page, "Request a scout").click(); } },
      { name: "listing-not-found", caption: "A home that is no longer available", window: true, open: `/listings/${NOWHERE}`, expect: [404] },
      { name: "sign-up", caption: "Sign up as a seeker, student or landlord", open: "/register" },
      { name: "sign-in", caption: "Sign in", window: true, open: "/login" },
      { name: "sign-in-error", caption: "A failed sign-in does not say whether the account exists", window: true, expect: [400, 401], open: async (page) => { await page.goto("/login"); await page.getByLabel("Email").fill("nobody@nestfind.local"); await page.getByLabel("Password", { exact: true }).fill("not-a-real-password"); await button(page, "Log in").click(); await page.waitForTimeout(1500); } },
      { name: "password-reset", caption: "Ask for a password reset", window: true, open: "/password-reset" },
      { name: "password-new", caption: "Choose a new password", window: true, open: "/password-reset/confirm?uid=demo&token=demo" },
      { name: "guardian", caption: "A parent follows the search through a private link", open: new URL(logins.NESTFIND_DEMO_GUARDIAN_LINK).pathname },
      { name: "guardian-ended", caption: "The same link after it was revoked", window: true, open: "/brief-share/this-link-was-revoked", expect: [404] },
      { name: "privacy", caption: "Privacy page", open: "/privacy" },
      { name: "terms", caption: "Terms", open: "/terms" },
      { name: "verification-disclaimer", caption: "What the verified badge means", open: "/verification-disclaimer" },
      { name: "phone-home", caption: "Home page", phone: true, open: "/" },
      { name: "phone-browse", caption: "List of homes", phone: true, open: async (page) => { await page.goto("/browse/general"); await toResults(page); } },
      { name: "phone-map", caption: "Map of homes", phone: true, open: async (page) => { await page.goto("/browse/general"); await button(page, "Map").click(); await toResults(page); } },
      { name: "phone-listing", caption: "A home", phone: true, open: async (page) => { await page.goto(await listing(page, HERO)); } },
    ],
  },
  SEEKER: {
    title: "Seekers",
    shots: [
      { name: "seeker-dashboard", caption: "The seeker's searches", open: "/dashboard/seeker" },
      { name: "seeker-new-brief", caption: "Tell a scout what you need", open: "/dashboard/seeker/briefs/new" },
      { name: "seeker-brief", caption: "A search in progress: stages, viewings and scout notes", open: async (page) => { await page.goto(`/dashboard/seeker/briefs/${await firstBrief(page)}`); } },
      { name: "seeker-chat", caption: "Chat with the scout", open: async (page) => { await page.goto(`/dashboard/seeker/briefs/${await firstBrief(page)}/chat`); } },
      { name: "seeker-chat-location", caption: "Share a meeting point", window: true, open: async (page) => { await page.goto(`/dashboard/seeker/briefs/${await firstBrief(page)}/chat`); await button(page, "Location").click(); } },
      { name: "seeker-contact", caption: "Before a booked viewing, this seeker can see the contact details", open: async (page) => { await page.goto(await listing(page, HERO)); await page.getByText("Viewing contact").waitFor(); } },
      { name: "seeker-report", caption: "Report a listing", window: true, open: async (page) => { await page.goto(await listing(page, HERO)); await button(page, "Report listing").click(); } },
      { name: "phone-seeker-brief", caption: "A search in progress", phone: true, open: async (page) => { await page.goto(`/dashboard/seeker/briefs/${await firstBrief(page)}`); } },
      { name: "phone-seeker-chat", caption: "Chat with the scout", phone: true, open: async (page) => { await page.goto(`/dashboard/seeker/briefs/${await firstBrief(page)}/chat`); } },
    ],
  },
  STUDENT: {
    title: "Students",
    shots: [
      { name: "student-dashboard", caption: "The student's searches", open: "/dashboard/student" },
      { name: "student-new-brief", caption: "Ask for help near a campus", open: "/dashboard/student/briefs/new" },
      { name: "student-brief", caption: "A new search, waiting for a scout", open: async (page) => { await page.goto(`/dashboard/student/briefs/${await firstBrief(page)}`); } },
      { name: "student-chat", caption: "Chat opens when a scout is assigned", window: true, expect: [400, 403, 404, 409], open: async (page) => { await page.goto(`/dashboard/student/briefs/${await firstBrief(page)}/chat`); } },
    ],
  },
  POSTER: {
    title: "Landlords and agents",
    shots: [
      { name: "poster-dashboard", caption: "The landlord's start page", open: "/dashboard/poster" },
      { name: "poster-listings", caption: "All homes, with their review status", open: "/dashboard/poster/listings" },
      { name: "poster-new-listing", caption: "Add a home", open: "/dashboard/poster/listings/new" },
      { name: "poster-listing", caption: "A published home: editing takes it offline until staff check it again", open: async (page) => { await page.goto(await ownListing(page, "published")); } },
      { name: "poster-listing-rejected", caption: "A rejected home, with the reason", open: async (page) => { await page.goto(await ownListing(page, "rejected")); } },
      { name: "poster-verified", caption: "A verified landlord", open: "/dashboard/poster/verification" },
    ],
  },
  PENDING: {
    title: "A landlord who is not verified yet",
    shots: [
      { name: "unverified-dashboard", caption: "Start page before verification", open: "/dashboard/poster" },
      { name: "unverified-documents", caption: "Documents sent, waiting for staff", open: "/dashboard/poster/verification" },
    ],
  },
  SCOUT: {
    title: "Scouts",
    shots: [
      { name: "scout-dashboard", caption: "One search at every stage", open: "/dashboard/scout" },
      { name: "scout-search", caption: "The active search: viewings, notes and the next stage", open: async (page) => { await page.goto("/dashboard/scout"); await page.getByText("South C, Ngong Road").first().click(); } },
      { name: "scout-chat", caption: "Chat with the client", open: async (page) => { await page.goto(`/dashboard/scout/briefs/${(await api(page, "scout/briefs/")).find((row) => row.preferred_areas.includes("Ngong Road")).id}/chat`); } },
      { name: "phone-scout", caption: "Scout dashboard", phone: true, open: async (page) => { await page.goto("/dashboard/scout"); await page.getByRole("heading", { name: "Assigned briefs" }).evaluate((node) => node.scrollIntoView()); } },
    ],
  },
  ADMIN: {
    title: "Staff",
    shots: [
      { name: "admin-briefs", caption: "Assign scouts and record fees", open: "/dashboard/admin" },
      { name: "admin-listings", caption: "Homes and property types waiting for review", open: "/dashboard/admin/listings" },
      { name: "admin-listing-review", caption: "Review a home before it goes public", open: async (page) => { await page.goto(`/dashboard/admin/listings/${(await api(page, "admin/listings/pending/")).find((row) => row.title.startsWith("Top-floor")).id}`); } },
      { name: "admin-disclosures", caption: "Share contact details with one person, for one viewing", open: "/dashboard/admin/disclosures" },
      { name: "admin-reports", caption: "Reports from users", open: "/dashboard/admin/reports" },
      { name: "admin-verification", caption: "Landlords waiting for an ID check", open: "/dashboard/admin/verification" },
      { name: "admin-verification-review", caption: "Check the documents. Every download is recorded", open: async (page) => { await page.goto(`/dashboard/admin/verification/${(await api(page, "admin/verification/pending/")).at(-1).id}`); } },
      { name: "admin-security", caption: "Help an owner whose account is under attack", open: "/dashboard/admin/security" },
      { name: "admin-add-utility", caption: "Staff add search options without a new release", window: true, open: async (page) => { await page.goto("/browse/general"); await button(page, "Add utility").click(); } },
      { name: "admin-edit-text", caption: "Staff correct page text in place", window: true, open: async (page) => { await page.goto("/privacy"); await page.getByRole("button", { name: "Edit text" }).first().click(); } },
    ],
  },
};

const problems: string[] = [];

/** Wait for data, fonts, photos and map images. */
async function settle(page: Page) {
  await page.waitForLoadState("networkidle", { timeout: 12_000 }).catch(() => {});
  await page.waitForFunction(
    () =>
      document.fonts.status === "loaded" &&
      [...document.images].every((image) => image.complete || image.loading === "lazy") &&
      !/Loading|Searching…/.test(document.body.innerText),
    undefined,
    { timeout: PATIENCE },
  );
  await page.waitForTimeout(400);
}

/**
 * The map on a listing page is a frame from OpenStreetMap that draws on a
 * canvas. An empty map makes a small picture, a drawn one is far larger.
 */
async function waitForEmbeddedMap(page: Page) {
  const map = page.getByTitle("Listing location map");
  if ((await map.count()) === 0) return;
  for (let attempt = 0; (await map.screenshot()).length < 60_000; attempt += 1) {
    if (attempt === 25) throw new Error("the embedded map stayed empty");
    await page.waitForTimeout(800);
  }
  // The map fades in.
  await page.waitForTimeout(1500);
}

/** Make the window tall enough for the page or its scrolling panel. */
async function grow(page: Page, width: number, height: number, limit: number) {
  for (let round = 0; round < 3; round += 1) {
    const missing = await page.evaluate(() =>
      Math.max(
        document.documentElement.scrollHeight - innerHeight,
        ...[...document.querySelectorAll("*")]
          .filter((node) => /auto|scroll/.test(getComputedStyle(node).overflowY) && node.tagName !== "TEXTAREA")
          .map((node) => node.scrollHeight - node.clientHeight),
      ),
    );
    if (missing <= 0 || height >= limit) return;
    height = Math.min(height + missing, limit);
    await page.setViewportSize({ width, height });
    await settle(page);
  }
}

async function take(browser: Browser, state: object | undefined, who: Who, shot: Shot) {
  const [width, height, limit] = shot.phone
    ? [390, 844, 844]
    : [1440, shot.height ?? 900, shot.height ?? (shot.window ? 900 : 1700)];
  const context = await browser.newContext({
    baseURL: BASE,
    storageState: state as never,
    viewport: { width, height },
    deviceScaleFactor: shot.phone ? 2 : 1,
    isMobile: shot.phone,
    hasTouch: shot.phone,
    reducedMotion: "reduce",
    locale: "en-GB",
    timezoneId: "Africa/Nairobi",
  });
  await context.addInitScript(() => localStorage.setItem("nestfind_cookie_consent", "rejected"));
  context.setDefaultTimeout(PATIENCE);
  const page = await context.newPage();
  const found: string[] = [];
  const note = (text: string) => found.push(`${shot.name}: ${text}`);
  page.on("pageerror", (error) => note(error.message.slice(0, 160)));
  page.on("response", (response) => {
    const { pathname, host } = new URL(response.url());
    const signedOut = who === "VISITOR" && pathname.startsWith("/api/v1/auth/") && response.status() === 401;
    if (host === new URL(BASE).host && response.status() >= 400 && !signedOut && !shot.expect?.includes(response.status()))
      note(`${pathname.split("/").slice(0, 6).join("/")} answered ${response.status()}`);
  });
  try {
    if (typeof shot.open === "string") await page.goto(shot.open);
    else await shot.open(page);
    await settle(page);
    await grow(page, width, height, limit);
    if (!shot.phone && !shot.window) await waitForEmbeddedMap(page);
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
    const shown = await page.evaluate(() =>
      [document.body.innerText, ...[...document.querySelectorAll("input")].map((input) => input.value)].join(" "),
    );
    if (/trycloudflare|\/brief-share\/|@gmail/.test(shown)) note("shows a private address");
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) note("is wider than the window");
    const picture = await page.screenshot({ animations: "disabled", caret: "hide" });
    await sharp(picture).webp({ quality: 86 }).toFile(path.join(OUT, `${shot.name}.webp`));
    console.log(`  ${shot.name}`);
  } catch (error) {
    note(reason(error));
  } finally {
    await context.close();
  }
  return found;
}

/** A guest that installs its updates restarts services, so each picture gets a second try. */
async function takeTwice(...input: Parameters<typeof take>) {
  const first = await take(...input);
  if (first.length === 0) return;
  console.log(`  ${input[3].name}: trying again (${first.join("; ")})`);
  await new Promise((resolve) => setTimeout(resolve, 5000));
  problems.push(...(await take(...input)));
}

function gallery(): string {
  const cell = (shot: Shot) => `[![${shot.caption}](screenshots/${shot.name}.webp)](screenshots/${shot.name}.webp)<br>${shot.caption}`;
  const table = (shots: Shot[], columns: number) => {
    const rows: string[] = [];
    for (let i = 0; i < shots.length; i += columns) {
      const cells = shots.slice(i, i + columns).map(cell);
      while (cells.length < columns) cells.push("");
      rows.push(`| ${cells.join(" | ")} |`);
    }
    const blank = `|${"   |".repeat(columns)}`;
    return [blank, `|${" --- |".repeat(columns)}`, ...rows].join("\n");
  };
  const roles = Object.values(SHOTS);
  const phone = roles.flatMap(({ shots }) => shots.filter((shot) => shot.phone));
  return `${[
    "# Screenshots",
    "Every page, as every role. The pictures come from the app running in the\n[rehearsal VM](deployment.md), with invented people and homes. Select one to enlarge it.",
    ...roles.map(({ title, shots }) => `## ${title}\n\n${table(shots.filter((shot) => !shot.phone), 2)}`),
    `## On a phone\n\n${table(phone, 4)}`,
    "[The script](../e2e/screenshots.ts) that takes these pictures also writes this page.",
  ].join("\n\n")}\n`;
}

/** Playwright adds the page, with filled-in passwords, to its errors. Keep the first line. */
const reason = (error: unknown) =>
  String(error).split("\n")[0].replaceAll(BASE, "").slice(0, 200);

/** Sign in through the real form and keep the session for this role's pictures. */
async function openSession(browser: Browser, who: Who): Promise<object | undefined> {
  for (let attempt = 1; attempt <= 2; attempt += 1) {
    const context = await browser.newContext({ baseURL: BASE });
    try {
      const page = await context.newPage();
      await page.goto("/login", { timeout: PATIENCE });
      await page.getByLabel("Email").fill(logins[`NESTFIND_DEMO_${who}_EMAIL`]);
      await page.getByLabel("Password", { exact: true }).fill(logins[`NESTFIND_DEMO_${who}_PASSWORD`]);
      await page.getByRole("button", { name: "Log in" }).click();
      await page.waitForURL(/\/dashboard\//, { timeout: PATIENCE });
      console.log(`  signed in: ${who.toLowerCase()}`);
      return await context.storageState();
    } catch (error) {
      console.log(`  ${who.toLowerCase()}: sign-in attempt ${attempt} failed (${reason(error)})`);
    } finally {
      await context.close();
    }
  }
  problems.push(`${who.toLowerCase()}: could not sign in, so these pages are missing`);
  return undefined;
}

mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined });
const queue: { who: Who; shot: Shot; state?: object }[] = [];
for (const who of Object.keys(SHOTS) as Who[]) {
  const wanted = SHOTS[who].shots.filter((shot) => !only || only.includes(shot.name));
  if (wanted.length === 0) continue;
  const state = who === "VISITOR" ? undefined : await openSession(browser, who);
  if (who !== "VISITOR" && !state) continue;
  queue.push(...wanted.map((shot) => ({ who, shot, state })));
}
await Promise.all(
  Array.from({ length: 4 }, async () => {
    for (let next = queue.shift(); next; next = queue.shift())
      await takeTwice(browser, next.state, next.who, next.shot);
  }),
);
await browser.close();
await cutTour();
if (!options.out) writeFileSync(path.join(ROOT, "docs/screenshots.md"), gallery());
if (problems.length > 0) {
  console.error(`\nProblems:\n${problems.map((line) => `- ${line}`).join("\n")}`);
  process.exit(1);
}
console.log("\nEvery page was captured without a problem.");
