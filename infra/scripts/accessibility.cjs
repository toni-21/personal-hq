// Run with Node 22, a Chromium-based browser, playwright-core and axe-core.
// See docs/operations.md.
const assert = require("node:assert/strict");
const { chromium } = require("playwright-core");
const { browserOptions } = require("./browser.cjs");

async function audit(page, name) {
	await page.emulateMedia({ reducedMotion: "reduce" });
	await page.waitForTimeout(50);
	const issues = await page.evaluate(async () => {
		const result = await window.axe.run();
		return result.violations.map(({ id, nodes }) => [
			id,
			nodes.map((n) => n.target),
		]);
	});
	console.log(name, JSON.stringify(issues));
	if (issues.length) process.exitCode = 1;
}

async function auditDashboard(origin, storageState) {
	const browser = await chromium.launch({ ...browserOptions(), headless: true });
	try {
		for (const width of [1440, 390, 320]) {
			const page = await browser.newPage({
				storageState,
				viewport: { width, height: 900 },
			});
			page.setDefaultTimeout(8000);
			await page.emulateMedia({ reducedMotion: "reduce" });
			await page.goto(origin);
			await page.waitForFunction(() =>
				document.body.textContent.includes("Connected"),
			);
			await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
			const input = page.getByRole("textbox", { name: "Search workspace" });
			for (const theme of ["dark", "light"]) {
				await page.goto(origin);
				await page.waitForFunction(() =>
					document.body.textContent.includes("Connected"),
				);
				await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
				if (
					(await page
						.locator(".shell")
						.evaluate((el) => el.classList.contains("light"))) !==
					(theme === "light")
				) {
					await page.locator("header [aria-label*=mode]").click();
					await page
						.locator(theme === "light" ? ".shell.light" : ".shell:not(.light)")
						.waitFor();
				}
				await page.locator(".ov-head").waitFor();
				assert(
					await page.evaluate(
						() => document.documentElement.scrollWidth <= innerWidth,
					),
				);
				await audit(page, width + " " + theme);

				const search = page
					.locator("header")
					.getByRole("button", { name: /Search workspace/ });
				await search.focus();
				await page.keyboard.press("Enter");
				await input.waitFor();
				await page.waitForFunction(
					() => document.activeElement.tagName === "INPUT",
				);
				await audit(page, "search");
				await page.keyboard.press("Escape");
				assert(await search.evaluate((el) => el === document.activeElement));

				await page.keyboard.press("Control+k");
				await input.fill("Settings");
				await page.keyboard.press("Enter");
				await page.getByRole("heading", { name: "Settings" }).waitFor();
				await audit(page, "settings");

				if (width < 920) {
					await page.getByRole("button", { name: "Open navigation" }).click();
					await audit(page, "mobile navigation");
					await page.keyboard.press("Escape");
				}

				await page.keyboard.press("Control+k");
				await input.fill("Career");
				await page.keyboard.press("Enter");
				await page
					.getByRole("heading", { name: "Career", exact: true })
					.waitFor();
				await audit(page, "pursuit");
			}
			await page.close();
		}
	} finally {
		await browser.close();
	}
}
module.exports = { auditDashboard, audit };
