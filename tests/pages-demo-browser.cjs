const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "..");
const aws = "https://socialmei-ia.54-94-213-7.sslip.io/";
const types = {
  ".html": "text/html",
  ".js": "application/javascript",
  ".css": "text/css",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".woff2": "font/woff2",
};

module.exports = async function pagesDemoFlow(browser) {
  const errors = [];
  for (const [origin, mount, expected] of [
    ["https://socialmei-ia.github.io", "/SocialMEI-IA", true],
    ["https://socialmei-ia.54-94-213-7.sslip.io", "", false],
    ["http://127.0.0.1:5500", "", false],
    ["https://socialmei-ia.github.io", "/OtherProject", false],
    ["https://socialmei-ia.github.io.example.test", "/SocialMEI-IA", false],
  ]) {
    const page = await browser.newPage({
      viewport: { width: 1440, height: 900 },
      reducedMotion: "reduce",
    });
    page.on("pageerror", (error) => errors.push(error.message));
    // Serve repository bytes directly; no request reaches GitHub Pages or AWS.
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      assert(!url.pathname.includes("/api/v1/"), "Static Pages must not call the account API");
      const pathname = decodeURIComponent(url.pathname.slice(mount.length));
      const relative = pathname === "/" ? "/index.html" : pathname;
      const file = path.resolve(root, "." + relative);
      if (!file.startsWith(root + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile())
        return route.fulfill({ status: 404, body: "not found" });
      return route.fulfill({
        contentType: types[path.extname(file)] || "application/octet-stream",
        body: fs.readFileSync(file),
      });
    });
    try {
      await page.goto(origin + mount + (expected ? "/" : "/frontend/socialmei-app.html"));
      if (!expected) {
        assert.equal(await page.locator(".pages-demo-notice").count(), 0);
        continue;
      }
      await page.waitForURL(origin + mount + "/frontend/socialmei-app.html");
      assert.equal(await page.evaluate(() => SocialMEIAuth.remote), false);
      for (const stage of ["landing", "app"]) {
        if (stage === "app") {
          await page.evaluate(() => SocialMEIExperience.enterApp("Início"));
          await page.waitForFunction(() => document.body.classList.contains("experience-app"));
        }
        for (const width of [1440, 768, 390]) {
          await page.setViewportSize({ width, height: 900 });
          for (const theme of ["light", "dark"]) {
            await page.evaluate((value) => setTheme(value), theme);
            const notice = page.locator(".pages-demo-notice:visible");
            assert.equal(await notice.count(), 1);
            assert.match(await notice.innerText(), /GitHub Pages · Demonstração estática/);
            assert.match(await notice.innerText(), /Dados e cadastro ficam neste navegador/);
            const link = notice.getByRole("link", { name: "Abrir aplicação na AWS" });
            assert.equal(await link.getAttribute("href"), aws);
            assert((await link.boundingBox()).height >= 44);
            await link.focus();
            assert.equal(
              await link.evaluate((element) => element === document.activeElement),
              true,
            );
            assert.equal(
              await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1),
              false,
            );
            if (stage === "landing") {
              const banner = await notice.boundingBox();
              const navigation = await page.locator(".landing-navigation").boundingBox();
              assert(
                navigation.y >= banner.y + banner.height,
                "Pages notice must not overlap navigation",
              );
            }
          }
        }
      }
    } finally {
      await page.close();
    }
  }
  assert.deepEqual(errors, []);
  return "Pages: static demo notice and AWS link, three widths/two themes; AWS/local/foreign hosts unchanged, no external traffic";
};

if (require.main === module) {
  (async () => {
    const { chromium } = require("playwright");
    const browser = await chromium.launch(
      process.env.CHROMIUM_EXECUTABLE ? { executablePath: process.env.CHROMIUM_EXECUTABLE } : {},
    );
    try {
      console.log(await module.exports(browser));
    } finally {
      await browser.close();
    }
  })().catch((error) => {
    console.error(error);
    process.exitCode = 1;
  });
}
