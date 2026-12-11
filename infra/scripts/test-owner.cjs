const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { randomBytes } = require("node:crypto");
const { mkdtempSync, readFileSync, rmSync } = require("node:fs");
const { tmpdir } = require("node:os");
const { join } = require("node:path");
const { chromium } = require("playwright-core");
const { auditDashboard, audit } = require("./accessibility.cjs");
const { browserOptions } = require("./browser.cjs");
const project = process.env.COMPOSE_PROJECT_NAME;
assert.match(project || "", /^hqowner[a-f0-9]{16}$/);
const origin = "http://127.0.0.1:13001";
function dc(...args) {
	return execFileSync(
		"docker",
		[
			"compose",
			"--env-file",
			process.env.HQ_TEST_ENV,
			"-f",
			"infra/docker-compose.yml",
			"-p",
			project,
			...args,
		],
		{ encoding: "utf8" },
	).trim();
}
assert.equal(dc("port", "web", "3000"), "127.0.0.1:13001");
const sql = (q) =>
	dc(
		"exec",
		"-T",
		"db",
		"psql",
		"-XAt",
		"-v",
		"ON_ERROR_STOP=1",
		"-U",
		"hq_migrator",
		"-d",
		"personal_hq",
		"-c",
		q,
	);
const password = randomBytes(24).toString("hex");
const username = "BrowserTest";
const profileDir = mkdtempSync(join(tmpdir(), "hq-browser-"));
const launch = () =>
	chromium.launchPersistentContext(profileDir, {
		...browserOptions(),
		headless: true,
		viewport: { width: 1440, height: 900 },
	});
async function main() {
	let browser = await launch();
	try {
		let page = browser.pages()[0];
		await page.goto(origin);
		await page.getByLabel("Setup code", { exact: true }).waitFor();
		const manifest = await page.evaluate(async () =>
			(await fetch("/manifest.webmanifest")).json(),
		);
		assert.equal(manifest.display, "standalone");
		assert(manifest.icons.length >= 2);
		await page.waitForFunction(
			async () => (await navigator.serviceWorker.getRegistrations()).length > 0,
		);
		await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
		await audit(page, "owner setup");
 if(process.env.HQ_SCREEN_DIR)await page.screenshot({path:join(process.env.HQ_SCREEN_DIR,"setup.png"),fullPage:true});
		const code = dc(
			"run",
			"--rm",
			"--no-deps",
			"-T",
			"owner-cli",
			"setup-code",
		);
		await page.getByLabel("Setup code", { exact: true }).fill(code);
		await page.getByLabel("Username", { exact: true }).fill(username);
		await page.getByLabel("Password", { exact: true }).fill(password);
		await page.getByLabel("Confirm password", { exact: true }).fill(password);
		await page
			.getByRole("button", { name: "Create account", exact: true })
			.click();
		await page.locator(".ov-head").waitFor();
		const cookie = (await browser.cookies()).find(
			(c) => c.name === "hq_session",
		);
		assert(
			cookie?.httpOnly &&
				cookie.sameSite === "Lax" &&
				cookie.expires > Date.now() / 1000 + 89 * 86400,
		);
		await page.keyboard.press("Control+k");
		await page.getByRole("textbox", { name: "Search workspace" }).fill("Settings");
		await page.keyboard.press("Enter");
		if(process.env.HQ_SCREEN_DIR)await page.screenshot({path:join(process.env.HQ_SCREEN_DIR,"settings.png"),fullPage:true});
 await page.getByLabel("Display name", { exact: true }).fill("River");
		await page.getByLabel("Time zone", { exact: true }).fill("Europe/Paris");
		const saved = page.waitForResponse(
			(r) => r.url().endsWith("/auth/profile") && r.ok(),
		);
		await page
			.getByRole("button", { name: "Save changes", exact: true })
			.click();
		await saved;
		await browser.close();
		dc("restart", "api", "web");
		dc("up", "-d", "--wait", "--wait-timeout", "120");
		browser = await launch();
		page = browser.pages()[0];
		await page.goto(origin);
		await page.locator(".ov-head").getByText(/River/).waitFor();
		console.log(
			"Setup, preferences and persistent login across browser and service restarts passed.",
		);
		await page.getByRole("button", { name: "Notes", exact: true }).click();
		await page.getByRole("heading", { name: "Notes", exact: true }).waitFor();
		await page.getByRole("button", { name: /Learning/ }).click();
		await page.getByText("No notes match the current filter.").waitFor();
		await page.getByRole("button", { name: /^All/ }).click();
		await page
			.getByRole("button", { name: /Personal HQ notes/ })
			.first()
			.click();
		const obsidian = page.getByRole("link", { name: "Open in Obsidian" });
		await obsidian.waitFor();
		assert.match(
			(await obsidian.getAttribute("href")) ?? "",
			/^obsidian:\/\/open\?vault=PersonalHQNotes/,
		);
		await page.getByRole("button", { name: "Overview", exact: true }).click();
		await page.locator(".ov-head").waitFor();
		console.log("Notes list, preview and Obsidian link passed.");

		await page.getByRole("button", { name: "Memory", exact: true }).click();
		await page.getByRole("heading", { name: "Memory", exact: true }).waitFor();
		await page
			.getByRole("heading", { name: "Memory is unavailable", exact: true })
			.waitFor();
		await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
		await audit(page, "memory");
		console.log("Memory page and unavailable state passed.");
		await page.getByRole("button", { name: "Reports", exact: true }).click();
		await page.getByRole("heading", { name: "Reports", exact: true }).waitFor();
		const n8nLink = page.getByRole("link", { name: "Open n8n automation" });
		await n8nLink.waitFor();
		assert.match((await n8nLink.getAttribute("href")) ?? "", /:5678$/);
		await page.getByRole("button", { name: "Daily briefing", exact: true }).click();
		await page.locator(".reports-detail > header h2").waitFor();
		await audit(page, "reports");
		console.log("Reports page and daily briefing passed.");
		await page.getByRole("button", { name: "Finance", exact: true }).click();
		await page.getByRole("heading", { name: "Finance", exact: true }).waitFor();
		await page.getByRole("heading", { name: "Budgets", exact: true }).waitFor();
		await page.getByRole("heading", { name: "Accounts", exact: true }).waitFor();
		await page.getByRole("heading", { name: "Transactions", exact: true }).waitFor();
		await audit(page, "finance");
		console.log("Finance page passed.");
		await page.getByRole("button", { name: "Life & Travel", exact: true }).click();
		await page.getByRole("heading", { name: "Life & Travel", exact: true }).waitFor();
		await audit(page, "travel");
		console.log("Life & Travel page passed.");
		await page.getByRole("button", { name: "Overview", exact: true }).click();
		await page.locator(".ov-head").waitFor();
		async function openNode(name) {
			await page.keyboard.press("Control+k");
			const input = page.getByRole("textbox", { name: "Search workspace" });
			await input.waitFor();
			await input.fill(name);
			await page.keyboard.press("Enter");
			await page.getByRole("heading", { name, exact: true }).waitFor();
		}

		await page
			.getByRole("button", { name: "New endeavour", exact: true })
			.click();
		const containerDialog = page.getByRole("dialog", { name: "New Endeavour" });
		await containerDialog
			.getByRole("textbox", { name: "Name", exact: true })
			.fill("Career");
		await containerDialog
			.getByRole("textbox", { name: "Why / intention" })
			.fill("Work and learning");
		await containerDialog
			.getByRole("button", { name: "Create Endeavour" })
			.click();
		await page.waitForTimeout(900);
		await openNode("Career");
		assert.equal(
			sql(
				"SELECT count(*) FROM endeavours WHERE name='Career' AND archived_at IS NULL",
			),
			"1",
		);

		await page.getByRole("button", { name: "Add item", exact: true }).first().click();
		const itemDialog = page.getByRole("dialog", { name: "New item" });
		await itemDialog
			.getByRole("combobox", { name: "Kind", exact: true })
			.selectOption("goal");
		await itemDialog
			.getByRole("textbox", { name: "Name", exact: true })
			.fill("Career growth");
		await itemDialog.getByRole("button", { name: "Add item", exact: true }).click();
		await page.waitForTimeout(900);
		await openNode("Career growth");

		await page.getByRole("button", { name: "Add child", exact: true }).first().click();
		await itemDialog
			.getByRole("combobox", { name: "Kind", exact: true })
			.selectOption("task");
		await itemDialog
			.getByRole("textbox", { name: "Name", exact: true })
			.fill("Certification");
		await itemDialog.getByRole("button", { name: "Add item", exact: true }).click();
		await page.waitForTimeout(900);
		await openNode("Certification");
		assert.equal(
			sql(
				"SELECT count(*) FROM endeavour_items i JOIN endeavour_items p ON p.id=i.parent_item_id WHERE i.name='Certification' AND p.kind='goal'",
			),
			"1",
		);

		await page.getByRole("button", { name: "Move", exact: true }).click();
		await page
			.getByRole("combobox", { name: "Parent", exact: true })
			.selectOption("");
		await page.getByRole("button", { name: "Move item" }).click();
		await page
			.getByRole("heading", { name: "Certification", exact: true })
			.waitFor();
		assert.equal(
			sql(
				"SELECT parent_item_id IS NULL FROM endeavour_items WHERE name='Certification'",
			),
			"t",
		);

		await openNode("Career");
		await page.getByRole("button", { name: "Add item", exact: true }).first().click();
		await itemDialog
			.getByRole("combobox", { name: "Kind", exact: true })
			.selectOption("commitment");
		await itemDialog
			.getByRole("textbox", { name: "Name", exact: true })
			.fill("Gym");
		await itemDialog
			.getByRole("combobox", { name: "Weekly target", exact: true })
			.selectOption("3");
		await itemDialog.getByRole("button", { name: "Add item", exact: true }).click();
		await page.waitForTimeout(900);
		await openNode("Gym");
		await page.getByRole("button", { name: "Check in today for Gym" }).click();
		await page
			.getByRole("button", { name: "Undo today's check-in for Gym" })
			.waitFor();
		assert.equal(
			sql(
				"SELECT count(*) FROM commitment_checkins c JOIN endeavour_items i ON i.id=c.endeavour_id WHERE i.name='Gym'",
			),
			"1",
		);

		await openNode("Gym");
		await page.getByRole("button", { name: "Delete", exact: true }).click();
		await page
			.getByRole("alertdialog")
			.getByRole("button", { name: "Delete permanently" })
			.click();
		await page.getByRole("heading", { name: "Career", exact: true }).waitFor();
		assert.equal(
			sql("SELECT count(*) FROM endeavour_items WHERE name='Gym'"),
			"0",
		);
		assert.equal(sql("SELECT count(*) FROM commitment_checkins"), "0");

		await openNode("Career");
		await page.getByRole("button", { name: "Archive", exact: true }).click();
		await page.getByRole("button", { name: /Show archived/ }).click();
		await page
			.locator("aside")
			.getByRole("button", { name: /Career.*Archived/ })
			.click();
		await page.getByRole("button", { name: "Restore", exact: true }).click();
		await page.getByRole("heading", { name: "Career", exact: true }).waitFor();
		assert.equal(
			sql(
				"SELECT count(*) FROM endeavours WHERE name='Career' AND archived_at IS NULL",
			),
			"1",
		);
		console.log(
			"Endeavour creation, goal/task hierarchy, move, commitment check-in and archive/restore passed.",
		);

		// File-based notes: create against a disposable vault, edit in place and
		// follow the links back to the item and Endeavour.
		await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
		await openNode("Certification");
		await page
			.getByRole("button", { name: "Add note", exact: true })
			.first()
			.click();
		const noteDialog = page.getByRole("dialog", { name: "New note" });
		await noteDialog
			.getByRole("textbox", { name: "Title", exact: true })
			.fill("Certification plan");
		await noteDialog.getByLabel("Body").fill("Study schedule.");
		await audit(page, "note composer");
		await noteDialog
			.getByRole("button", { name: "Create note", exact: true })
			.click();
		const itemNotes = page.locator(".notes-section");
		await itemNotes
			.getByRole("button", { name: /Certification plan/ })
			.waitFor();
		console.log("Note creation from an item passed.");

		await openNode("Career");
		const careerNotes = page.locator(".notes-section");
		await careerNotes
			.getByRole("heading", { name: "Certification", exact: true })
			.waitFor();
		await careerNotes
			.getByRole("button", { name: /Certification plan/ })
			.waitFor();
		console.log("Note grouping on the parent Endeavour passed.");

		await openNode("Certification");
		await page
			.locator(".notes-section")
			.getByRole("button", { name: /Certification plan/ })
			.click();
		await page
			.getByRole("heading", { name: "Certification plan", exact: true })
			.waitFor();
		assert.match(
			(await page
				.getByRole("link", { name: "Open in Obsidian" })
				.getAttribute("href")) ?? "",
			/^obsidian:\/\/open\?vault=PersonalHQNotes/,
		);
		await page.getByRole("button", { name: "Edit", exact: true }).click();
		const editor = page.locator("form.note-editor");
		await editor.getByLabel("Body").fill("Study schedule revised.");
		await audit(page, "note editor");
		await editor
			.getByRole("button", { name: "Save note", exact: true })
			.click();
		await page
			.locator(".note-markdown")
			.getByText("Study schedule revised.", { exact: true })
			.waitFor();
		assert.equal(
			await editor.isVisible().catch(() => false),
			false,
		);
		assert.match(
			readFileSync(
				join(process.env.HQ_NOTES_DIR, "Personal HQ", "certification-plan.md"),
				"utf8",
			),
			/Study schedule revised\./,
		);
		console.log("Note editing from the parent item passed.");

		await page
			.locator(".note-parents")
			.getByRole("button", { name: /Certification/ })
			.click();
		await page
			.getByRole("heading", { name: "Certification", exact: true })
			.waitFor();
		await page.keyboard.press("Control+k");
		await page
			.getByRole("textbox", { name: "Search workspace" })
			.fill("Certification plan");
		await page.keyboard.press("Enter");
		await page
			.getByRole("heading", { name: "Certification plan", exact: true })
			.waitFor();
		assert.match(
			(await page
				.getByRole("link", { name: "Open in Obsidian" })
				.getAttribute("href")) ?? "",
			/^obsidian:\/\/open\?vault=PersonalHQNotes/,
		);
		console.log("Note parent chip, search and Obsidian link passed.");
		const auth = async (action, body) =>
			browser.request.fetch(origin + "/api/auth/" + action, {
				method: body ? "POST" : "GET",
				headers: {
					origin,
					"X-HQ-Request": "1",
					"Content-Type": "application/json",
				},
				data: body,
			});
		sql("UPDATE owner_session SET expires_at=now()+interval '2 days'");
		assert(!(await auth("state")).headers()["set-cookie"]);
		assert((await auth("activity", {})).headers()["set-cookie"]);
		assert.equal(
			sql(
				"SELECT count(*) FROM owner_session WHERE expires_at>now()+interval '89 days'",
			),
			"1",
		);
		const state = await browser.storageState();
		await auditDashboard(origin, state);
		await page.goto(origin);
		await page.locator(".ov-head").waitFor();
		await page.keyboard.press("Control+k");
		await page.getByRole("textbox", { name: "Search workspace" }).fill("Settings");
		await page.keyboard.press("Enter");
		await page.getByRole("button", { name: "Sign out", exact: true }).click();
		await page.getByRole("button", { name: "Sign in", exact: true }).waitFor();
		assert.equal(sql("SELECT count(*) FROM owner_session"), "0");
		await page.addScriptTag({ path: require.resolve("axe-core/axe.min.js") });
		await audit(page, "login");
		await page.getByLabel("Username", { exact: true }).fill(username);
		await page.getByLabel("Password", { exact: true }).fill(password);
		await page.getByRole("button", { name: "Sign in", exact: true }).click();
		await page.locator(".ov-head").waitFor();
		sql("UPDATE owner_session SET expires_at=now()-interval '1 second'");
		assert.equal((await auth("activity", {})).status(), 401);
		await page.getByRole("button", { name: "Sign in", exact: true }).waitFor({timeout:45000});
		const logs = dc("logs", "--no-color");
		assert(
			!logs.includes(password) &&
				!logs.includes(code) &&
				!logs.includes(cookie.value),
		);
		console.log(
			"Renewal, passive polling, logout, login, expiry and log checks passed.",
		);
	} finally {
		await browser.close();
		rmSync(profileDir, { recursive: true, force: true });
	}
}
main().catch((error) => {
	console.error(error.message.replaceAll(password, "[redacted]"));
	process.exitCode = 1;
});
