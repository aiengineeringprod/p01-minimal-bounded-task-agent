import { expect, test } from "@playwright/test";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

test("runs both strategies and documents the running application", async ({ page }) => {
  const key = process.env.P01_API_KEY;
  if (!key) throw new Error("P01_API_KEY is required for end-to-end testing");
  const failures: string[] = [];
  const screenshotDirectory = process.env.P01_SCREENSHOT_DIR ||
    fileURLToPath(new URL("../../docs/screenshots", import.meta.url));
  page.on("pageerror", (error) => failures.push(error.message));
  await page.goto("/");
  await page.getByLabel("API key", { exact: true }).fill(key);
  await page.getByRole("button", { name: "Connect", exact: true }).click();
  await expect(page.getByText("Connected workspace")).toBeVisible();
  const workflowResponse = page.waitForResponse((response) =>
    response.request().method() === "POST" && new URL(response.url()).pathname === "/api/v1/tasks");
  await page.getByRole("button", { name: "Run workflow", exact: true }).click();
  const workflowTask = await (await workflowResponse).json();
  await expect(page.locator(".receipt-footer")).toContainText(workflowTask.trace_id.slice(0, 16));
  await expect(page.locator(".evidence-panel .status-completed")).toBeVisible({ timeout: 15000 });
  const agentResponse = page.waitForResponse((response) =>
    response.request().method() === "POST" && new URL(response.url()).pathname === "/api/v1/tasks");
  await page.getByRole("button", { name: "Run agent", exact: true }).click();
  const agentTask = await (await agentResponse).json();
  await expect(page.locator(".receipt-footer")).toContainText(agentTask.trace_id.slice(0, 16));
  await expect(page.locator(".evidence-panel .status-completed")).toBeVisible({ timeout: 15000 });
  await expect(page.locator(".strategy.agent .strategy-result")).toContainText("completed", { timeout: 15000 });
  await expect(page.locator(".result-number strong")).toHaveText("23");
  await expect(page.locator(".evidence-list li")).not.toHaveCount(0);
  await page.screenshot({
    path: join(screenshotDirectory, "agent-lab.png"),
    fullPage: true,
  });
  await page.getByRole("button", { name: "Code Explained", exact: true }).click();
  await expect(page.locator(".source-code")).toContainText("StateGraph");
  await page.getByRole("button", { name: "Term Glossary", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Idempotency", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Tools & Frameworks", exact: true }).click();
  await expect(page.getByRole("heading", { name: "LangGraph", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "About this Project", exact: true }).click();
  await page.screenshot({
    path: join(screenshotDirectory, "knowledge-base.png"),
    fullPage: true,
  });
  await page.getByRole("button", { name: "API Explorer", exact: true }).click();
  await expect(page.locator(".api-list")).toContainText("/api/v1/tasks/{task_id}/cancel");
  await page.getByRole("button", { name: "Show interactive Swagger" }).click();
  await expect(page.frameLocator("iframe").locator(".swagger-ui")).toBeVisible();
  await page.screenshot({
    path: join(screenshotDirectory, "api-explorer.png"),
    fullPage: true,
  });
  await page.getByRole("button", { name: "Check My Understanding", exact: true }).click();
  for (const track of ["About this Project", "Code Explained", "Term Glossary", "Tools & Frameworks"]) {
    await page.locator(".tabs").getByRole("button", { name: track, exact: true }).click();
    await expect(page.locator(".question")).toHaveCount(7);
  }
  await page.locator(".tabs").getByRole("button", { name: "About this Project", exact: true }).click();
  await page.screenshot({
    path: join(screenshotDirectory, "understanding.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Agent Lab", exact: true }).click();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({
    path: join(screenshotDirectory, "mobile.png"),
    fullPage: true,
  });
  await page.setViewportSize({ width: 1440, height: 1100 });
  await page.getByRole("button", { name: "Disconnect", exact: true }).click();
  await expect(page.getByLabel("API key", { exact: true })).toBeVisible();
  expect(failures).toEqual([]);
});
