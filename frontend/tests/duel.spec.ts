import { test, expect } from "@playwright/test";
import { readFileSync, mkdirSync } from "node:fs";
import { resolve } from "node:path";
import type { Page } from "@playwright/test";
const titles = {
  login: "Login Lockdown",
  files: "File Fortress",
  notes: "Notes Vault",
};
const shots = resolve("../docs/screenshots");
mkdirSync(shots, { recursive: true });
async function replaceSource(page: Page, source: string) {
  const editor = page.getByRole("textbox", {
    name: "Python submission editor",
  });
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.evaluate((text) => navigator.clipboard.writeText(text), source);
  await editor.focus();
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.press("ControlOrMeta+V");
  const rid = page.url().split("/").at(-1)!;
  await expect
    .poll(
      async () =>
        (await (await page.request.get("/api/rounds/" + rid)).json()).draft,
    )
    .toBe(source);
  await expect(page.getByText("✓ Draft saved", { exact: true })).toBeVisible();
}
for (const key of ["login", "files", "notes"] as const) {
  for (const working of [true, false]) {
    test(`${key}: ${working ? "reference" : "failing"} patch through real UI and Docker`, async ({
      page,
    }) => {
      const errors: string[] = [];
      page.on("pageerror", (e) => errors.push(e.message));
      await page.goto("/");
      await expect(
        page.getByText("Evaluator ready", { exact: true }),
      ).toBeVisible();
      if (key === "login" && working)
        await page.screenshot({
          path: resolve(shots, "selection-1440.png"),
          fullPage: true,
        });
      await page
        .getByRole("article")
        .filter({ has: page.getByRole("heading", { name: titles[key] }) })
        .getByRole("button", { name: "Start challenge" })
        .click();
      await expect(
        page.getByRole("heading", { name: titles[key] + "v1" }),
      ).toBeVisible();
      const rid = page.url().split("/").at(-1)!;
      const before = await (
        await page.request.get("/api/rounds/" + rid)
      ).json();
      const source = working
        ? readFileSync(resolve("../evaluator/reference", key + ".py"), "utf8")
        : key === "files"
          ? "def read_document(*args):\n    return {'status': 'blocked'}\n"
          : key === "login"
            ? "def authenticate(*args):\n    return None\n"
            : "def get_note(*args):\n    return None\n";
      await replaceSource(page, source);
      await page.getByRole("button", { name: "Run public tests" }).click();
      await expect(
        page.getByText(
          working
            ? "6/6 passed"
            : key === "login"
              ? "4/6 passed"
              : "3/6 passed",
          { exact: true },
        ),
      ).toBeVisible();
      await page.reload();
      await expect(
        page.getByText("✓ Draft saved", { exact: true }),
      ).toBeVisible();
      const restored = await (
        await page.request.get("/api/rounds/" + rid)
      ).json();
      expect(restored.deadline).toBe(before.deadline);
      expect(restored.draft).toBe(source);
      if (key === "login" && working)
        await page.screenshot({
          path: resolve(shots, "active-1440.png"),
          fullPage: true,
        });
      await page.getByRole("button", { name: "Lock my patch" }).click();
      await expect(page.getByRole("dialog")).toBeVisible();
      await page.getByRole("button", { name: "Confirm lock" }).click();
      const winner = working
        ? key === "login"
          ? "A well-patched draw."
          : "You won the duel."
        : key === "login"
          ? "The opponent takes this one."
          : "No winning patch";
      await expect(
        page.getByRole("heading", { name: winner, exact: true }),
      ).toBeVisible();
      await expect(
        page.getByRole("heading", {
          name: "Scripted opponent — no live model",
          exact: true,
        }),
      ).toBeVisible();
      const result = await (
        await page.request.get("/api/rounds/" + rid)
      ).json();
      expect(result.human.evaluation.result.total).toBe(
        working ? 100 : { login: 80, files: 60, notes: 70 }[key],
      );
      expect(result.human.evaluation.result.cases).toHaveLength(20);
      expect(result.opponent.evaluation.result.cases).toHaveLength(20);
      expect(result.human.source).toBe(source);
      if (key === "files" && working) {
        for (const width of [1440, 1024, 390]) {
          await page.setViewportSize({ width, height: 1000 });
          await page.screenshot({
            path: resolve(shots, `results-${width}.png`),
            fullPage: true,
          });
          expect(
            await page.evaluate(() => document.documentElement.scrollWidth),
          ).toBeLessThanOrEqual(width);
        }
      }
      await page.getByRole("button", { name: "View history" }).click();
      await page
        .getByRole("link")
        .filter({ has: page.getByRole("heading", { name: titles[key] }) })
        .first()
        .click();
      await expect(
        page.getByRole("heading", { name: winner, exact: true }),
      ).toBeVisible();
      expect(
        (await (await page.request.get("/api/rounds/" + rid)).json()).human
          .source,
      ).toBe(source);
      expect(errors).toEqual([]);
    });
  }
}
for (const width of [1024, 390]) {
  test(`responsive selection and active editor at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 1000 });
    await page.goto("/");
    await expect(
      page.getByText("Evaluator ready", { exact: true }),
    ).toBeVisible();
    await page.screenshot({
      path: resolve(shots, `selection-${width}.png`),
      fullPage: true,
    });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await page
      .getByRole("article")
      .first()
      .getByRole("button", { name: "Start challenge" })
      .click();
    await expect(page.locator(".monaco-editor")).toBeVisible();
    if (width === 390)
      await page.getByText("Mission brief", { exact: true }).click();
    await page.screenshot({
      path: resolve(shots, `active-${width}.png`),
      fullPage: true,
    });
    await expect(
      page.getByRole("button", { name: "Lock my patch" }),
    ).toBeVisible();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
  });
}

test("an oversized autosave reports failure and permits a corrected patch", async ({
  page,
}) => {
  await page.goto("/");
  await expect(
    page.getByText("Evaluator ready", { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("article")
    .first()
    .getByRole("button", { name: "Start challenge" })
    .click();
  const editor = page.getByRole("textbox", {
    name: "Python submission editor",
  });
  await expect(page.locator(".monaco-editor")).toBeVisible();
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.evaluate(
    (text) => navigator.clipboard.writeText(text),
    "#" + "x".repeat(33000),
  );
  await editor.focus();
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.press("ControlOrMeta+V");
  await expect(page.getByText("× Save failed", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Retry save" })).toBeVisible();
  const rid = page.url().split("/").at(-1)!;
  const failed = await (await page.request.get("/api/rounds/" + rid)).json();
  expect(failed.revision).toBe(0);
  expect(failed.draft).not.toContain("x".repeat(33000));
  const source = readFileSync(
    resolve("../evaluator/reference/login.py"),
    "utf8",
  );
  await replaceSource(page, source);
  await page.getByRole("button", { name: "Run public tests" }).click();
  await expect(page.getByText("6/6 passed", { exact: true })).toBeVisible();
});
