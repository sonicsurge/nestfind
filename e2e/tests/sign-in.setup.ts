import { test as setup } from "@playwright/test";
import { demoLogins, ROLES, sessionFile, signIn } from "../demo.ts";

for (const role of ROLES) {
  setup(`${role.toLowerCase()} signs in`, async ({ page }) => {
    const logins = demoLogins();
    await signIn(
      page,
      logins[`NESTFIND_DEMO_${role}_EMAIL`],
      logins[`NESTFIND_DEMO_${role}_PASSWORD`],
    );
    await page.context().storageState({ path: sessionFile(role) });
  });
}
