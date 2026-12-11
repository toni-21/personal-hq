// Resolve a Chromium-based browser for the local checks.
// Chrome is preferred; the system Chromium is the fallback on Linux dev boxes.
// Set HQ_BROWSER to a browser binary to force a specific one.
const { existsSync } = require("node:fs");

const chrome = "/opt/google/chrome/chrome";
const chromium = ["/usr/bin/chromium", "/usr/bin/chromium-browser"];

function browserOptions() {
	if (process.env.HQ_BROWSER) return { executablePath: process.env.HQ_BROWSER };
	if (existsSync(chrome)) return { channel: "chrome" };
	const fallback = chromium.find(existsSync);
	return fallback ? { executablePath: fallback } : { channel: "chrome" };
}

module.exports = { browserOptions };
