import test from "node:test";
import assert from "node:assert/strict";
import { backendOrigin, backendFetch } from "../src/lib/server/backend.mjs";
import { uploadPdf } from "../src/lib/upload.mjs";

test("hosted requests require HTTPS and a clean origin", () => {
  for (const url of ["http://api.example.org", "http://localhost:8000", "http://backend:8000",
      "https://name:password@api.example.org", "https://api.example.org/docs", ""]) {
    assert.throws(() => backendOrigin({ VERCEL: "1", FASTAPI_BASE_URL: url }));
  }
  assert.equal(backendOrigin({ FASTAPI_BASE_URL: "https://api.example.org/" }), "https://api.example.org");
  assert.equal(backendOrigin({}), "http://localhost:8000");
  assert.equal(backendOrigin({ FASTAPI_BASE_URL: "http://backend:8000" }), "http://backend:8000");
  assert.throws(() => backendOrigin({ FASTAPI_BASE_URL: "http://public.example.org" }));
});

test("upstream HTTP is blocked before credentials leave the proxy", async (t) => {
  const env = process.env.FASTAPI_BASE_URL;
  t.after(() => {
    if (env === undefined) delete process.env.FASTAPI_BASE_URL;
    else process.env.FASTAPI_BASE_URL = env;
  });
  const spy = t.mock.method(global, "fetch", () => Response.json({}));
  process.env.FASTAPI_BASE_URL = "http://api.example.org";
  assert.throws(() => backendFetch("/query", { headers: { Authorization: "Bearer example" } }));
  assert.equal(spy.mock.callCount(), 0);
  process.env.FASTAPI_BASE_URL = "https://api.example.org";
  await backendFetch("/health/ready");
  assert.equal(spy.mock.calls[0].arguments[1].redirect, "error");
  assert.equal(spy.mock.calls[0].arguments[1].cache, "no-store");
});

test("a 30 MiB PDF goes directly to private storage, only metadata goes through Next", async (t) => {
  const file = new File([new Uint8Array(30 * 1024 * 1024)], "report.pdf", { type: "application/pdf" });
  const ticket = { bucket: "private", upload_id: "a".repeat(32), path: "incoming/owner/object.pdf", token: "secret" };
  const events = [];
  t.mock.method(global, "fetch", (url, options) => {
    const action = url.split("=")[1];
    events.push(action);
    const meta = { file_name: file.name, size: file.size, doc_type: "general" };
    if (action === "complete") meta.upload_id = ticket.upload_id;
    assert.deepEqual(JSON.parse(options.body), meta);
    return Response.json(action === "sign" ? ticket : { status: "parsing" });
  });
  const storage = { from(bucket) {
    assert.equal(bucket, ticket.bucket);
    return { uploadToSignedUrl(path, token, bytes, opts) {
      events.push("put");
      assert.equal(bytes, file);
      assert.equal(path, ticket.path);
      assert.equal(token, ticket.token);
      assert.equal(opts.upsert, false);
      return { error: null };
    }};
  }};
  const result = await uploadPdf(storage, file, "general", () => {});
  assert.equal(result.status, "parsing");
  assert.deepEqual(events, ["sign", "put", "complete"]);
});

test("invalid files and failed transfers never start ingestion", async (t) => {
  const spy = t.mock.method(global, "fetch", () => Response.json({}));
  await assert.rejects(uploadPdf({}, { name: "large.pdf", size: 31457281 }, "general", () => {}));
  assert.equal(spy.mock.callCount(), 0);
  const storage = { from: () => ({ uploadToSignedUrl: () => ({ error: "rejected" }) }) };
  await assert.rejects(uploadPdf(storage, { name: "test.pdf", size: 50 }, "general", () => {}), /could not be stored/);
  assert.equal(spy.mock.callCount(), 1);
});
