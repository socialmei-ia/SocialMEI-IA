// Current owner-approved V22 UI. Legacy browser scripts remain as historical controller fixtures.
const assert = require("node:assert/strict"),
  fs = require("node:fs"),
  path = require("node:path"),
  http = require("node:http");
const { chromium } = require("playwright");
const { waitForViewportFit } = require("./v22-layout-ready.cjs");
const root = path.resolve(__dirname, "..");
const releasePackage = process.argv[2] ? path.resolve(process.argv[2]) : null;
const staticRoot = releasePackage || root;
const out = path.join(root, "test-results/v22");
const server = http.createServer((req, res) => {
  let file;
  try {
    file = path.resolve(staticRoot, "." + new URL(req.url, "http://localhost").pathname);
  } catch {
    return res.writeHead(400).end();
  }
  if (
    !file.startsWith(staticRoot + path.sep) ||
    !fs.existsSync(file) ||
    !fs.statSync(file).isFile()
  )
    return res.writeHead(404).end();
  res.setHeader(
    "Content-Type",
    {
      ".js": "text/javascript",
      ".html": "text/html",
      ".css": "text/css",
      ".png": "image/png",
      ".woff2": "font/woff2",
    }[path.extname(file)] || "application/octet-stream",
  );
  fs.createReadStream(file).pipe(res);
});
async function run() {
  fs.mkdirSync(out, { recursive: true });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const origin = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch(
    process.env.CHROMIUM_EXECUTABLE ? { executablePath: process.env.CHROMIUM_EXECUTABLE } : {},
  );
  const errors = [],
    external = [];
  let states = 0;
  try {
    if (releasePackage) {
      const manifest = JSON.parse(
        fs.readFileSync(path.join(releasePackage, "manifest.json"), "utf8"),
      );
      assert.equal(manifest.profile, "candidate");
      assert.equal(manifest.version, "7.9.11");
      for (const module of [
        "v22-entry-browser",
        "auth-navigation-browser",
        "business-start-setup-browser",
        "landing-functional-polish-browser",
        "catalog-details-browser",
        "agenda-browser",
        "p0-summaries-browser",
        "automation-labels-browser",
        "appointments-browser",
        "sale-history-browser",
        "inbox-restore-browser",
        "inbox-preferences-browser",
        "inbox-customer-browser",
        "v22-finance-management-browser",
        "v22-editorial-library-browser",
      ]) {
        await require(`./${module}.cjs`)(browser, origin);
        console.log(`Candidate ${module}: passed`);
      }
      return;
    }
    const failed = [];
    async function runCase(module, ...args) {
      try {
        return await require(`./${module}.cjs`)(...args);
      } catch (error) {
        failed.push(module);
        console.error(`Browser regression in ${module}: ${error.stack || error}`);
      }
    }
    await runCase("v22-layout-browser", browser, origin);
    const entry = await runCase("v22-entry-browser", browser, origin);
    await runCase("auth-navigation-browser", browser, origin);
    await runCase("v25-entry-browser", browser, origin);
    await runCase("frontend-recovery-browser", browser, origin);
    await runCase("identity-activation-browser", browser, origin);
    await runCase("business-start-setup-browser", browser, origin);
    await runCase("whatsapp-management-browser");
    await runCase("landing-functional-polish-browser");
    await runCase("agenda-browser", browser, origin);
    await runCase("p0-summaries-browser", browser, origin);
    await runCase("automation-labels-browser", browser, origin);
    await runCase("appointments-browser", browser, origin);
    console.log(await runCase("public-booking-browser", browser, origin));
    await runCase("catalog-details-browser", browser, origin);
    console.log(await runCase("sale-history-browser", browser, origin));
    console.log(await runCase("optional-sale-customer-browser", browser, origin));
    console.log(await runCase("sale-record-selection-browser", browser, origin));
    await runCase("inbox-restore-browser", browser, origin);
    await runCase("inbox-preferences-browser", browser, origin);
    await runCase("inbox-customer-browser", browser, origin);
    console.log(await runCase("inbox-layout-browser", browser, origin));
    await runCase("functional-recovery-browser", browser, origin);
    const contracts = await runCase("v22-contract-browser", browser, origin);
    await runCase("v22-instagram-browser", browser, origin);
    await runCase("v22-instagram-media-browser", browser, origin);
    await runCase("v22-inbox-polling-browser", browser, origin);
    await runCase("v22-provider-analysis-browser", browser, origin);
    await runCase("v22-instagram-direct-browser", browser, origin);
    await runCase("v22-whatsapp-replies-browser", browser, origin);
    console.log(await runCase("outbox-interrupted-browser", browser, origin));
    await runCase("v22-instagram-publisher-browser", browser, origin);
    await runCase("v22-knowledge-reporting-browser", browser, origin);
    await runCase("v22-sales-decisions-browser", browser, origin);
    await runCase("v22-finance-management-browser", browser, origin);
    await runCase("v22-editorial-library-browser", browser, origin);
    await runCase("v22-report-viewer-browser", browser, origin);
    await runCase("report-viewer-decisions-browser", browser, origin);
    await runCase("v22-whatsapp-catalog-browser", browser, origin);
    console.log(await runCase("v22-whatsapp-receiving-browser", browser, origin));
    const page = await browser.newPage({ reducedMotion: "reduce" });
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/*", (r) => {
      if (new URL(r.request().url()).origin !== origin) {
        external.push(r.request().url());
        return r.abort();
      }
      return r.continue();
    });
    await page.goto(origin + "/frontend/socialmei-app.html");
    await page.waitForFunction(() => !!window.SocialMEIV22);
    await page.evaluate(() => document.fonts.ready);
    const routes = [
      "inicio",
      "caixa",
      "negocio/clientes",
      "negocio/produtos",
      "negocio/vendas",
      "negocio/financeiro",
      "oport",
      "divul",
      "relatorios",
      "config/conta",
      "config/seguranca",
      "config/integracoes",
      "agenda",
    ];
    for (const width of [320, 360, 390, 560, 640, 768, 900, 1024, 1180, 1440, 1600]) {
      await page.setViewportSize({ width, height: 1000 });
      await waitForViewportFit(page);
      for (const theme of ["claro", "escuro"]) {
        await page.evaluate((t) => {
          S.theme = t;
          applyTheme();
        }, theme);
        for (const route of routes) {
          await page.evaluate((r) => go("/" + r), route);
          await page.evaluate(
            () =>
              new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
          );
          const frame = page.frames().find((f) => f.url().includes("/telas/"));
          if (["oport", "divul"].includes(route)) {
            await page.locator("#v iframe").waitFor();
            await page.frameLocator("#v iframe").locator("body").waitFor();
          }
          assert.equal(
            await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1),
            false,
            `${width}/${theme}/${route} body overflow`,
          );
          assert(await page.locator("#v").isVisible());
          if (route === "negocio/financeiro") {
            const amounts = await page
              .locator(".g75-hero > .g75-k > b, .g75-hero .g75-legrow b")
              .evaluateAll((elements) =>
                elements.map((el) => {
                  const range = document.createRange();
                  range.selectNodeContents(el);
                  const bounds = range.getBoundingClientRect(),
                    box = el.getBoundingClientRect();
                  return {
                    text: el.textContent,
                    visible: bounds.width > 0 && bounds.height > 0,
                    fits: bounds.width <= box.width + 1,
                  };
                }),
              );
            assert.equal(amounts.length, 4);
            assert(
              amounts.every((value) => value.visible && value.fits),
              JSON.stringify({ width, theme, amounts }),
            );
          }
          if (
            [390, 768, 1440].includes(width) &&
            ["inicio", "oport", "divul", "relatorios"].includes(route)
          )
            await page.screenshot({
              path: path.join(out, `${route}-${width}-${theme}.png`),
              fullPage: true,
              animations: "disabled",
            });
          states++;
        }
      }
    }
    await page.setViewportSize({ width: 1280, height: 1000 });
    await page.reload();
    await page.waitForFunction(() => !!window.SocialMEIV22);
    await page.evaluate(() => go("/oport"));
    const op = page.frameLocator("#v iframe");
    await op.getByRole("button", { name: "Nova oportunidade", exact: true }).click();
    await op.locator("#client").selectOption({ index: 1 });
    await op.locator("#what").fill("Interesse demonstrativo de teste");
    await op.locator("#form button[type=submit]").click();
    await op.getByText("Interesse demonstrativo de teste", { exact: false }).first().waitFor();
    await page.evaluate(() => go("/divul"));
    const content = page.frameLocator("#v iframe");
    await content.locator("#d3 summary").click();
    await content.locator("#titulo").fill("Rascunho local V22");
    await content.locator("#d4 summary").click();
    await content.locator("body").evaluate(() => document.fonts.ready);
    const saveDraft = content.getByRole("button", { name: "Salvar rascunho", exact: true });
    await saveDraft.scrollIntoViewIfNeeded();
    // Playwright's iframe click offset omits the shell's CSS zoom. Use rendered
    // coordinates and verify the hit in both documents before the real mouse click.
    const pointer = await saveDraft.evaluate((button) => {
      const frame = window.frameElement;
      const bounds = frame.getBoundingClientRect();
      const rect = button.getBoundingClientRect();
      const x = rect.left + rect.width / 2;
      const y = rect.top + rect.height / 2;
      return {
        x: bounds.left + ((frame.clientLeft + x) * bounds.width) / frame.offsetWidth,
        y: bounds.top + ((frame.clientTop + y) * bounds.height) / frame.offsetHeight,
        hit: button.contains(document.elementFromPoint(x, y)),
      };
    });
    assert(pointer.hit, "The save button must receive the pointer inside the editor");
    assert(
      await page.evaluate(
        ({ x, y }) => document.elementFromPoint(x, y) === document.querySelector("#v iframe"),
        pointer,
      ),
      "The editor iframe must receive the pointer inside the app",
    );
    await page.mouse.click(pointer.x, pointer.y);
    await content
      .locator("#sst")
      .filter({ hasText: /^Rascunho salvo neste navegador\.$/ })
      .waitFor();
    await content.getByRole("tab", { name: "Rascunhos", exact: true }).click();
    await content.locator("#dg").getByText("Rascunho local V22", { exact: true }).waitFor();
    await page.evaluate(() => go("/negocio/clientes"));
    await page.getByRole("button", { name: "Novo cliente", exact: true }).click();
    assert(await page.locator("dialog[open]").isVisible());
    await page.keyboard.press("Escape");
    assert.equal(await page.locator("dialog[open]").count(), 0);
    await page.evaluate(() => {
      S.calm = true;
      applyTheme();
    });
    assert(await page.locator("html").evaluate((e) => e.classList.contains("calm")));
    const touchContext = await browser.newContext({
      viewport: { width: 390, height: 1000 },
      isMobile: true,
      hasTouch: true,
      reducedMotion: "reduce",
    });
    try {
      const touch = await touchContext.newPage();
      touch.on("pageerror", (e) => errors.push(e.message));
      await touch.route("**/*", (r) =>
        new URL(r.request().url()).origin === origin ? r.continue() : r.abort(),
      );
      await touch.goto(origin + "/frontend/socialmei-app.html");
      await touch.waitForFunction(() => !!window.SocialMEIV22);
      await touch.evaluate(() => document.fonts.ready);
      await touch.evaluate(() => go("/oport"));
      const mobile = touch.frameLocator("#v iframe");
      await mobile.getByRole("button", { name: "Nova oportunidade", exact: true }).tap();
      await mobile.locator("#client").selectOption({ index: 1 });
      await mobile.locator("#what").tap();
      await mobile.locator("#what").fill("Interesse por toque no celular");
      await mobile.locator("#form button[type=submit]").tap();
      await mobile.getByText("Interesse por toque no celular", { exact: false }).first().waitFor();
    } finally {
      await touchContext.close();
    }
    assert.deepEqual(errors, []);
    assert.deepEqual(external, []);
    assert.deepEqual(failed, [], `Failed browser scenarios: ${failed.join(", ")}`);
    fs.writeFileSync(
      path.join(out, "summary.json"),
      JSON.stringify({ states, entry, errors, external }, null, 2),
    );
    console.log(
      `V22: ${states} layout states, 5 entry flows, opportunity/draft/dialog/keyboard/reduced-motion checks passed.`,
    );
  } finally {
    await browser.close();
    await new Promise((r) => server.close(r));
  }
}
run().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
