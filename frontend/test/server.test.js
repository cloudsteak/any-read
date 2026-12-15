import { test } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { fileURLToPath } from "node:url";
import { createApp } from "../server.js";

const publicDir = fileURLToPath(new URL("../public", import.meta.url)).replace(/\/$/, "");

async function withServer(options, fn) {
  const server = createServer(createApp({ publicDir, ...options }));
  await new Promise((r) => server.listen(0, r));
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    await fn(base);
  } finally {
    server.close();
  }
}

const cfg = { apiBaseUrl: "https://api.example.run.app", googleClientId: "client-123" };

test("serves the page with security headers", async () => {
  await withServer(cfg, async (base) => {
    const res = await fetch(base + "/");
    assert.equal(res.status, 200);
    assert.match(res.headers.get("content-type"), /text\/html/);
    const csp = res.headers.get("content-security-policy");
    assert.match(csp, /connect-src 'self' https:\/\/api\.example\.run\.app/);
    assert.match(csp, /frame-ancestors 'none'/);
    assert.equal(res.headers.get("x-content-type-options"), "nosniff");
  });
});

test("config.js carries the runtime settings and is never cached", async () => {
  await withServer(cfg, async (base) => {
    const res = await fetch(base + "/config.js");
    const body = await res.text();
    assert.equal(res.headers.get("cache-control"), "no-store");
    assert.ok(body.includes('"apiBaseUrl":"https://api.example.run.app"'));
    assert.ok(body.includes('"googleClientId":"client-123"'));
  });
});

test("healthz", async () => {
  await withServer(cfg, async (base) => {
    assert.equal(await (await fetch(base + "/healthz")).text(), "ok");
  });
});

test("cannot read outside the public directory", async () => {
  await withServer(cfg, async (base) => {
    for (const p of ["/../server.js", "/..%2fserver.js", "/%2e%2e/server.js", "/..%5cserver.js"]) {
      const res = await fetch(base + p);
      assert.notEqual(res.status, 200, p);
      assert.ok(!(await res.text()).includes("createApp"), p);
    }
  });
});

test("only GET and HEAD", async () => {
  await withServer(cfg, async (base) => {
    assert.equal((await fetch(base + "/", { method: "POST" })).status, 405);
    assert.equal((await fetch(base + "/missing.js")).status, 404);
  });
});
