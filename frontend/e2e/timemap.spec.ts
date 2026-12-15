import { expect, test } from "@playwright/test";

const ADMIN_EMAIL = process.env.E2E_ADMIN_EMAIL || "admin@clientdomain.com";
const ADMIN_PASSWORD = process.env.E2E_ADMIN_PASSWORD || "AdminPassword#2026";
const EMP_EMAIL = process.env.E2E_EMP_EMAIL || "emp@clientdomain.com";
const EMP_PASSWORD = process.env.E2E_EMP_PASSWORD || "EmployeePassword#2026";
const MGR_EMAIL = process.env.E2E_MGR_EMAIL || "mgr@clientdomain.com";
const MGR_PASSWORD = process.env.E2E_MGR_PASSWORD || "ManagerPassword#2026";

test.describe("Timemap E2E Critical User Journeys", () => {
  test("1. Uninitialized app redirects to /setup when setup/status is false", async ({
    page,
  }) => {
    await page.route("**/api/v1/setup/status", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          is_initialized: false,
          app_name: "Timemap",
          configured_host: "localhost",
          company_name: null,
          cycle_type: null,
          license: null,
        }),
      });
    });

    await page.goto("/");
    await expect(page).toHaveURL(/\/setup$/);
    await expect(
      page.getByRole("heading", { name: /Timemap First-Run Setup Wizard/i })
    ).toBeVisible();
  });

  test("2. Admin login, dashboard KPIs, and configurable thresholds", async ({
    page,
  }) => {
    await page.goto("/login");
    await page.getByLabel("Work Email").fill(ADMIN_EMAIL);
    await page.getByLabel("Password").fill(ADMIN_PASSWORD);
    await page.getByRole("button", { name: /Sign In/i }).click();

    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByText(/Hours Logged/i)).toBeVisible();
    await expect(page.getByText(/Daily Logged vs\. Target Hours/i)).toBeVisible();

    await page.getByRole("link", { name: /Admin & Settings/i }).click();
    await expect(page).toHaveURL(/\/admin$/);
    await page.getByRole("button", { name: /Thresholds & Cycle/i }).click();
    await expect(
      page.getByRole("heading", { name: /Configurable Work Policy/i })
    ).toBeVisible();
  });

  test("3. Employee timesheet grid live calculation, save draft, submit & leave request", async ({
    page,
  }) => {
    await page.goto("/login");
    await page.getByLabel("Work Email").fill(EMP_EMAIL);
    await page.getByLabel("Password").fill(EMP_PASSWORD);
    await page.getByRole("button", { name: /Sign In/i }).click();

    await page.getByRole("link", { name: /Timesheet Grid/i }).click();
    await expect(page).toHaveURL(/\/timesheets$/);

    const firstHourInput = page.locator('table input[type="number"]').first();
    await firstHourInput.fill("7.50");
    await expect(page.getByText("7.50h").first()).toBeVisible();

    await page.getByRole("button", { name: /Save Draft/i }).click();
    await expect(page.getByText(/Draft saved successfully/i)).toBeVisible();

    await page.getByRole("button", { name: /Submit for Approval/i }).click();
    await expect(
      page.getByText(/Timesheet submitted for approval and locked/i)
    ).toBeVisible();

    await page.getByRole("link", { name: /Leave & Holidays/i }).click();
    await expect(page).toHaveURL(/\/leaves$/);
    await expect(page.getByText(/Annual Leave/i)).toBeVisible();
  });

  test("4. Manager approvals & mandatory >=10-char adjustment drawer", async ({
    page,
  }) => {
    await page.goto("/login");
    await page.getByLabel("Work Email").fill(MGR_EMAIL);
    await page.getByLabel("Password").fill(MGR_PASSWORD);
    await page.getByRole("button", { name: /Sign In/i }).click();

    await page.getByRole("link", { name: /Approvals/i }).click();
    await expect(page).toHaveURL(/\/approvals$/);

    await page.getByRole("button", { name: /Request Adjustment/i }).click();
    const submitAdj = page.getByRole("button", { name: /Send for Re-approval/i });
    await expect(submitAdj).toBeDisabled();

    await page
      .getByLabel(/Mandatory Adjustment Comment/i)
      .fill("Please verify Tuesday project allocation.");
    await expect(submitAdj).toBeEnabled();
  });
});
