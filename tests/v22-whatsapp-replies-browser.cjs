/* Native inbox with synthetic API and provider receipts. No external network. */
const assert = require("node:assert/strict");
module.exports = async (browser, origin, options = {}) => {
  let cases = 0;
  for (const mode of options.modes || [
    "disabled",
    "confirmed",
    "uncertain",
    "lost-create",
    "lost-create-reload",
    "lost-send",
    "storage-blocked",
    "viewer",
    "after-menu",
    "polling-draft",
  ])
    for (const width of [390, 1440]) {
      const context = await browser.newContext({
        viewport: { width, height: 1000 },
        reducedMotion: "reduce",
      });
      const page = await context.newPage(),
        errors = [],
        external = [],
        creates = [],
        sends = [];
      let jobs = [],
        lostCreate = false;
      const identity = {
        usuario: { id: 91, nome: "Operador", email: "operator@example.test" },
        negocio: { id: 17, nome: "Negócio fictício", slug: "synthetic", configuracao: {} },
        papel: mode === "viewer" ? "viewer" : "owner",
        csrf_token: "a".repeat(64),
      };
      const incoming = {
        id: 1,
        revision: 1,
        channel: "whatsapp",
        origin: "waha",
        contact_name: "Contato autorizado fictício",
        messages: [{ id: 11, text: "Qual o preço?", occurred_at: "2026-10-31T09:00:00Z" }],
      };
      if (mode === "after-menu")
        incoming.messages.push({
          id: "wa-bot-synthetic",
          text: "Menu confirmado\n\n1 - Produtos",
          direction: "outgoing",
          provider: "waha",
          occurred_at: "2026-10-31T09:00:01Z",
        });
      await page.addInitScript(() => localStorage.setItem("socialmei-auth-browser-scope", "91:17"));
      if (mode === "storage-blocked")
        await page.addInitScript(() => {
          const write = Storage.prototype.setItem;
          Storage.prototype.setItem = function (key, value) {
            if (String(key).startsWith("socialmei-whatsapp-reply-pending-v1:"))
              throw Error("Armazenamento indisponível");
            return write.call(this, key, value);
          };
        });
      page.on("pageerror", (error) => errors.push(error.message));
      await page.route("**/*", async (route) => {
        const request = route.request(),
          url = new URL(request.url());
        if (url.origin !== origin) {
          external.push(url.hostname);
          return route.abort();
        }
        if (url.pathname.endsWith("/config.js"))
          return route.fulfill({
            contentType: "text/javascript",
            body: 'const SOCIALMEI_CONFIG={auth:{mode:"remote",apiBaseUrl:"/api/v1"}};',
          });
        if (!url.pathname.startsWith("/api/v1/")) return route.continue();
        const path = url.pathname.replace("/api/v1", "");
        if (path === "/auth/session") return route.fulfill({ json: identity });
        if (path === "/auth/preferences")
          return route.fulfill({
            json: { preferences: { theme: width === 390 ? "dark" : "light" }, revision: 0 },
          });
        if (path === "/workspace-profile") return route.fulfill({ json: { profile: {} } });
        if (path === "/message-enrichment/capabilities")
          return route.fulfill({ json: { mode: "disabled", workspace_id: 17, waha_inbox: true } });
        if (path === "/message-enrichment/conversations")
          return route.fulfill({ json: { workspace_id: 17, items: [incoming] } });
        if (path === "/whatsapp/replies" && request.method() === "GET") {
          assert.equal(url.searchParams.get("conversation_id"), "1");
          return route.fulfill({ json: { items: jobs, send_enabled: mode !== "disabled" } });
        }
        if (path === "/whatsapp/replies" && request.method() === "POST") {
          assert.equal(request.headers()["x-socialmei-csrf"], "a".repeat(64));
          assert.equal(request.headers()["x-socialmei-identity"], "91:17");
          const payload = request.postDataJSON();
          assert.deepEqual(Object.keys(payload).sort(), [
            "operation_id",
            "source_message_id",
            "text",
          ]);
          assert.equal(payload.source_message_id, 11);
          creates.push(payload);
          if (!jobs.length)
            jobs = [
              {
                id: payload.operation_id,
                source_message_id: 11,
                conversation_id: 1,
                text: payload.text,
                status: "draft",
                provider_message_id: null,
                created_at: "2026-10-31T10:00:00Z",
                finished_at: null,
              },
            ];
          if (mode.startsWith("lost-create") && !lostCreate) {
            lostCreate = true;
            return route.abort();
          }
          return route.fulfill({ status: 201, json: jobs[0] });
        }
        if (path.endsWith("/send") && request.method() === "POST") {
          assert.equal(request.headers()["x-socialmei-csrf"], "a".repeat(64));
          assert.deepEqual(request.postDataJSON(), {});
          sends.push(path);
          jobs[0] = {
            ...jobs[0],
            status: mode === "uncertain" ? "uncertain" : "confirmed",
            provider_message_id: mode === "uncertain" ? null : "synthetic-waha-receipt",
            finished_at: "2026-10-31T10:01:00Z",
          };
          if (mode === "lost-send") return route.abort();
          return route.fulfill({ json: jobs[0] });
        }
        assert.equal(request.method(), "GET", "unexpected write: " + path);
        return route.fulfill({ json: [] });
      });
      try {
        if (mode === "polling-draft") await page.clock.install();
        await page.goto(origin + "/frontend/socialmei-app.html#/caixa/me-1");
        await page.locator('[data-wa-replies][aria-busy="false"]').waitFor();
        const prepare = page.getByRole("button", { name: "Preparar resposta", exact: true });
        const review = page.getByRole("button", { name: "Revisar e enviar", exact: true });
        if (mode === "viewer") {
          assert.equal(await page.locator("#ta").isDisabled(), true);
          assert.equal(await prepare.isDisabled(), true);
          assert.equal(creates.length, 0);
        } else {
          if (mode === "polling-draft") {
            const draft = "Resposta parcialmente escrita";
            await page.locator("#ta").fill(draft);
            await page.locator("#ta").evaluate((input) => input.setSelectionRange(4, 12));
            incoming.messages.push({
              id: 12,
              text: "Nova pergunta recebida",
              occurred_at: "2026-10-31T09:00:01Z",
            });
            await page.clock.fastForward(30001);
            await page.waitForFunction(() =>
              window.SocialMEIV22?.conversation("me-1").messages.some(
                (message) => message.id === 12,
              ),
            );
            const latest = page.locator(".ct .ms .bb", { hasText: "Nova pergunta recebida" });
            assert.equal(await latest.count(), 0, "The thread is redrawn after typing ends");
            assert.equal(await page.locator("#ta").inputValue(), draft);
            assert.equal(
              await page.locator("#ta").evaluate((input) => input === document.activeElement),
              true,
              "An incoming message must not interrupt the operator typing a manual reply",
            );
            assert.deepEqual(
              await page
                .locator("#ta")
                .evaluate((input) => [input.selectionStart, input.selectionEnd]),
              [4, 12],
            );
            await page.locator("#ta").blur();
            await page.clock.fastForward(6001);
            await latest.waitFor();
            assert.equal(await page.locator("#ta").inputValue(), draft);
            assert.equal(creates.length, 0);
            assert.equal(sends.length, 0);
            assert.deepEqual(errors, []);
            assert.deepEqual(external, []);
            cases++;
            continue;
          }
          await page.locator("#ta").fill("O produto custa R$ 25. <script>teste</script>");
          await prepare.click();
          if (mode === "storage-blocked") {
            await page.getByText("Armazenamento indisponível", { exact: true }).waitFor();
            assert.equal(creates.length, 0);
            assert.equal(sends.length, 0);
            assert.deepEqual(errors, []);
            assert.deepEqual(external, []);
            cases++;
            continue;
          }
          if (mode === "lost-create-reload") {
            await page.getByText(/A mesma operação será usada/).waitFor();
            await page.reload();
            await page.locator('[data-wa-replies][aria-busy="false"]').waitFor();
            assert.equal(await page.locator("#ta").inputValue(), jobs[0].text);
            await review.waitFor();
            assert.equal(await prepare.count(), 0);
            assert.equal(creates.length, 1);
          }
          if (mode === "lost-create") {
            await page.getByText(/A mesma operação será usada/).waitFor();
            await page.getByRole("button", { name: "Recuperar registro", exact: true }).click();
            await review.waitFor();
            assert.equal(creates.length, 2);
            assert.deepEqual(creates[0], creates[1]);
          }
          if (mode !== "lost-create-reload")
            await page
              .getByText(
                "Rascunho salvo no servidor e bot pausado. Nenhuma mensagem foi enviada.",
                {
                  exact: true,
                },
              )
              .waitFor({ timeout: mode === "after-menu" ? 2000 : 30000 });
          await review.click();
          const dialog = page.getByRole("dialog", { name: "Revisar antes de enviar" });
          const send = dialog.getByRole("button", { name: "Confirmar envio", exact: true });
          assert.equal(sends.length, 0);
          if (mode === "disabled") {
            assert.equal(await send.isDisabled(), true);
            await page.keyboard.press("Escape");
            assert.equal(sends.length, 0);
          } else {
            await send.click();
            const outcome =
              mode === "lost-send"
                ? "Resultado não confirmado"
                : mode === "uncertain"
                  ? "Resultado incerto"
                  : "Aceita para envio";
            await dialog.getByText(outcome, { exact: true }).waitFor();
            assert.equal(await send.count(), 0);
            await dialog.getByRole("button", { name: "Fechar", exact: true }).click();
            if (mode === "lost-send")
              await page
                .getByRole("button", {
                  name: "Atualizar respostas e situação do envio",
                  exact: true,
                })
                .click();
            await page.locator('[data-wa-replies][aria-busy="false"]').waitFor();
            await page.reload();
            await page.locator('[data-wa-replies][aria-busy="false"]').waitFor();
            await page.getByRole("button", { name: /Abrir histórico de respostas/ }).click();
            await page
              .getByRole("dialog")
              .getByRole("button", { name: /O produto custa R/ })
              .click();
            await page.getByRole("button", { name: "Nova resposta", exact: true }).waitFor();
            assert.equal(await review.count(), 0);
            assert.equal(sends.length, 1);
            if (mode !== "uncertain")
              await page
                .locator(".ct .ms .m.sm")
                .filter({ hasText: "Aceita para envio · entrega não verificada" })
                .last()
                .waitFor();
          }
          assert.equal(
            await page
              .locator("script")
              .filter({ hasText: /^teste$/ })
              .count(),
            0,
          );
        }
        assert.deepEqual(errors, []);
        assert.deepEqual(external, []);
        assert.equal(
          await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
          true,
        );
        cases++;
      } finally {
        await context.close();
      }
    }
  return { cases, external_messages_sent: 0, provider: "synthetic" };
};
