const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

test("Instagram hub requires a receipt from the active business", async () => {
  let receipt = false;
  let workspace = 60;
  const window = {
    addEventListener() {},
    SocialMEIV22: {
      remote: true,
      identity: { usuario: { id: 1 }, negocio: { id: 60 }, papel: "owner" },
      async request(endpoint) {
        if (endpoint === "/integrations/readiness")
          return {
            source: "server",
            whatsapp: { configured: false, receiving_configured: false },
            instagram: { oauth_available: true, incoming_available: true },
          };
        if (endpoint === "/instagram/meta/status")
          return {
            workspace_id: workspace,
            status: "connected",
            credential_available: true,
            receiving_messages: receipt,
          };
        return {};
      },
    },
  };
  vm.runInNewContext(
    fs.readFileSync(path.join(__dirname, "../frontend/scripts/connections-hub.js"), "utf8"),
    {
      window,
      document: { addEventListener() {}, querySelector: () => null },
      location: { hash: "" },
      queueMicrotask,
      setInterval() {},
    },
  );
  const hub = window.SocialMEIConnections;
  await hub.refresh();
  assert.equal(hub.facts.instagram().stage, "connected");
  receipt = true;
  await hub.refresh();
  assert.equal(hub.facts.instagram().stage, "operational");
  workspace = 61;
  await hub.refresh();
  assert.equal(hub.facts.instagram().stage, "error");
  assert.equal(hub.snapshot.ig, null);
});
