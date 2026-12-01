const assert = require("node:assert/strict");

module.exports = async function (browser, origin) {
  for (const width of [390, 1440]) {
    const context = await browser.newContext({
      viewport: { width, height: 1000 },
      reducedMotion: "reduce",
    });
    try {
      const page = await context.newPage();
      const errors = [];
      const writes = [];
      let workspace = 10;
      let role = "owner";
      let services = 0;
      let statusError = false;
      let delayed;
      let statusReads = 0;
      page.on("pageerror", (error) => errors.push(error.message));
      await page.route("**/*", async (route) => {
        const request = route.request();
        const url = new URL(request.url());
        if (url.origin !== origin) return route.abort();
        if (url.pathname.endsWith("/config.js"))
          return route.fulfill({
            contentType: "text/javascript",
            body: 'const SOCIALMEI_CONFIG={auth:{mode:"remote",apiBaseUrl:"/api/v1"}};',
          });
        if (!url.pathname.startsWith("/api/v1/")) return route.continue();
        if (request.method() !== "GET") writes.push(url.pathname);
        const identity = {
          usuario: { id: 1, nome: "Pessoa Teste", email: "teste@example.test" },
          negocio: {
            id: workspace,
            slug: "teste-" + workspace,
            nome: "Negocio " + workspace,
            configuracao: {},
          },
          papel: role,
          csrf_token: "a".repeat(64),
        };
        if (url.pathname === "/api/v1/onboarding/status") {
          statusReads++;
          if (delayed) await delayed;
          if (statusError)
            return route.fulfill({ status: 503, json: { detail: "Consulta indisponivel." } });
          return route.fulfill({
            json: {
              workspace_id: workspace,
              profile_complete: true,
              profile_problem: false,
              offers: workspace === 10 ? ["services"] : ["products"],
              counts: {
                customers: 0,
                products: 0,
                services,
                resources: 0,
                appointments_created: 0,
                valid_sales: 0,
              },
            },
          });
        }
        const fixtures = {
          "/api/v1/auth/session": identity,
          "/api/v1/auth/preferences": { preferences: {}, revision: 0 },
          "/api/v1/workspace-profile": { profile: null },
          "/api/v1/message-enrichment/capabilities": { mode: "disabled" },
        };
        return route.fulfill({ json: fixtures[url.pathname] || [] });
      });

      const app = origin + "/frontend/socialmei-app.html";
      await page.goto(app + "#/inicio");
      await page.waitForFunction(() => window.SocialMEIBusinessStart);
      const panel = page.locator("[data-business-start]");
      const service = panel.getByRole("listitem").filter({ hasText: /ativo com dura/ });
      const serviceLink = service.getByRole("link", { name: /Gerenciar servi/ });
      await serviceLink.waitFor();
      assert.equal(await service.getAttribute("data-state"), "pending");
      const progress = panel.getByRole("progressbar");
      assert.equal(await progress.getAttribute("aria-valuenow"), "1");
      const refresh = panel.getByRole("button", { name: "Atualizar primeiros passos" });

      services = 1;
      let release;
      delayed = new Promise((resolve) => (release = resolve));
      await refresh.click();
      assert.equal(await panel.getAttribute("aria-busy"), "true");
      assert(await refresh.isDisabled());
      release();
      delayed = null;
      await service.getByText("Registrado", { exact: true }).waitFor();
      assert.equal(await progress.getAttribute("aria-valuenow"), "2");

      statusError = true;
      await refresh.click();
      await panel.getByRole("status").filter({ hasText: "Consulta indisponivel" }).waitFor();
      assert.equal(await panel.getByRole("listitem").count(), 0);
      statusError = false;
      await refresh.click();
      await serviceLink.click();
      await page.waitForURL("**#/agenda");
      await panel.waitFor({ state: "detached" });

      await page.goto(app + "#/inicio");
      await panel.getByRole("button", { name: "Configurar depois" }).click();
      await panel.waitFor({ state: "detached" });
      await page.reload();
      await page.waitForFunction(() => window.SocialMEIBusinessStart);
      assert.equal(await panel.count(), 0);

      workspace = 20;
      await page.reload();
      const stock = panel.getByRole("link", { name: "Abrir produtos e estoque", exact: false });
      await stock.waitFor();
      assert.equal(await service.count(), 0);
      await stock.click();
      await page.waitForURL("**#/negocio/produtos");

      role = "viewer";
      const beforeViewer = statusReads;
      await page.goto(app + "?viewer=1#/inicio");
      await page.waitForFunction(() => window.SocialMEIBusinessStart);
      assert.equal(await panel.count(), 0);
      assert.equal(statusReads, beforeViewer);
      assert.deepEqual(writes, []);
      assert.deepEqual(errors, []);
    } finally {
      await context.close();
    }
  }
};
