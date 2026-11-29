const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

const zipOrigin = "https://premium-visual-reference.test";
const official = "https://socialmei-ia.54-94-213-7.sslip.io";
const zip = process.env.SOCIALMEI_ZIP_FRONTEND;
const staged = process.env.SOCIALMEI_PREMIUM_STAGE;
const report = process.env.SOCIALMEI_PARITY_REPORT;
const verify = process.env.SOCIALMEI_PARITY_VERIFY === "1";
const direct = process.env.SOCIALMEI_PARITY_DIRECT;
const selectedRoutes = process.env.SOCIALMEI_PARITY_ROUTES?.split(",");
const routes = [
  "inicio", "caixa", "agenda", "oport", "divul", "negocio",
  "negocio/clientes", "negocio/vendas", "negocio/produtos", "negocio/financeiro", "catalogo",
  "automacoes", "relatorios", "config", "config/negocio", "config/integracoes", "config/conta",
  "config/aparencia", "config/notificacoes", "config/ia", "config/perfil", "config/plano",
  "config/equipe", "config/seguranca",
];
const entries = ["entrada", "sobre", "testes-publicos", "admin", "transferencia",
  "relatorios-leitura", "socialmei-dashboard"];
const mutatingAuth = new Set(["login", "logout", "workspaces/switch"].map((name) => "/api/v1/auth/" + name));
const matches = [
  ".hero", ".cx4-seg", ".cx4-rows", ".cx4-opts", ".ag-kpis", ".ag-rem", ".ag-ap",
  ".cli-so", ".pn360", ".g75-kpis", ".meic", ".rp", ".cfg-shell", ".au74-g", "iframe",
];

function fulfillFrontend(route, root, pathname) {
  const relative = pathname === "/" ? "index.html" : pathname.replace(/^\/frontend\//, "");
  const file = path.resolve(root, relative);
  if (!file.startsWith(path.resolve(root) + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile())
    return route.fulfill({ status: 404 });
  return route.fulfill({ path: file });
}

async function capture(page) {
  const snapshot = async (realm, selectors) => realm.evaluate((selectors) => {
    const view = document.querySelector("#v") || document.querySelector("main") || document.body;
    const keys = new Set(["main", "section", "header", "nav", "h1", "h2", "select", "table", "dialog"]);
    const describe = (node) => {
      const style = getComputedStyle(node);
      const box = node.getBoundingClientRect();
      return [node.tagName.toLowerCase(), (node.getAttribute("class") || "").trim(),
        Math.round(box.width), Math.round(box.height), style.display, style.fontFamily,
        style.fontSize, style.color, style.backgroundColor, style.padding, style.borderRadius];
    };
    const signature = [...view.querySelectorAll("main,section,header,nav,h1,h2,select,table,dialog")]
      .filter((node) => keys.has(node.tagName.toLowerCase()) && node.getClientRects().length)
      .slice(0, 60).map(describe);
    return { structure: [describe(view), ...signature],
      markers: Object.fromEntries(selectors.map((key) => [key, [...view.querySelectorAll(key)].map(describe)])),
      overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      titleMatches: [...view.querySelectorAll("h1")].map((node) => node.textContent.length > 0),
    };
  }, selectors);
  const main = await snapshot(page, matches);
  const frames = [];
  for (const frame of page.frames().slice(1)) if (/\/telas\//.test(frame.url())) {
    await frame.waitForLoadState("domcontentloaded");
    const element = await frame.frameElement();
    if (await element.isVisible())
      frames.push(await snapshot(frame, [".o65-h", ".fnh", ".o65-mode", ".dock", "[role=tablist]", "canvas"]));
  }
  return { ...main, frames };
}

async function login(page, account) {
  await page.goto(official + "/frontend/entrada.html");
  await page.waitForFunction(() => window.SocialMEIAuth?.login);
  await page.evaluate(async (data) => {
    await window.SocialMEIAuth.ready;
    await window.SocialMEIAuth.login(data);
  }, account);
  await page.waitForFunction(() => Boolean(window.SocialMEIAuth?.current?.negocio.id));
}

async function go(page, route, theme) {
  await page.evaluate(({ route, theme }) => {
    // Use the exact render state while the live browser runs with preference writes blocked.
    S.theme = theme === "dark" ? "escuro" : "claro";
    applyTheme();
    location.hash = "#/" + route;
    render();
  }, { route, theme });
  await page.waitForFunction((name) =>
    location.hash === "#/" + name && document.querySelector("#v")?.getClientRects().length, route,
  { timeout: 10000 }).catch(() => { throw Error("Rota não carregou: " + route); });
  if (route === "agenda" && await page.evaluate(() => !!window.SocialMEIV22?.remote)) {
    await page.waitForFunction(() => window.SocialMEIAgenda?.snapshot().phase === "ready");
  }
  if (["oport", "divul"].includes(route)) {
    const layout = page.locator(`#v iframe[src*="${route === "oport" ? "oportunidades" : "divulgacao"}"]:visible`);
    await layout.waitFor();
    await layout.contentFrame().locator(`html[data-theme="${theme}"]`).waitFor({
      state: "attached", timeout: 9000,
    }).catch(async () => {
      const actual = await layout.contentFrame().locator("html").getAttribute("data-theme");
      const outer = await page.evaluate(() => document.documentElement.dataset.theme);
      throw Error(`Tema incorporado de ${route}: esperado ${theme}, recebido ${actual}, app ${outer}`);
    });
  }
  await page.waitForTimeout(250);
}

async function exercise(page, route) {
  if (route === "caixa") {
    assert.equal(await page.locator("#v .cx4-seg button").count(), 5);
    await page.getByRole("button", { name: "Organizar conversas", exact: true }).click();
    const dialog = page.getByRole("dialog");
    assert(await dialog.getByRole("button", { name: "Conversas arquivadas" }).isVisible());
    assert(await dialog.getByRole("button", { name: "Conversas ocultas" }).isVisible());
    assert(await dialog.getByRole("button", { name: "Conversas adiadas" }).isVisible());
    await dialog.getByRole("button", { name: "Fechar" }).click();
  }
  if (route === "agenda") {
    assert.equal(await page.locator("#v > .sm-agenda[data-agenda=remote] > .ag-kpis .ag-k").count(), 4);
    assert.equal(await page.getByRole("form", { name: "Período da Agenda" }).isVisible(), false);
    const today = page.locator("#v button.ag-k").filter({ hasText: "Hoje" });
    await today.waitFor();
    await today.click();
    assert.equal(await today.getAttribute("aria-pressed"), "true");
    await page.getByRole("button", { name: "Ver todos", exact: true }).click();
    assert.equal(await today.getAttribute("aria-pressed"), "false");
  }
  if (route === "automacoes") {
    assert.equal(await page.locator("#v .au74-g").count(), 4);
  }
  if (route === "negocio") {
    const card = page.locator("#v .meic");
    await card.waitFor();
    assert(await card.getByText("Acompanhamento indisponível.").isVisible());
    assert(await card.getByRole("button", { name: "Marcar como pago" }).isDisabled());
  }
}

async function run() {
  assert(zip && report, "Private reference directory and report path required");
  const account = JSON.parse(fs.readFileSync(process.env.SOCIALMEI_TEST_ACCOUNT, "utf8").replace(/^\uFEFF/, ""));
  const browser = await chromium.launch({ channel: "chrome" });
  const results = [];
  const failures = [];
  let workspaceSwitch = false;
  const officialRoutes = (frontend) => (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== official) return route.abort();
    if (url.pathname.startsWith("/api/")) {
      if (["GET", "HEAD"].includes(request.method()) || mutatingAuth.has(url.pathname)) return route.continue();
      return route.fulfill({ status: 403 });
    }
    return frontend && url.pathname !== "/frontend/config.js"
      ? fulfillFrontend(route, frontend, url.pathname) : route.continue();
  };
  const session = await browser.newContext();
  await session.route("**/*", officialRoutes(staged));
  const sessionPage = await session.newPage();
  let signedIn = false;
  try {
    await login(sessionPage, account);
    signedIn = true;
    const cookies = await session.cookies(official);
    const scope = await sessionPage.evaluate(() => {
      const identity = window.SocialMEIAuth.current;
      return `${identity.usuario.id}:${identity.negocio.id}`;
    });
    for (const width of [1440, 390]) {
      const view = { viewport: { width, height: 900 }, reducedMotion: "reduce" };
      const reference = await browser.newContext(view);
      const equivalent = await browser.newContext(view);
      const live = await browser.newContext(view);
      await reference.route("**/*", (route) => {
        const url = new URL(route.request().url());
        return url.origin === zipOrigin ? fulfillFrontend(route, zip, url.pathname) : route.abort();
      });
      await live.route("**/*", officialRoutes(staged));
      await equivalent.route("**/*", officialRoutes(zip));
      const refPage = await reference.newPage(), livePage = await live.newPage();
      const eqPage = await equivalent.newPage();
      for (const [label, page] of [["zip", refPage], ["integrado", livePage], ["zip-remoto", eqPage]]) {
        page.on("pageerror", (error) => failures.push([label, error.name]));
        page.on("response", (response) => {
          if (response.status() >= 400 && /\.(html|js|css|woff2)$/.test(new URL(response.url()).pathname))
            failures.push([label, response.status(), new URL(response.url()).pathname]);
        });
      }
      try {
        for (const context of [live, equivalent]) {
          await context.addCookies(cookies);
          await context.addInitScript((scope) => {
            if (!localStorage.getItem("socialmei-auth-browser-scope"))
              localStorage.setItem("socialmei-auth-browser-scope", scope);
          }, scope);
        }
        await Promise.all([
          refPage.goto(zipOrigin + "/frontend/socialmei-app.html#/inicio", { waitUntil: "domcontentloaded" }),
          livePage.goto(official + "/frontend/socialmei-app.html#/inicio", { waitUntil: "domcontentloaded" }),
          eqPage.goto(official + "/frontend/socialmei-app.html#/inicio", { waitUntil: "domcontentloaded" }),
        ]);
        for (const page of [refPage, livePage, eqPage]) {
          await page.waitForFunction(() => window.SocialMEIVersion === "7.9.11" && !!document.querySelector("#v"));
          await page.evaluate(async () => { await window.SocialMEIV22?.ready; });
        }
        assert.equal(await livePage.evaluate(() => window.SocialMEIV22?.remote), true);
        assert.equal(await eqPage.evaluate(() => window.SocialMEIV22?.remote), true);
        assert.equal(await eqPage.evaluate(() => window.SocialMEIAuth.current.negocio.id),
          await livePage.evaluate(() => window.SocialMEIAuth.current.negocio.id));
        for (const theme of ["light", "dark"]) for (const route of direct === "1" ? [] : selectedRoutes || routes) {
          await Promise.all([["ZIP", refPage], ["Integrado", livePage], ["ZIP autenticado", eqPage]]
            .map(([label, page]) => go(page, route, theme).catch((error) => {
              throw Error(label + ": " + error.message);
            })));
          const [baseline, integrated, equivalentData] =
            await Promise.all([capture(refPage), capture(livePage), capture(eqPage)]);
          results.push({ width, theme, route, baseline, integrated, equivalentData });
          if (verify) {
            assert(integrated.overflow <= 2, `Overflow ${route} · ${width}px · ${theme}`);
            if (route === "agenda") {
              assert.equal(baseline.markers[".ag-kpis"].length, 1);
              assert.equal(integrated.markers[".ag-kpis"].length, 1);
              assert.equal(integrated.markers[".ag-rem"][0][6], baseline.markers[".ag-rem"][0][6]);
            }
            await exercise(livePage, route);
          }
        }
        if (direct) for (const entry of entries) {
          await Promise.all([
            refPage.goto(zipOrigin + "/frontend/" + entry + ".html", { waitUntil: "domcontentloaded" }),
            livePage.goto(official + "/frontend/" + entry + ".html", { waitUntil: "domcontentloaded" }),
            eqPage.goto(official + "/frontend/" + entry + ".html", { waitUntil: "domcontentloaded" }),
          ]);
          if (entry === "relatorios-leitura") {
            await Promise.all([
              refPage.waitForURL("**/entrada.html#/entrar"),
              livePage.waitForURL("**/socialmei-app.html#/relatorios"),
              eqPage.waitForURL("**/socialmei-app.html#/relatorios"),
            ]);
          } else if (entry === "socialmei-dashboard") {
            await Promise.all([refPage, livePage, eqPage].map((page) =>
              page.waitForURL((url) => url.pathname === "/frontend/socialmei-app.html")));
          }
          for (const theme of ["light", "dark"]) {
            for (const page of [refPage, livePage, eqPage]) {
              await page.evaluate((theme) => {
                if (window.SocialMEIThemes?.select) window.SocialMEIThemes.select(theme);
                else if (typeof S !== "undefined" && typeof applyTheme === "function") {
                  S.theme = theme === "dark" ? "escuro" : "claro";
                  applyTheme();
                  render();
                }
                else document.documentElement.dataset.theme = theme;
              }, theme);
            }
            await livePage.waitForTimeout(300);
            const [baseline, integrated, equivalentData] =
              await Promise.all([capture(refPage), capture(livePage), capture(eqPage)]);
            results.push({ width, theme, route: entry + ".html", baseline, integrated, equivalentData });
          }
        }
      } finally {
        await reference.close();
        await equivalent.close();
        await live.close();
        fs.writeFileSync(report, JSON.stringify({ results, failures, workspaceSwitch }));
      }
    }
    if (verify) {
      const startWorkspace = Number(scope.split(":")[1]);
      assert.ok([60, 61].includes(startWorkspace));
      const otherWorkspace = startWorkspace === 60 ? 61 : 60;
      await sessionPage.goto(official + "/frontend/socialmei-app.html#/inicio", { waitUntil: "domcontentloaded" });
      await sessionPage.waitForFunction(() => Boolean(window.SocialMEIAuth?.current));
      await sessionPage.evaluate((id) => window.SocialMEIAuth.switchWorkspace(id), otherWorkspace);
      await sessionPage.waitForFunction((id) => window.SocialMEIAuth?.current?.negocio.id === id &&
        Boolean(window.SocialMEIV22?.remote), otherWorkspace);
      await sessionPage.evaluate(async () => { await window.SocialMEIV22.ready; });
      for (const route of ["caixa", "agenda", "negocio"]) {
        await go(sessionPage, route, "light");
        await exercise(sessionPage, route);
      }
      workspaceSwitch = true;
      fs.writeFileSync(report, JSON.stringify({ results, failures, workspaceSwitch }));
    }
  } finally {
    try {
      if (signedIn) {
        await sessionPage.waitForFunction(() => Boolean(window.SocialMEIAuth?.current?.csrf_token));
        await sessionPage.evaluate(() => window.SocialMEIAuth.logout());
      }
    } finally {
      await browser.close();
    }
  }
  if (verify) assert.deepEqual(failures.filter(([source]) => source === "integrado"), []);
  console.log(`${results.length} rendered route pairs`);
}

run().catch((error) => { console.error(error.message); process.exitCode = 1; });
