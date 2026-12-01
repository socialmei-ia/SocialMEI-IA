const assert = require("node:assert/strict");

module.exports = async (browser, origin) => {
  const cookie = "__Host-socialmei-session=browser-fixture";
  let valid = false;
  let releaseCheck;
  let pauseSession;
  let active = 17;
  let logouts = 0;
  let loginPayload;
  const install = async (context) => {
    await context.addInitScript(() => {
      window.authFlash = false;
      new MutationObserver(() => {
        if (
          window.waitingForIdentity &&
          document.querySelector("#v-site:not([hidden]), #v-auth:not([hidden])")
        )
          window.authFlash = true;
      }).observe(document, { subtree: true, attributes: true, childList: true });
    });
    await context.route("**/*", async (route) => {
      const request = route.request();
      const url = new URL(request.url());
      if (url.origin !== origin) return route.abort();
      if (url.pathname === "/")
        return route.fulfill({
          response: await route.fetch({ url: origin + "/frontend/index.html" }),
        });
      if (url.pathname.endsWith("/config.js"))
        return route.fulfill({
          contentType: "text/javascript",
          body: 'const SOCIALMEI_CONFIG={auth:{mode:"remote",apiBaseUrl:"/api/v1"}};',
        });
      if (!url.pathname.startsWith("/api/v1/")) return route.continue();
      const identity = {
        usuario: { id: 91, nome: "Usuario protegido", email: "test@example.test" },
        negocio: {
          id: active,
          slug: "fixture-" + active,
          nome: "Negocio " + active,
          configuracao: {},
        },
        papel: "owner",
        csrf_token: "a".repeat(64),
      };
      const headers = await request.allHeaders();
      if (url.pathname === "/api/v1/auth/login") {
        loginPayload = request.postDataJSON();
        valid = true;
        return route.fulfill({
          json: identity,
          headers: {
            "set-cookie":
              cookie +
              "; Path=/; Secure; HttpOnly; SameSite=Lax" +
              (loginPayload.lembrar ? "; Max-Age=604800" : ""),
          },
        });
      }
      if (url.pathname === "/api/v1/auth/session") {
        if (pauseSession) await pauseSession;
        return route.fulfill({ json: valid && headers.cookie?.includes(cookie) ? identity : null });
      }
      if (url.pathname === "/api/v1/auth/logout") {
        assert.equal(headers["x-socialmei-csrf"], identity.csrf_token);
        assert(headers.cookie?.includes(cookie));
        logouts++;
        valid = false;
        return route.fulfill({
          status: 204,
          headers: { "set-cookie": cookie + "; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age=0" },
        });
      }
      if (url.pathname === "/api/v1/auth/workspaces/switch") {
        assert.equal(headers["x-socialmei-identity"], "91:17");
        assert.equal(request.postDataJSON().workspace_id, 18);
        active = 18;
        return route.fulfill({
          json: {
            ...identity,
            negocio: { ...identity.negocio, id: 18, slug: "fixture-18", nome: "Negocio 18" },
          },
        });
      }
      const fixtures = {
        "/api/v1/auth/registration": { mode: "open" },
        "/api/v1/auth/preferences": { preferences: { theme: "dark" }, revision: 0 },
        "/api/v1/workspace-profile": { profile: null, revision: 0 },
        "/api/v1/message-enrichment/capabilities": { mode: "disabled" },
      };
      return route.fulfill({ json: fixtures[url.pathname] || [] });
    });
  };

  let first = await browser.newContext();
  let reopened;
  try {
    await install(first);
    const page = await first.newPage();
    const entry = origin + "/frontend/entrada.html";
    await page.goto(entry + "#/entrar");
    await page.getByRole("link", { name: "Voltar ao início", exact: true }).click();
    await page.locator("#v-site").waitFor();
    await page.goto(entry + "#/entrar");
    await page.locator("#eMailL").fill("test@example.test");
    await page.locator("#ePassL").fill("SyntheticPassword123");
    await page.locator("#fE [type=submit]").click();
    await page.waitForURL("**/socialmei-app.html#/inicio");
    await page.waitForFunction(() => window.SocialMEIV22?.identity?.negocio.id === 17);
    assert.equal(loginPayload.lembrar, true);
    const session = (await first.cookies()).find(({ name }) => name === "__Host-socialmei-session");
    assert(
      session?.httpOnly && session.secure && session.sameSite === "Lax" && session.expires > 0,
    );
    await page
      .evaluate(async () => {
        await window.SocialMEIAuth.switchWorkspace(18);
      })
      .catch((error) => {
        if (!/context was destroyed/.test(error.message)) throw error;
      });
    await page.waitForFunction(() => window.SocialMEIV22?.identity?.negocio.id === 18);
    const saved = await first.storageState();
    assert(!JSON.stringify(saved.origins).includes("SyntheticPassword123"));
    assert(!JSON.stringify(saved.origins).includes("browser-fixture"));
    await first.close();
    first = null;

    reopened = await browser.newContext({ storageState: saved });
    await install(reopened);
    await reopened.addInitScript(() => {
      window.waitingForIdentity = true;
      window.addEventListener("pagehide", () => {
        if (window.authFlash) sessionStorage.setItem("fixture-auth-flash", "1");
      });
    });
    const second = await reopened.newPage();
    pauseSession = new Promise((resolve) => (releaseCheck = resolve));
    await second.goto(origin + "/", { waitUntil: "domcontentloaded" });
    await second.waitForURL("**/frontend/entrada.html");
    assert.equal(
      await second.locator("#v-site, #v-auth").evaluateAll((nodes) => nodes.some((n) => !n.hidden)),
      false,
    );
    releaseCheck();
    pauseSession = null;
    await second.waitForURL("**/socialmei-app.html#/inicio");
    await second.waitForFunction(() => window.SocialMEIV22?.identity?.negocio.id === 18);
    assert.equal(await second.evaluate(() => sessionStorage.getItem("fixture-auth-flash")), null);

    await second.evaluate(() => go("/config/conta"));
    await second.reload();
    await second.waitForFunction(() => window.SocialMEIV22?.identity?.negocio.id === 18);
    assert(second.url().endsWith("#/config/conta"));
    // The server preferences finish loading after the session identity is set.
    await second.locator('html[data-theme="dark"]').waitFor({ state: "attached" });
    const other = await reopened.newPage();
    await other.goto(origin + "/frontend/socialmei-app.html#/agenda");
    await other.waitForFunction(() => window.SocialMEIV22?.identity?.negocio.id === 18);
    await second.locator('button[data-m="me"]').click();
    await second.getByRole("menuitem", { name: "Sair", exact: true }).click();
    await second.waitForURL("**/frontend/entrada.html#/");
    await second.locator("#v-site").waitFor();
    await other.waitForURL(/\/frontend\/entrada\.html#\/(?:entrar)?$/);
    await other.waitForFunction(() =>
      window.SocialMEIAuth?.ready.then(() => !window.SocialMEIAuth.current),
    );
    assert.equal(await other.getByText("Usuario protegido", { exact: true }).count(), 0);
    assert.equal(logouts, 1);
    assert.equal(
      (await reopened.cookies()).some(({ name }) => name === "__Host-socialmei-session"),
      false,
    );
    await second.goBack({ waitUntil: "domcontentloaded" }).catch(() => {});
    await second.waitForFunction(() => !window.SocialMEIAuth?.current);
    assert.equal(await second.getByText("Usuario protegido", { exact: true }).count(), 0);
  } finally {
    if (releaseCheck) releaseCheck();
    if (first) await first.close();
    if (reopened) await reopened.close();
  }
};
