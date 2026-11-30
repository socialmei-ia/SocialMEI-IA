const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const script = readFileSync(path.join(__dirname, "../frontend/scripts/v22-frame.js"), "utf8");

test("opportunity frame rejects results and mutations after a workspace switch", async () => {
  const identity = { usuario: { id: 1 }, negocio: { id: 60 }, papel: "owner" };
  const auth = { remote: true, current: identity };
  let reply;
  let writes = 0;
  let requests = 0;
  let requested;
  const requestStarted = new Promise((resolve) => (requested = resolve));
  const host = {
    clients: [{ id: 4, nome: "Cliente sintético" }],
    request() {
      requests++;
      return new Promise((resolve) => {
        reply = resolve;
        requested();
      });
    },
    write() {
      writes++;
      throw Error("Unexpected mutation");
    },
  };
  const window = { parent: { SocialMEIAuth: auth, SocialMEIV22: host } };
  vm.runInNewContext(script, {
    window,
    document: { addEventListener() {} },
    Storage: class {},
  });
  const frame = window.V22Frame;
  assert.equal(frame.canWrite, true);
  const pending = frame.load();
  await requestStarted;
  auth.current = { ...identity, negocio: { id: 61 } };
  reply({ items: [] });
  await assert.rejects(pending, /negócio mudou/);
  assert.equal(frame.canWrite, false);
  assert.equal(frame.clients.length, 0);
  for (const operation of [
    () => frame.load(),
    () => frame.history("opportunity"),
    () => frame.persist([], [{ id: "opportunity" }]),
    () => frame.convert("opportunity", {}),
  ])
    await assert.rejects(operation, /negócio mudou/);
  assert.equal(requests, 1);
  assert.equal(writes, 0);
});
