/* Synthetic transport; real native inbox composer, review and receipt. */
const assert = require("node:assert/strict");
module.exports = async function (browser, origin, options = {}) {
  for (const mode of options.modes || ["disabled", "confirmed", "uncertain", "changed"])
    for (const width of [1440, 390])
      for (const theme of ["light", "dark"]) {
        const context = await browser.newContext({
            viewport: { width, height: 1000 },
            reducedMotion: "reduce",
          }),
          page = await context.newPage();
        const errors = [],
          external = [],
          writes = [];
        let jobs = [],
          runs = 0,
          menuState = "menu",
          approvedRevision = null;
        const identity = {
          usuario: { id: 91, nome: "Operador", email: "operator@example.test" },
          negocio: { id: 17, nome: "Negócio fictício", slug: "synthetic", configuracao: {} },
          papel: "owner",
          csrf_token: "a".repeat(64),
        };
        const incoming = {
          id: 1,
          revision: 1,
          channel: "instagram",
          origin: "instagram",
          contact_name: "Contato Instagram teste",
          messages: [
            { id: 11, text: "Gostaria de saber o prazo.", occurred_at: "2026-10-27T09:00:00Z" },
          ],
        };
        if (options.autoMenu)
          incoming.messages.push({
            id: "ig-menu-fixture",
            text: "Menu automático confirmado",
            occurred_at: "2026-10-27T09:00:01Z",
            direction: "outgoing",
            provider: "instagram",
          });
        await page.addInitScript(() =>
          localStorage.setItem("socialmei-auth-browser-scope", "91:17"),
        );
        page.on("pageerror", (error) => errors.push(error.message));
        await page.route("**/*", (route) => {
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
          const p = url.pathname.replace("/api/v1", "");
          if (p === "/auth/session") return route.fulfill({ json: identity });
          if (p === "/auth/preferences")
            return route.fulfill({ json: { preferences: { theme }, revision: 0 } });
          if (p === "/workspace-profile") return route.fulfill({ json: { profile: {} } });
          if (p === "/message-enrichment/capabilities")
            return route.fulfill({
              json: { mode: "disabled", workspace_id: 17, instagram_inbox: true },
            });
          if (p === "/message-enrichment/conversations")
            return route.fulfill({ json: { workspace_id: 17, items: [incoming] } });
          if (p === "/integrations/readiness")
            return route.fulfill({
              json: {
                instagram: {
                  oauth_available: true,
                  reply_preparation_available: true,
                  incoming_available: true,
                  send_enabled: mode !== "disabled",
                  auto_menu_available: !!options.autoMenu,
                },
              },
            });
          if (p === "/instagram/meta/status")
            return route.fulfill({ json: { status: "connected", credential_available: true } });
          if (p === "/instagram/direct/jobs" && request.method() === "GET")
            return route.fulfill({ json: { items: jobs } });
          if (p === "/instagram/menu/conversations/1/status")
            return route.fulfill({ json: { state: menuState } });
          if (
            p === "/instagram/menu/conversations/1/pause" ||
            p === "/instagram/menu/conversations/1/resume"
          ) {
            assert.equal(request.method(), "POST");
            menuState = p.endsWith("/pause") ? "human" : "menu";
            return route.fulfill({ status: 204 });
          }
          if (p.startsWith("/instagram/direct/") && request.method() === "POST") {
            writes.push(p);
            assert.equal(request.headers()["x-socialmei-csrf"], "a".repeat(64));
            assert.equal(request.headers()["x-socialmei-identity"], "91:17");
            if (p === "/instagram/direct/jobs") {
              menuState = "human";
              assert.equal(request.postDataJSON().source_message_id, 11);
              jobs = [
                {
                  id: "11111111-1111-4111-8111-111111111111",
                  conversation_id: 1,
                  source_message_id: 11,
                  text: request.postDataJSON().text,
                  revision: 1,
                  status: "draft",
                  attempts: 0,
                  provider_message_id: null,
                  created_at: "2026-10-27T10:00:00Z",
                  updated_at: "2026-10-27T10:00:00Z",
                },
              ];
            } else if (p.endsWith("/approve")) {
              approvedRevision = request.postDataJSON().expected_revision;
              if (mode === "changed" && approvedRevision !== jobs[0].revision)
                return route.fulfill({
                  status: 409,
                  json: { detail: "Rascunho alterado; revise novamente." },
                });
              if (mode !== "changed") assert.equal(approvedRevision, 1);
              jobs[0].status = "approved";
            } else if (p.endsWith("/run")) {
              assert.equal(request.postDataJSON().expected_revision, 1);
              runs++;
              jobs[0].status = mode;
              jobs[0].attempts = 1;
              if (mode === "confirmed") jobs[0].provider_message_id = "synthetic-provider-message";
            } else throw Error("Unexpected mutation");
            return route.fulfill({ json: jobs[0] });
          }
          assert.equal(request.method(), "GET");
          return route.fulfill({ json: [] });
        });
        try {
          if (options.pollingDraft) await page.clock.install();
          await page.goto(origin + "/frontend/socialmei-app.html#/caixa/me-1");
          await page.getByRole("button", { name: "Preparar resposta", exact: true }).waitFor();
          if (options.pollingDraft) {
            const draft = "Resposta Instagram parcialmente escrita";
            await page.locator("#ta").fill(draft);
            await page.locator("#ta").evaluate((input) => input.setSelectionRange(3, 10));
            incoming.messages.push({
              id: 12,
              text: "Novo Direct recebido",
              occurred_at: "2026-10-27T09:00:02Z",
            });
            await page.clock.fastForward(30001);
            await page.locator(".ct .ms .bb", { hasText: "Novo Direct recebido" }).waitFor();
            await page.clock.fastForward(32);
            assert.equal(await page.locator("#ta").inputValue(), draft);
            assert.equal(
              await page.locator("#ta").evaluate((input) => input === document.activeElement),
              true,
            );
            assert.deepEqual(
              await page
                .locator("#ta")
                .evaluate((input) => [input.selectionStart, input.selectionEnd]),
              [3, 10],
            );
            assert.equal(writes.length, 0);
            assert.equal(runs, 0);
            assert.deepEqual(errors, []);
            assert.deepEqual(external, []);
            continue;
          }
          if (options.autoMenu) {
            await require("./v22-layout-ready.cjs").waitForViewportFit(page);
            const controls = await page.locator("[data-ig-menu] button").evaluateAll((buttons) =>
              buttons.map((button) => {
                const box = button.getBoundingClientRect();
                return { height: box.height, right: box.right, viewport: innerWidth };
              }),
            );
            assert.equal(controls.length, 2);
            assert(controls.every((box) => box.height >= 44 && box.right <= box.viewport + 1));
            assert.match(
              await page.locator(".ct").innerText(),
              /Preparar uma resposta manual pausa o menu/,
            );
            await page
              .getByText("Menu automático ativo nesta conversa.", { exact: true })
              .waitFor();
            await page.getByRole("button", { name: "Assumir atendimento", exact: true }).click();
            await page
              .getByText("Atendimento humano ativo. O menu está pausado.", { exact: true })
              .waitFor();
            await page.getByRole("button", { name: "Retomar menu", exact: true }).click();
            await page
              .getByText("Menu automático ativo nesta conversa.", { exact: true })
              .waitFor();
          }
          await page.locator("#ta").fill("Prazo confirmado: cinco dias úteis.");
          await page.getByRole("button", { name: "Preparar resposta", exact: true }).click();
          await page
            .getByText("Rascunho salvo no servidor. Nenhuma mensagem foi enviada.", { exact: true })
            .waitFor();
          await page.locator('[data-ig-reply][aria-busy="false"]').waitFor();
          const fs = require("node:fs"),
            path = require("node:path");
          const out = path.join(__dirname, "../test-results/instagram-direct");
          fs.mkdirSync(out, { recursive: true });
          if (mode === "disabled") {
            await page.locator("[data-ig-reply]").scrollIntoViewIfNeeded();
            await page.screenshot({
              path: path.join(out, `${width}-${theme}.png`),
              fullPage: true,
            });
          }
          assert.equal(writes.length, 1);
          assert.equal(runs, 0);
          await page.getByRole("button", { name: "Revisar e enviar", exact: true }).click();
          const dialog = page.getByRole("dialog", { name: "Revisar antes de enviar" });
          await dialog.waitFor();
          const send = dialog.getByRole("button", {
            name: "Confirmar envio",
            exact: true,
          });
          if (mode === "disabled") {
            assert(await send.isDisabled());
            await page.keyboard.press("Escape");
            assert.equal(runs, 0);
          } else if (mode === "changed") {
            jobs = [{ ...jobs[0], text: "Texto alterado em outra sessão.", revision: 2 }];
            // Reproduce an asynchronous refresh while the original review stays open.
            await Promise.all([
              page.waitForResponse(
                (r) => r.url().endsWith("/instagram/direct/jobs") && r.request().method() === "GET",
              ),
              page.evaluate(() => {
                [...document.querySelectorAll("[data-ig-reply] button")]
                  .find((button) => button.getAttribute("aria-label") === "Atualizar respostas e situação do envio")
                  .click();
              }),
            ]);
            await page.waitForFunction(() => document.getElementById("ta").value.includes("Texto alterado"));
            assert(
              await dialog
                .getByText("Prazo confirmado: cinco dias úteis.", { exact: true })
                .isVisible(),
            );
            await send.click();
            await dialog.getByText(/Rascunho alterado; revise novamente/).waitFor();
            assert.equal(
              approvedRevision,
              1,
              "Approval must use exactly the revision displayed for review",
            );
            assert.equal(runs, 0, "A changed draft must never be dispatched");
            await dialog.getByRole("button", { name: "Fechar", exact: true }).click();
          } else {
            await send.click();
            await dialog
              .getByText(
                mode === "confirmed" ? "Aceita pela Meta" : "Resultado incerto",
                { exact: true },
              )
              .waitFor();
            assert.equal(await send.count(), 0);
            assert.equal(runs, 1);
            await dialog.getByRole("button", { name: "Fechar", exact: true }).click();
            if (mode === "confirmed")
              await page
                .locator(".ct .ms .mg.o .bb", { hasText: "Prazo confirmado: cinco dias úteis." })
                .waitFor();
            await page.getByRole("button", { name: "Atualizar respostas e situação do envio", exact: true }).click();
            assert.equal(runs, 1, "Reading state cannot send again");
          }
          assert.deepEqual(errors, []);
          assert.deepEqual(external, []);
        } finally {
          await context.close();
        }
      }

  if (options.skipRecovery)
    return "Instagram menu: manual source, pause/resume and confirmed reply validated";
  // An HTTP response can be lost after the API has committed the draft, or
  // before it reached the database. Both cases must reuse the original UUID.
  for (const committedBeforeFailure of [true, false]) {
    const context = await browser.newContext({
      viewport: { width: 390, height: 880 },
      reducedMotion: "reduce",
    });
    const page = await context.newPage();
    const problems = [];
    page.on("pageerror", (error) => problems.push(error.message));
    await page.addInitScript(() => localStorage.setItem("socialmei-auth-browser-scope", "91:17"));
    const identity = {
      usuario: { id: 91, nome: "Operador", email: "operator@example.test" },
      negocio: { id: 17, nome: "Negócio fictício", slug: "synthetic", configuracao: {} },
      papel: "owner",
      csrf_token: "a".repeat(64),
    };
    const incoming = {
      id: 1,
      revision: 1,
      channel: "instagram",
      origin: "instagram",
      contact_name: "Contato Instagram teste",
      messages: [{ id: 11, text: "Qual é o prazo?", occurred_at: "2026-10-27T09:00:00Z" }],
    };
    const operations = [];
    let jobs = [];
    await page.route("**/*", (route) => {
      const request = route.request(),
        url = new URL(request.url());
      if (url.origin !== origin) return route.abort();
      if (url.pathname.endsWith("/config.js"))
        return route.fulfill({
          contentType: "text/javascript",
          body: 'const SOCIALMEI_CONFIG={auth:{mode:"remote",apiBaseUrl:"/api/v1"}};',
        });
      if (!url.pathname.startsWith("/api/v1/")) return route.continue();
      const p = url.pathname.replace("/api/v1", "");
      if (p === "/auth/session") return route.fulfill({ json: identity });
      if (p === "/auth/preferences")
        return route.fulfill({ json: { preferences: { theme: "dark" }, revision: 0 } });
      if (p === "/workspace-profile") return route.fulfill({ json: { profile: {} } });
      if (p === "/message-enrichment/capabilities")
        return route.fulfill({
          json: { mode: "disabled", workspace_id: 17, instagram_inbox: true },
        });
      if (p === "/message-enrichment/conversations")
        return route.fulfill({ json: { workspace_id: 17, items: [incoming] } });
      if (p === "/integrations/readiness")
        return route.fulfill({
          json: {
            instagram: {
              oauth_available: true,
              reply_preparation_available: true,
              incoming_available: true,
              send_enabled: false,
            },
          },
        });
      if (p === "/instagram/meta/status")
        return route.fulfill({ json: { status: "connected", credential_available: true } });
      if (p === "/instagram/direct/jobs" && request.method() === "GET")
        return route.fulfill({ json: { items: jobs } });
      if (p.startsWith("/instagram/direct/operations/")) {
        const op = p.split("/").at(-1);
        if (!jobs.length || operations[0]?.operation_id !== op)
          return route.fulfill({ status: 404, json: { detail: "Not found" } });
        return route.fulfill({ json: jobs[0] });
      }
      if (p === "/instagram/direct/jobs" && request.method() === "POST") {
        const packet = request.postDataJSON();
        assert.equal(packet.source_message_id, 11);
        operations.push(packet);
        if (committedBeforeFailure || operations.length > 1)
          jobs = [
            {
              id: "11111111-1111-4111-8111-111111111111",
              conversation_id: 1,
              source_message_id: 11,
              text: packet.text,
              revision: 1,
              status: "draft",
              attempts: 0,
              provider_message_id: null,
              created_at: "2026-10-27T10:00:00Z",
              updated_at: "2026-10-27T10:00:00Z",
            },
          ];
        if (operations.length === 1) return route.abort("failed");
        return route.fulfill({ json: jobs[0] });
      }
      return route.fulfill({ json: [] });
    });
    try {
      const key = "socialmei-instagram-direct-pending-v1:91:17:1";
      await page.goto(origin + "/frontend/socialmei-app.html#/caixa/me-1");
      await page.getByRole("button", { name: "Preparar resposta", exact: true }).waitFor();
      await page.locator("#ta").fill("O prazo é de cinco dias úteis.");
      await page.getByRole("button", { name: "Preparar resposta", exact: true }).click();
      await page.waitForFunction((key) => !!sessionStorage.getItem(key), key);
      const original = await page.evaluate((key) => JSON.parse(sessionStorage.getItem(key)), key);
      assert.equal(operations.length, 1);
      await page.reload();
      await page.locator('[data-ig-reply][aria-busy="false"]').waitFor();
      if (committedBeforeFailure) {
        await page
          .getByText("Rascunho recuperado do servidor. Nenhuma mensagem foi enviada.", {
            exact: true,
          })
          .waitFor();
        assert.equal(operations.length, 1, "Recovery GET must not POST again");
      } else {
        const retry = page.getByRole("button", { name: "Recuperar registro" });
        await retry.waitFor();
        await retry.click();
        await page
          .getByText("Rascunho salvo no servidor. Nenhuma mensagem foi enviada.", { exact: true })
          .waitFor();
        assert.equal(operations.length, 2);
        assert.deepEqual(operations[1], original, "Replay must use exact same operation id");
      }
      assert.equal(await page.evaluate((key) => sessionStorage.getItem(key), key), null);
      await page.getByRole("button", { name: /Abrir histórico de respostas/ }).click();
      assert.equal(await page.getByRole("dialog").locator(".sm-hist-it").count(), 1);
      assert.deepEqual(problems, []);
    } finally {
      await context.close();
    }
  }

  return "Native Instagram Direct: draft, explicit review, sender disabled, receipt and uncertain/no-retry, durable recovery";
};
