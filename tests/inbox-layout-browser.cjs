const assert = require("node:assert/strict");
module.exports = async (browser, origin) => {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
    reducedMotion: "reduce",
  });
  const page = await context.newPage(),
    errors = [],
    writes = [],
    external = [];
  const identity = {
    usuario: { id: 91, nome: "Teste", email: "test@example.test" },
    negocio: { id: 17, nome: "Teste", slug: "test", configuracao: {} },
    papel: "owner",
    csrf_token: "a".repeat(64),
  };
  const messages = [
    { id: 1, text: "Olá, quero um orçamento.", occurred_at: "2026-11-12T12:00:00Z" },
    { id: 2, text: "Posso retirar amanhã?", occurred_at: "2026-11-12T12:01:00Z" },
    { id: 3, text: "Outro dia", occurred_at: "2026-11-13T12:01:00Z" },
  ];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.addInitScript(() => {
    localStorage.setItem("socialmei-auth-browser-scope", "91:17");
    localStorage.setItem("smei-v63-cols", '{"cl":410,"cx":320}');
    localStorage.setItem("smei-v22-account:91:18:smei-v63-cols", '{"cl":440,"cx":320}');
  });
  await page.route("**/*", (route) => {
    const req = route.request(),
      url = new URL(req.url()),
      path = url.pathname.replace("/api/v1", "");
    if (url.origin !== origin) {
      external.push(url.origin);
      return route.abort();
    }
    if (url.pathname.endsWith("/config.js"))
      return route.fulfill({
        contentType: "text/javascript",
        body: 'const SOCIALMEI_CONFIG={auth:{mode:"remote",apiBaseUrl:"/api/v1"}};',
      });
    if (!url.pathname.startsWith("/api/v1/")) return route.continue();
    if (req.method() !== "GET") writes.push(path);
    if (path === "/auth/session") return route.fulfill({ json: identity });
    if (path === "/auth/preferences")
      return route.fulfill({ json: { preferences: {}, revision: 0 } });
    if (path === "/workspace-profile") return route.fulfill({ json: { profile: {} } });
    if (path === "/message-enrichment/capabilities")
      return route.fulfill({ json: { mode: "disabled", waha_inbox: true } });
    if (path === "/message-enrichment/conversations")
      return route.fulfill({
        json: {
          workspace_id: 17,
          items: [
            {
              id: 1,
              revision: 1,
              channel: "whatsapp",
              origin: "waha",
              contact_name: "Contato de teste",
              account_ref: "waha:test",
              messages,
            },
          ],
        },
      });
    if (path === "/message-enrichment/conversations/1/customer")
      return route.fulfill({
        json: { conversation_id: 1, revision: 0, cliente_id: null, customer: null },
      });
    return route.fulfill({ json: [] });
  });
  async function ready() {
    await page.locator(".ct .bb", { hasText: messages[0].text }).waitFor();
  }
  try {
    await page.goto(origin + "/frontend/socialmei-app.html#/caixa/me-1");
    await ready();
    const history = page.getByRole("log", { name: "Mensagens com Contato de teste" });
    assert.equal(await history.locator(".cx79-day").count(), 2);
    assert.deepEqual(
      await history
        .locator(".cx4-m")
        .evaluateAll((rows) =>
          rows.map((row) => [row.classList.contains("cx4-f"), row.classList.contains("cx4-l")]),
        ),
      [
        [true, false],
        [false, true],
        [true, true],
      ],
      "Messages group within calendar days",
    );
    const separator = page.getByRole("separator", {
      name: "Ajustar largura da lista de conversas",
    });
    await separator.waitFor();
    const initial = Number(await separator.getAttribute("aria-valuenow"));
    assert.equal(initial, 336, "Local mode and other workspace settings stay separate");
    await separator.press("ArrowRight");
    assert.equal(Number(await separator.getAttribute("aria-valuenow")), initial + 16);
    assert.equal(
      await page.evaluate(
        () => JSON.parse(localStorage.getItem("smei-v22-account:91:17:smei-v63-cols")).cl,
      ),
      initial + 16,
    );
    await page.reload();
    await ready();
    await separator.waitFor();
    assert.equal(Number(await separator.getAttribute("aria-valuenow")), initial + 16);
    await separator.press("Home");
    assert.equal(Number(await separator.getAttribute("aria-valuenow")), initial);
    const screenshots = require("node:path").resolve(__dirname, "../test-results/inbox-layout");
    require("node:fs").mkdirSync(screenshots, { recursive: true });
    for (const width of [1440, 1280, 1024, 768, 390]) {
      await page.setViewportSize({ width, height: 1000 });
      await require("./v22-layout-ready.cjs").waitForViewportFit(page);
      if (width <= 900 && (await page.locator(".cxback").isVisible())) {
        await page.locator(".cxback").click();
        await require("./v22-layout-ready.cjs").waitForViewportFit(page);
      }
      for (const theme of ["light", "dark"]) {
        await page.evaluate((theme) => {
          document.documentElement.dataset.theme = theme;
        }, theme);
        const overflow = await page.evaluate(() =>
          [...document.querySelectorAll("body *")]
            .filter((el) => el.getBoundingClientRect().right > innerWidth + 1)
            .slice(0, 12)
            .map(
              (el) =>
                `${el.tagName}.${el.className}: ${Math.round(el.getBoundingClientRect().right)}`,
            ),
        );
        assert.equal(
          await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1),
          false,
          `${width}/${theme} overflow: ${overflow.join(", ")}`,
        );
        const back = page.getByRole("link", { name: "Voltar para a caixa", exact: true });
        assert.equal(await back.isVisible(), width <= 900);
        if (width > 900) {
          assert(await page.getByRole("region", { name: "Conversas", exact: true }).isVisible());
        }
        if (width === 390) {
          assert.equal(await separator.count(), 0, "Desktop dividers are hidden on mobile");
          assert(
            (await history.boundingBox()).height >= 160,
            "History retains a usable reading area",
          );
          const more = page.getByRole("button", { name: "Mais ações da conversa" });
          await page.keyboard.press("Tab");
          await more.focus();
          assert(await more.evaluate((el) => el.matches(":focus-visible")));
          await more.press("ArrowDown");
          const search = page.getByRole("menuitem", { name: "Buscar nas mensagens" });
          await search.waitFor();
          const menuItems = page.getByRole("menuitem");
          for (let step = 0; step < (await menuItems.count()); step++) {
            if (await search.evaluate((item) => item === document.activeElement)) break;
            await page.keyboard.press("ArrowDown");
          }
          assert(await search.evaluate((item) => item === document.activeElement));
          await page.keyboard.press("Escape");
          await search.waitFor({ state: "hidden" });
          await page.waitForFunction(
            () => document.activeElement?.getAttribute("aria-label") === "Mais ações da conversa",
          );
        }
        await page.screenshot({
          path: require("node:path").join(screenshots, `${width}-${theme}.png`),
        });
      }
    }
    assert.deepEqual(writes, [], "Presentation controls never write to the API");
    assert.deepEqual(errors, []);
    assert.deepEqual(external, []);
  } finally {
    await context.close();
  }
  return "Inbox layout: keyboard sizing, persisted width and reset, native grouping and responsive keyboard controls passed (controlled API).";
};
