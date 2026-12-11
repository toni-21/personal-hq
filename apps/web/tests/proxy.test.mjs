import assert from "node:assert/strict";
import test from "node:test";
import {
  forward,
  forwardAiUsage,
  forwardEndeavours,
  forwardFinance,
  forwardItems,
  forwardMemories,
  forwardNotes,
  forwardReports,
} from "../app/api/auth/forward.mjs";

const origin = "http://localhost:3100";
const headers = {
  host: "localhost:3100",
  origin,
  "content-type": "application/json",
  "x-hq-request": "1",
};
/** @param {Record<string,string>} changes */
function post(changes = {}) {
  return new Request(origin, {
    method: "POST",
    headers: { ...headers, ...changes },
    body: "{}",
  });
}
test("rejects cross-origin, untrusted host, missing CSRF header and unlisted routes before forwarding", async () => {
  /** @type {Record<string,string>[]} */
  const changes = [
    { origin: "https://other.invalid" },
    { host: "other.invalid" },
    { "x-hq-request": "" },
    { "content-type": "text/plain" },
  ];
  for (const change of changes) {
    assert.equal((await forward(post(change), "login")).status, 403);
  }
  assert.equal((await forward(post(), "../docs")).status, 404);
});
test("forwards only the session cookie and prevents caching", async () => {
  const response = await forward(
    post({ cookie: "unrelated=private; hq_session=sample" }),
    "activity",
    async (_url, init) => {
      assert.equal(
        new Headers(init?.headers).get("cookie"),
        "hq_session=sample",
      );
      return Response.json(
        { setup: false },
        {
          headers: {
            "set-cookie": "hq_session=sample; HttpOnly; Path=/api/auth",
          },
        },
      );
    },
  );
  assert.equal(response.status, 200);
  assert.match(response.headers.get("cache-control") ?? "", /no-store/);
  assert.match(response.headers.get("set-cookie") ?? "", /HttpOnly/);
});
test("forwards every Set-Cookie header separately", async () => {
  const response = await forward(post(), "login", async () => {
    const headers = new Headers();
    headers.append("set-cookie", "hq_session=old; Path=/api/auth; Max-Age=0");
    headers.append("set-cookie", "hq_session=new; Path=/api");
    return Response.json({ setup: false }, { headers });
  });
  assert.deepEqual(response.headers.getSetCookie(), [
    "hq_session=old; Path=/api/auth; Max-Age=0",
    "hq_session=new; Path=/api",
  ]);
});
test("relays a 204 without trying to parse a body", async () => {
  const response = await forwardItems(
    request("items", "DELETE", first),
    first,
    async () => new Response(null, { status: 204 }),
  );
  assert.equal(response.status, 204);
  assert.equal(await response.text(), "");
});
test("relays the bank callback redirect with its location", async () => {
  const response = await forwardFinance(
    request("finance", "GET", "connections/callback"),
    "connections/callback",
    async () =>
      new Response(null, {
        status: 303,
        headers: { location: "http://localhost:3000/#/finance" },
      }),
  );
  assert.equal(response.status, 303);
  assert.equal(
    response.headers.get("location"),
    "http://localhost:3000/#/finance",
  );
});
test("prefers the current session cookie over a legacy path cookie", async () => {
  const response = await forward(
    post({ cookie: "hq_session=legacy; unrelated=private; hq_session=fresh" }),
    "activity",
    async (_url, init) => {
      assert.equal(
        new Headers(init?.headers).get("cookie"),
        "hq_session=fresh",
      );
      return Response.json({ setup: false });
    },
  );
  assert.equal(response.status, 200);
});

const first = "11111111-1111-1111-1111-111111111111";
const second = "22222222-2222-2222-2222-222222222222";

/**
 * @param {string} root
 * @param {string} method
 * @param {string} path
 * @param {Record<string,string>} changes
 */
function request(root, method, path, changes = {}) {
  return new Request(`${origin}/api/${root}${path ? `/${path}` : ""}`, {
    method,
    headers: { ...headers, ...changes },
    body: method === "GET" ? undefined : "{}",
  });
}

test("endeavours forward only the session cookie to the API", async () => {
  const response = await forwardEndeavours(
    post({ cookie: "unrelated=private; hq_session=sample" }),
    "",
    async (url, init) => {
      assert.equal(String(url), "http://127.0.0.1:8000/api/endeavours");
      assert.equal(
        new Headers(init?.headers).get("cookie"),
        "hq_session=sample",
      );
      return Response.json([], { status: 200 });
    },
  );
  assert.equal(response.status, 200);
  assert.match(response.headers.get("cache-control") ?? "", /no-store/);
});

test("endeavours list forwards a GET without a body", async () => {
  const request = new Request(origin, {
    method: "GET",
    headers: { host: "localhost:3100" },
  });
  const response = await forwardEndeavours(request, "", async (_url, init) => {
    assert.equal(init?.body, undefined);
    return Response.json([], { status: 200 });
  });
  assert.equal(response.status, 200);
});

test("endeavours allow exactly the container method and path matrix", async () => {
  const allowed = [
    ["GET", ""],
    ["POST", ""],
    ["GET", first],
    ["PATCH", first],
    ["POST", `${first}/archive`],
    ["POST", `${first}/restore`],
    ["DELETE", first],
  ];
  for (const [method, path] of allowed) {
    const response = await forwardEndeavours(
      request("endeavours", method, path),
      path,
      async (url, init) => {
        assert.equal(init?.method, method);
        assert.equal(
          String(url),
          `http://127.0.0.1:8000/api/endeavours${path ? `/${path}` : ""}`,
        );
        return Response.json([], { status: 200 });
      },
    );
    assert.equal(response.status, 200, `${method} ${path}`);
  }
});

test("endeavours reject every other method and path before forwarding", async () => {
  const rejected = [
    ["PUT", ""],
    ["DELETE", ""],
    ["POST", first],
    ["GET", `${first}/archive`],
    ["GET", `${first}/restore`],
    ["PATCH", `${first}/archive`],
    ["POST", `${first}/move`],
    ["GET", `${first}/items`],
    ["POST", `${first}/checkin`],
    ["DELETE", `${first}/checkin`],
    ["POST", `${first}/links`],
    ["DELETE", `${first}/links/${second}`],
    ["GET", "not-a-uuid"],
    ["GET", "../docs"],
  ];
  for (const [method, path] of rejected) {
    let forwarded = false;
    const response = await forwardEndeavours(
      request("endeavours", method, path),
      path,
      async () => {
        forwarded = true;
        return Response.json({});
      },
    );
    assert.equal(response.status, 404, `${method} ${path}`);
    assert.equal(forwarded, false, `${method} ${path}`);
  }
});

test("items allow exactly the item method and path matrix", async () => {
  const allowed = [
    ["GET", ""],
    ["POST", ""],
    ["GET", first],
    ["PATCH", first],
    ["POST", `${first}/move`],
    ["POST", `${first}/archive`],
    ["POST", `${first}/restore`],
    ["POST", `${first}/links`],
    ["POST", `${first}/checkin`],
    ["DELETE", `${first}/checkin`],
    ["DELETE", `${first}/links/${second}`],
    ["DELETE", first],
  ];
  for (const [method, path] of allowed) {
    const response = await forwardItems(
      request("items", method, path),
      path,
      async (url, init) => {
        assert.equal(init?.method, method);
        assert.equal(
          String(url),
          `http://127.0.0.1:8000/api/items${path ? `/${path}` : ""}`,
        );
        return Response.json([], { status: 200 });
      },
    );
    assert.equal(response.status, 200, `${method} ${path}`);
  }
});

test("items reject every other method and path before forwarding", async () => {
  const rejected = [
    ["PUT", ""],
    ["DELETE", ""],
    ["POST", first],
    ["GET", `${first}/move`],
    ["PATCH", `${first}/move`],
    ["GET", `${first}/archive`],
    ["DELETE", `${first}/archive`],
    ["GET", `${first}/checkin`],
    ["PUT", `${first}/checkin`],
    ["DELETE", `${first}/links`],
    ["PATCH", `${first}/links/${second}`],
    ["GET", `${first}/links/${second}`],
    ["POST", `${first}/move/${second}`],
    ["POST", `${first}/checkin/${second}`],
    ["DELETE", `${first}/links/${second}/${first}`],
    ["GET", "not-a-uuid"],
    ["GET", "../docs"],
  ];
  for (const [method, path] of rejected) {
    let forwarded = false;
    const response = await forwardItems(
      request("items", method, path),
      path,
      async () => {
        forwarded = true;
        return Response.json({});
      },
    );
    assert.equal(response.status, 404, `${method} ${path}`);
    assert.equal(forwarded, false, `${method} ${path}`);
  }
});

test("container writes keep the CSRF and origin guard", async () => {
  const writes = [
    ["POST", ""],
    ["PATCH", first],
    ["POST", `${first}/archive`],
    ["POST", `${first}/restore`],
  ];
  for (const [method, path] of writes) {
    assert.equal(
      (
        await forwardEndeavours(
          request("endeavours", method, path, {
            origin: "https://other.invalid",
          }),
          path,
        )
      ).status,
      403,
    );
    assert.equal(
      (
        await forwardEndeavours(
          request("endeavours", method, path, { "x-hq-request": "" }),
          path,
        )
      ).status,
      403,
    );
  }
});

test("item writes keep the CSRF and origin guard", async () => {
  const writes = [
    ["POST", ""],
    ["PATCH", first],
    ["POST", `${first}/move`],
    ["POST", `${first}/archive`],
    ["POST", `${first}/restore`],
    ["POST", `${first}/links`],
    ["POST", `${first}/checkin`],
    ["DELETE", `${first}/checkin`],
    ["DELETE", `${first}/links/${second}`],
  ];
  for (const [method, path] of writes) {
    assert.equal(
      (
        await forwardItems(
          request("items", method, path, { origin: "https://other.invalid" }),
          path,
        )
      ).status,
      403,
    );
    assert.equal(
      (
        await forwardItems(
          request("items", method, path, { "x-hq-request": "" }),
          path,
        )
      ).status,
      403,
    );
  }
});

const note = "UmVhZG1lLm1k";

test("notes forward GET list and detail with only the session cookie", async () => {
  const cases = [
    ["", "http://127.0.0.1:8000/api/notes"],
    [note, `http://127.0.0.1:8000/api/notes/${note}`],
  ];
  for (const [path, url] of cases) {
    const response = await forwardNotes(
      request("notes", "GET", path, {
        cookie: "unrelated=private; hq_session=sample",
      }),
      path,
      async (received, init) => {
        assert.equal(String(received), url);
        assert.equal(init?.method, "GET");
        assert.equal(init?.body, undefined);
        assert.equal(
          new Headers(init?.headers).get("cookie"),
          "hq_session=sample",
        );
        return Response.json({ vault: "PersonalHQNotes", notes: [] });
      },
    );
    assert.equal(response.status, 200);
    assert.match(response.headers.get("cache-control") ?? "", /no-store/);
  }
});

test("notes forward list, create and update only", async () => {
  /** @type {[string, string, number][]} */
  const cases = [
    ["GET", "", 200],
    ["POST", "", 201],
    ["GET", first, 200],
    ["PATCH", first, 200],
    ["DELETE", first, 404],
    ["PUT", "", 404],
  ];
  for (const [method, suffix, status] of cases) {
    const response = await forwardNotes(
      request("notes", method, suffix, {
        cookie: "unrelated=private; hq_session=sample",
      }),
      suffix,
      async (_url, init) => {
        assert.equal(
          new Headers(init?.headers).get("cookie"),
          "hq_session=sample",
        );
        return Response.json({}, { status });
      },
    );
    assert.equal(response.status, status, `${method} ${suffix}`);
  }
});

test("note writes keep the CSRF and origin guard", async () => {
  const writes = [
    ["POST", ""],
    ["PATCH", note],
  ];
  for (const [method, path] of writes) {
    assert.equal(
      (
        await forwardNotes(
          request("notes", method, path, {
            origin: "https://other.invalid",
          }),
          path,
        )
      ).status,
      403,
    );
    assert.equal(
      (
        await forwardNotes(
          request("notes", method, path, { "x-hq-request": "" }),
          path,
        )
      ).status,
      403,
    );
  }
});

test("notes reject every other method and path before forwarding", async () => {
  const rejected = [
    ["PUT", ""],
    ["DELETE", ""],
    ["PATCH", ""],
    ["DELETE", note],
    ["POST", note],
    ["GET", `${first}/extra`],
    ["PATCH", `${first}/extra`],
    ["GET", "nested/note"],
    ["GET", "../docs"],
    ["GET", "not a note"],
    ["GET", "cGFkZGluZz0="],
    ["GET", "note.md"],
    ["POST", "note.md"],
    ["PATCH", "../docs"],
  ];
  for (const [method, path] of rejected) {
    let forwarded = false;
    const response = await forwardNotes(
      request("notes", method, path),
      path,
      async () => {
        forwarded = true;
        return Response.json({});
      },
    );
    assert.equal(response.status, 404, `${method} ${path}`);
    assert.equal(forwarded, false, `${method} ${path}`);
  }
});

test("notes keep the trusted host and origin guard for reads", async () => {
  let forwarded = false;
  const untrusted = await forwardNotes(
    new Request(`${origin}/api/notes`, {
      method: "GET",
      headers: { host: "other.invalid" },
    }),
    "",
    async () => {
      forwarded = true;
      return Response.json({ vault: "PersonalHQNotes", notes: [] });
    },
  );
  assert.equal(untrusted.status, 403);
  const crossOrigin = await forwardNotes(
    request("notes", "GET", "", { origin: "https://other.invalid" }),
    "",
    async () => {
      forwarded = true;
      return Response.json({ vault: "PersonalHQNotes", notes: [] });
    },
  );
  assert.equal(crossOrigin.status, 403);
  assert.equal(forwarded, false);
});

test("note writes accept large vault bodies and reject anything over the cap", async () => {
  const text = JSON.stringify({ body: "x".repeat(300 * 1024) });
  let forwarded = "";
  const response = await forwardNotes(
    new Request(`${origin}/api/notes/${first}`, {
      method: "PATCH",
      headers,
      body: text,
    }),
    first,
    async (_url, init) => {
      forwarded = String(init?.body);
      return Response.json({ id: first });
    },
  );
  assert.equal(response.status, 200);
  assert.equal(forwarded.length, text.length);

  let sent = false;
  const tooLarge = JSON.stringify({ body: "x".repeat(321 * 1024) });
  const rejected = await forwardNotes(
    new Request(`${origin}/api/notes/${first}`, {
      method: "PATCH",
      headers,
      body: tooLarge,
    }),
    first,
    async () => {
      sent = true;
      return Response.json({ id: first });
    },
  );
  assert.equal(rejected.status, 413);
  assert.equal(sent, false);
});

test("AI usage forwards only GET with the session cookie", async () => {
  /** @type {{url:string,cookie:string|null}[]} */
  const seen = [];
  const response = await forwardAiUsage(
    new Request(`${origin}/api/ai/usage`, {
      headers: { host: "localhost:3100", cookie: "hq_session=sample" },
    }),
    async (url, init) => {
      seen.push({
        url: String(url),
        cookie: new Headers(init?.headers).get("cookie"),
      });
      return Response.json({ configured: false });
    },
  );
  assert.equal(response.status, 200);
  assert.deepEqual(seen, [
    {
      url: "http://127.0.0.1:8000/api/ai/usage",
      cookie: "hq_session=sample",
    },
  ]);
  assert.equal(
    (await forwardAiUsage(post(), async () => Response.json({}))).status,
    404,
  );
});

const memoryId = "0f8fad5b-d9cb-469f-a165-70867728950e";

test("memories forward list, add, edit and delete only", async () => {
  /** @type {{url:string,method:string|undefined,cookie:string|null}[]} */
  const seen = [];
  /** @param {RequestInfo|URL} url @param {RequestInit|undefined} init */
  const send = async (url, init) => {
    seen.push({
      url: String(url),
      method: init?.method,
      cookie: new Headers(init?.headers).get("cookie"),
    });
    return Response.json({});
  };
  for (const [method, path] of [
    ["GET", ""],
    ["POST", ""],
    ["PATCH", memoryId],
    ["DELETE", memoryId],
  ]) {
    const response = await forwardMemories(
      request("memories", method, path, { cookie: "hq_session=sample" }),
      path,
      send,
    );
    assert.equal(response.status, 200);
  }
  assert.deepEqual(
    seen.map((entry) => `${entry.method} ${entry.url}`),
    [
      "GET http://127.0.0.1:8000/api/memories",
      "POST http://127.0.0.1:8000/api/memories",
      `PATCH http://127.0.0.1:8000/api/memories/${memoryId}`,
      `DELETE http://127.0.0.1:8000/api/memories/${memoryId}`,
    ],
  );
  assert.equal(seen[0].cookie, "hq_session=sample");
  assert.equal(
    (
      await forwardMemories(
        request("memories", "GET", memoryId),
        memoryId,
        send,
      )
    ).status,
    404,
  );
  assert.equal(
    (
      await forwardMemories(
        request("memories", "POST", memoryId),
        memoryId,
        send,
      )
    ).status,
    404,
  );
  assert.equal(
    (
      await forwardMemories(
        request("memories", "POST", "", { origin: "https://evil.invalid" }),
        "",
        send,
      )
    ).status,
    403,
  );
});

test("reports use their allowlist", async () => {
  /** @type {{url:string,method:string|undefined,cookie:string|null}[]} */
  const seen = [];
  /** @param {RequestInfo|URL} url @param {RequestInit|undefined} init */
  const send = async (url, init) => {
    seen.push({
      url: String(url),
      method: init?.method,
      cookie: new Headers(init?.headers).get("cookie"),
    });
    return Response.json({});
  };
  const allowed = [
    ["GET", ""],
    ["POST", "daily"],
    ["POST", "weekly"],
    ["GET", "failures"],
    ["POST", `failures/${memoryId}/resolve`],
    ["GET", memoryId],
  ];
  for (const [method, path] of allowed) {
    const response = await forwardReports(
      request("reports", method, path, { cookie: "hq_session=sample" }),
      path,
      send,
    );
    assert.equal(response.status, 200, `${method} ${path}`);
  }
  assert.equal(
    (await forwardReports(request("reports", "POST", ""), "", send)).status,
    404,
  );
  assert.equal(
    (await forwardReports(request("reports", "GET", "daily"), "daily", send))
      .status,
    404,
  );
  assert.equal(
    (await forwardReports(request("reports", "GET", "bogus"), "bogus", send))
      .status,
    404,
  );
  assert.equal(seen[0].cookie, "hq_session=sample");
  assert.equal(seen[0].url, "http://127.0.0.1:8000/api/reports");
  assert.equal(
    seen.at(-1)?.url,
    `http://127.0.0.1:8000/api/reports/${memoryId}`,
  );
});

test("accepts the loopback alias around a configured origin", async () => {
  process.env.HQ_WEB_ORIGIN = "http://localhost:3100";
  try {
    const response = await forward(
      post({ origin: "http://127.0.0.1:3100", host: "127.0.0.1:3100" }),
      "login",
      async (_url, init) => {
        assert.equal(
          new Headers(init?.headers).get("origin"),
          "http://127.0.0.1:3100",
        );
        return Response.json({ setup: false });
      },
    );
    assert.equal(response.status, 200);
  } finally {
    delete process.env.HQ_WEB_ORIGIN;
  }
});

test("finance forwards month and filter query strings", async () => {
  /** @type {string[]} */
  const seen = [];
  /** @param {RequestInfo | URL} url */
  const send = async (url) => {
    seen.push(String(url));
    return Response.json({ rows: [], total: 0 });
  };
  const response = await forwardFinance(
    new Request(
      `${origin}/api/finance/transactions?month=2026-02&limit=200&offset=40`,
      { headers },
    ),
    "transactions",
    send,
  );
  assert.equal(response.status, 200);
  assert.equal(
    seen[0],
    "http://127.0.0.1:8000/api/finance/transactions?month=2026-02&limit=200&offset=40",
  );
  await forwardFinance(
    new Request(`${origin}/api/finance/overview?month=2026-02`, { headers }),
    "overview",
    send,
  );
  assert.equal(
    seen[1],
    "http://127.0.0.1:8000/api/finance/overview?month=2026-02",
  );
});

test("finance forwards the ledger routes and rejects unknown paths", async () => {
  /** @type {string[]} */
  const calls = [];
  /** @param {RequestInfo | URL} url @param {RequestInit} [init] */
  const send = async (url, init) => {
    const target = url instanceof URL ? url : new URL(String(url));
    calls.push(`${init?.method} ${target.pathname}`);
    return Response.json({ ok: true });
  };
  const cases = [
    ["GET", "overview", "/api/finance/overview"],
    ["GET", "transactions", "/api/finance/transactions"],
    ["POST", "transactions/import", "/api/finance/transactions/import"],
    [
      "POST",
      "transactions/import/analyze",
      "/api/finance/transactions/import/analyze",
    ],
    [
      "PATCH",
      `transactions/${first}/annotations`,
      `/api/finance/transactions/${first}/annotations`,
    ],
    ["PUT", `budgets/${first}/period`, `/api/finance/budgets/${first}/period`],
    ["POST", "accounts", "/api/finance/accounts"],
    ["DELETE", `accounts/${first}`, `/api/finance/accounts/${first}`],
    ["GET", "connections", "/api/finance/connections"],
    ["GET", "connections/meta", "/api/finance/connections/meta"],
    ["GET", "connections/aspsps", "/api/finance/connections/aspsps"],
    ["GET", "connections/callback", "/api/finance/connections/callback"],
    ["POST", "connections/start", "/api/finance/connections/start"],
    [
      "POST",
      `connections/${first}/sync`,
      `/api/finance/connections/${first}/sync`,
    ],
    ["DELETE", `connections/${first}`, `/api/finance/connections/${first}`],
  ];
  for (const [method, path, expected] of cases) {
    const response = await forwardFinance(
      request("finance", method, path),
      path,
      send,
    );
    assert.equal(response.status, 200, `${method} ${path}`);
    assert.equal(calls.at(-1), `${method} ${expected}`);
  }
  const refused = await forwardFinance(
    request("finance", "POST", "transactions/unknown"),
    "transactions/unknown",
    send,
  );
  assert.equal(refused.status, 404);
});
