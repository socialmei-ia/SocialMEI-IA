const assert = require("node:assert/strict");

module.exports = async function (browser, origin) {
  for (const width of [390, 1440]) {
    const context = await browser.newContext({ viewport: { width, height: 860 }, reducedMotion: "reduce" });
    try {
      const page = await context.newPage(), errors = [];
      const identity = {
        usuario: { id: 91, nome: "Teste", email: "teste@example.test" },
        negocio: { id: 17, nome: "Agenda", slug: "fixture", configuracao: {} },
        papel: "owner", csrf_token: "a".repeat(64),
      };
      const eventTime = new Date();
      eventTime.setHours(12, 30, 0, 0);
      let appointmentsAvailable = true;
      page.on("pageerror", (error) => errors.push(error.message));
      await page.addInitScript(() => localStorage.setItem("socialmei-auth-browser-scope", "91:17"));
      await page.route("**/*", async (route) => {
        const url = new URL(route.request().url());
        if (url.origin !== origin) return route.abort();
        if (url.pathname.endsWith("/config.js"))
          return route.fulfill({ contentType: "text/javascript",
            body: 'const SOCIALMEI_CONFIG={auth:{mode:"remote",apiBaseUrl:"/api/v1"}};' });
        if (!url.pathname.startsWith("/api/v1/")) return route.continue();
        assert.equal(route.request().method(), "GET", url.pathname);
        const due = { id: 1, descricao: "Recebível de teste", pessoa: "Cliente de teste", tipo: "receita",
          status: "aberto", vencimento: "2020-01-10", valor: 100, liquidado_parcial: 20 };
        const dated = { id: "test", scheduled_for: eventTime.toISOString(), status: "pending" };
        if (url.pathname === "/api/v1/agenda/appointments" && !appointmentsAvailable)
          return route.fulfill({ status: 503, json: { detail: "Agenda indisponível." } });
        const fixtures = {
          "/auth/session": identity, "/auth/preferences": { preferences: {}, revision: 0 },
          "/workspace-profile": { profile: {} }, "/message-enrichment/capabilities": { mode: "disabled" },
          "/financeiro": [due],
          "/vendas": [{ id: 10, item: "Pedido", quantidade: 1, cliente: "Cliente antigo", data: "2020-01-02", status: "Pendente", valor: 500 }],
          "/agenda": { items: [{ ...dated, title: "Lembrete real do teste" }] },
          "/agenda/appointments": { items: [{ ...dated, service_name: "Serviço real do teste" }] },
        };
        return route.fulfill({ json: fixtures[url.pathname.slice(7)] || [] });
      });
      await page.goto(origin + "/frontend/socialmei-app.html#/inicio");
      await page.waitForFunction(() => window.SocialMEIv76 && window.SocialMEILia);
      const data = await page.evaluate(async () => {
        const daily = window.SocialMEIv76;
        await window.SocialMEIV22.ready;
        const schedule = await daily.readAgenda();
        return { phase: schedule.phase, titles: schedule.rows.map(({ a }) => a[2]),
          tasks: daily.collect().map(({ title, detail }) => ({ title, detail })), pulse: daily.ui.pulse() };
      });
      assert.equal(data.phase, "ready");
      assert.deepEqual(data.titles, ["Lembrete real do teste", "Serviço real do teste"]);
      assert.match(data.tasks.find(({ title }) => title === "Recebível de teste").detail, /80,00.*Venceu em 10\/01\/2020/);
      assert.doesNotMatch(data.tasks.find(({ title }) => title === "Conferir venda de Cliente").detail, /atrasad/i);
      assert.equal(data.pulse.rec, 80);
      assert(!data.tasks.some(({ title }) => title.includes("DAS")));
      await page.evaluate(async () => { SocialMEILia.open(); await SocialMEILia.ask("Agenda de hoje"); });
      await page.locator(".lia-panel").getByText("Serviço real do teste", { exact: true }).waitFor();
      appointmentsAvailable = false;
      assert.equal(await page.evaluate(async () => (await SocialMEIv76.readAgenda(true)).phase), "partial");
      await page.evaluate(async () => SocialMEILia.ask("Agenda de hoje"));
      await page.locator(".lia-panel").getByText("Parte da Agenda não pôde ser consultada.", { exact: true }).waitFor();

      const rail = page.locator(".lia-panel .lia-chips");
      await rail.evaluate((element) => { element.style.width = "130px"; element.scrollLeft = 0; });
      await rail.hover();
      await page.mouse.wheel(0, 100);
      await page.waitForFunction(() => document.querySelector(".lia-panel .lia-chips").scrollLeft > 0);
      const wheel = await rail.evaluate((element) => {
        element.scrollLeft = element.scrollWidth;
        const fire = (x, y) => element.dispatchEvent(new WheelEvent("wheel", {
          bubbles: true, cancelable: true, deltaX: x, deltaY: y,
        }));
        return { end: fire(0, 100), touchpad: fire(-40, 5), reverse: fire(0, -100) };
      });
      assert.deepEqual(wheel, { end: true, touchpad: true, reverse: false });
      assert.deepEqual(errors, []);
    } finally {
      await context.close();
    }
  }
  console.log("P0: coordinated Agenda reads, partial data, actual financial due dates and wheel passed at two widths.");
};
