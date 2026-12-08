const assert = require("node:assert/strict");
const { waitForViewportFit } = require("./v22-layout-ready.cjs");

module.exports = async (browser, origin) => {
  const page = await browser.newPage({ reducedMotion: "reduce", locale: "pt-BR" });
  const writes = [];
  const external = [];
  try {
    await page.addInitScript(() => localStorage.setItem("socialmei-auth-browser-scope", "91:17"));
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) {
        external.push(url.origin);
        return route.abort();
      }
      if (url.pathname.endsWith("/config.js")) {
        return route.fulfill({
          contentType: "text/javascript",
          body: 'const SOCIALMEI_CONFIG={auth:{mode:"remote",apiBaseUrl:"/api/v1"}};',
        });
      }
      if (!url.pathname.startsWith("/api/v1/")) return route.continue();
      if (route.request().method() !== "GET") {
        writes.push(url.pathname);
        return route.fulfill({ status: 405 });
      }
      const fixtures = {
        "/auth/session": {
          usuario: { id: 91, nome: "Teste", email: "teste@example.test" },
          negocio: { id: 17, nome: "Negócio fictício", slug: "fixture", configuracao: {} },
          papel: "owner",
          csrf_token: "a".repeat(64),
        },
        "/auth/preferences": { preferences: {}, revision: 0 },
        "/workspace-profile": { profile: {} },
      };
      return route.fulfill({ json: fixtures[url.pathname.slice(7)] || [] });
    });
    await page.goto(origin + "/frontend/socialmei-app.html#/automacoes");
    await page.evaluate(async () => window.SocialMEIV22.ready);
    await page.getByRole("heading", { name: "Automações", exact: true }).waitFor();

    for (const width of [320, 360, 390]) {
      for (const theme of ["light", "dark"]) {
        await page.setViewportSize({ width, height: 960 });
        await page.evaluate((selected) => {
          S.theme = selected;
          applyTheme();
        }, theme);
        await waitForViewportFit(page);
        const readable = await page.locator(".au74-dl > dt, .au74-dl > dd").evaluateAll((cells) =>
          cells.map((cell) => {
            const range = document.createRange();
            range.selectNodeContents(cell);
            const box = cell.getBoundingClientRect();
            const fragments = Array.from(range.getClientRects()).filter((rect) => rect.width > 0);
            return (
              fragments.length > 0 &&
              fragments.every((rect) => rect.left >= box.left - 1 && rect.right <= box.right + 1)
            );
          }),
        );
        assert.equal(readable.length, 6);
        assert(readable.every(Boolean), `Unreadable routine labels at ${width}/${theme}`);
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      }
    }
    await page.getByRole("button", { name: "Testar rotina" }).click();
    await page.getByText("Nada foi enviado.", { exact: true }).waitFor();
    assert(
      await page
        .getByRole("note", { name: "O que funciona hoje" })
        .getByText("Indisponível", { exact: true })
        .isVisible(),
    );
    assert.deepEqual(writes, []);
    assert.deepEqual(external, []);
    return "Automações: rótulos legíveis em 320/360/390 claro/escuro; simulação sem execuções ou envios.";
  } finally {
    await page.close();
  }
};
