const writes = new Set(["setup", "login", "logout", "activity", "profile"]);
const privateHeaders = {
  "Cache-Control": "private, no-store",
  "X-Content-Type-Options": "nosniff",
};
/** @param {number} status @param {string} detail */
function error(status, detail) {
  return Response.json({ detail }, { status, headers: privateHeaders });
}

/** @param {Request} request */
function expectedOrigin(request) {
  const configured = process.env.HQ_WEB_ORIGIN?.replace(/\/$/, "");
  const host = request.headers.get("host");
  if (configured) {
    try {
      const url = new URL(configured);
      const port = process.env.HQ_WEB_PORT || "3100";
      const loopback =
        host === `localhost:${port}` || host === `127.0.0.1:${port}`;
      if (host && url.host !== host && loopback)
        return `${url.protocol}//${host}`;
      return configured;
    } catch {}
  }
  return `${new URL(request.url).protocol}//${host}`;
}

/** @param {Request} request */
function trusted(request) {
  const port = process.env.HQ_WEB_PORT || "3100";
  const host = request.headers.get("host");
  const configured = process.env.HQ_WEB_ORIGIN;
  if (configured) {
    try {
      if (host === new URL(configured).host) return true;
    } catch {
      return false;
    }
  }
  return host === `localhost:${port}` || host === `127.0.0.1:${port}`;
}

/** @param {Request} request @param {boolean} write */
function guard(request, write) {
  if (!trusted(request)) return error(403, "Untrusted host.");
  const origin = request.headers.get("origin");
  const expected = expectedOrigin(request);
  if (origin && origin !== expected)
    return error(403, "Request refused. Reload and try again.");
  if (
    write &&
    (origin !== expected ||
      request.headers.get("x-hq-request") !== "1" ||
      request.headers
        .get("content-type")
        ?.split(";")[0]
        .trim()
        .toLowerCase() !== "application/json")
  )
    return error(403, "Request refused. Reload and try again.");
  return null;
}

/** @param {Request} request */
async function read(request) {
  const reader = request.body?.getReader();
  const chunks = [];
  let size = 0;
  while (reader) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.length;
    if (size > 320 * 1024) {
      void reader.cancel();
      return null;
    }
    chunks.push(value);
  }
  return Buffer.concat(chunks).toString("utf8");
}

/**
 * Forward an allowlisted request to FastAPI, keeping only the session cookie.
 * @param {Request} request @param {URL} url @param {typeof fetch} send
 */
async function relay(request, url, send) {
  const headers = new Headers();
  const sessions = [
    ...(request.headers.get("cookie") ?? "").matchAll(
      /(?:^|;\s*)hq_session=([A-Za-z0-9_-]+)/g,
    ),
  ];
  const session = sessions.at(-1)?.[1];
  if (session) headers.set("cookie", `hq_session=${session}`);
  let body;
  if (request.method !== "GET") {
    headers.set("origin", expectedOrigin(request));
    headers.set("content-type", "application/json");
    headers.set("x-hq-request", "1");
    body = await read(request);
    if (body === null) return error(413, "Request too large.");
  }
  try {
    const upstream = await send(url, {
      method: request.method,
      headers,
      body,
      cache: "no-store",
      redirect: "manual",
      signal: AbortSignal.timeout(15000),
    });
    if (upstream.status >= 500) throw new Error("Unavailable");
    let result;
    if (upstream.status >= 300 && upstream.status < 400) {
      result = new Response(null, {
        status: upstream.status,
        headers: privateHeaders,
      });
      const location = upstream.headers.get("location");
      if (location) result.headers.set("location", location);
    } else if (upstream.status === 204) {
      result = new Response(null, {
        status: 204,
        headers: privateHeaders,
      });
    } else {
      result = Response.json(await upstream.json(), {
        status: upstream.status,
        headers: privateHeaders,
      });
    }
    const cookies = upstream.headers.getSetCookie?.() ?? [];
    if (cookies.length) {
      for (const value of cookies) result.headers.append("set-cookie", value);
    } else {
      const value = upstream.headers.get("set-cookie");
      if (value) result.headers.set("set-cookie", value);
    }
    const retry = upstream.headers.get("retry-after");
    if (retry) result.headers.set("retry-after", retry);
    return result;
  } catch {
    return error(503, "Personal HQ is temporarily unavailable. Try again.");
  }
}

/** @param {Request} request @param {string} action @param {typeof fetch} send */
export async function forward(request, action, send = fetch) {
  const write = request.method === "POST";
  if (
    write ? !writes.has(action) : request.method !== "GET" || action !== "state"
  )
    return error(404, "Unknown request.");
  const refused = guard(request, write);
  if (refused) return refused;
  return relay(
    request,
    new URL(
      `/api/auth/${action}`,
      process.env.HQ_API_URL || "http://127.0.0.1:8000",
    ),
    send,
  );
}

const uuid = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
const endeavourPath = new RegExp(`^(?:${uuid}(?:/(archive|restore))?)?$`);
const itemPath = new RegExp(
  `^(?:${uuid}(?:/(move|archive|restore|links|checkin)(?:/(${uuid}))?)?)?$`,
);
const notePath = /^(?:[A-Za-z0-9_-]+)?$/;
const memoryPath = new RegExp(`^(?:${uuid})?$`);
const reportPath = new RegExp(
  `^(?:(daily|weekly)|failures(?:/${uuid}/resolve)?|${uuid})?$`,
);
const financePath = new RegExp(
  `^(?:entries(?:/${uuid})?|budgets(?:/${uuid}(?:/period)?)?|goals(?:/${uuid})?|accounts(?:/${uuid})?|transactions|transactions/import|transactions/import/analyze|transactions/${uuid}/annotations|overview|connections|connections/(?:start|callback|aspsps|meta)|connections/${uuid}(?:/sync)?)?$`,
);
const travelPath = new RegExp(`^(?:trips(?:/${uuid})?)?$`);

/** @param {string} method @param {string} path */
function allowEndeavour(method, path) {
  const match = endeavourPath.exec(path);
  if (!match) return false;
  const [, action] = match;
  if (!path) return method === "GET" || method === "POST";
  if (!action)
    return method === "GET" || method === "PATCH" || method === "DELETE";
  return action === "archive" || action === "restore"
    ? method === "POST"
    : false;
}

/** @param {string} method @param {string} path */
function allowItem(method, path) {
  const match = itemPath.exec(path);
  if (!match) return false;
  const [, action, target] = match;
  if (!path) return method === "GET" || method === "POST";
  if (!action)
    return method === "GET" || method === "PATCH" || method === "DELETE";
  if (target) return action === "links" && method === "DELETE";
  if (action === "checkin") return method === "POST" || method === "DELETE";
  return method === "POST";
}

/**
 * Check the allowlist before touching the network, then relay with the
 * usual origin, CSRF and cookie behaviour.
 * @param {Request} request @param {string} path @param {typeof fetch} send
 * @param {string} root @param {(method: string, path: string) => boolean} allow
 */
async function forwardRoot(request, path, send, root, allow) {
  if (!allow(request.method, path)) return error(404, "Unknown request.");
  const write = request.method !== "GET";
  const refused = guard(request, write);
  if (refused) return refused;
  const target = new URL(
    `${root}${path ? `/${path}` : ""}`,
    process.env.HQ_API_URL || "http://127.0.0.1:8000",
  );
  target.search = new URL(request.url).search;
  return relay(request, target, send);
}

/** @param {Request} request @param {string} path @param {typeof fetch} send */
export async function forwardEndeavours(request, path, send = fetch) {
  return forwardRoot(request, path, send, "/api/endeavours", allowEndeavour);
}

/** @param {Request} request @param {string} path @param {typeof fetch} send */
export async function forwardItems(request, path, send = fetch) {
  return forwardRoot(request, path, send, "/api/items", allowItem);
}

/** @param {string} method @param {string} path */
function allowNote(method, path) {
  if (!notePath.test(path)) return false;
  if (!path) return method === "GET" || method === "POST";
  return method === "GET" || method === "PATCH";
}

/** @param {Request} request @param {string} path @param {typeof fetch} send */
export async function forwardNotes(request, path, send = fetch) {
  return forwardRoot(request, path, send, "/api/notes", allowNote);
}

/** @param {string} method @param {string} path */
function allowMemory(method, path) {
  if (!memoryPath.test(path)) return false;
  if (!path) return method === "GET" || method === "POST";
  return method === "PATCH" || method === "DELETE";
}

/** @param {Request} request @param {string} path @param {typeof fetch} send */
export async function forwardMemories(request, path, send = fetch) {
  return forwardRoot(request, path, send, "/api/memories", allowMemory);
}

/** @param {string} method @param {string} path */
function allowReport(method, path) {
  if (!reportPath.test(path)) return false;
  if (!path) return method === "GET";
  if (path === "daily" || path === "weekly") return method === "POST";
  if (path === "failures") return method === "GET";
  if (path.startsWith("failures/")) return method === "POST";
  return method === "GET";
}

/** @param {Request} request @param {string} path @param {typeof fetch} send */
export async function forwardReports(request, path, send = fetch) {
  return forwardRoot(request, path, send, "/api/reports", allowReport);
}

/** @param {string} method @param {string} path */
function allowFinance(method, path) {
  if (!financePath.test(path)) return false;
  if (!path) return method === "GET";
  if (path === "overview" || path === "connections") return method === "GET";
  if (
    path === "connections/meta" ||
    path === "connections/aspsps" ||
    path === "connections/callback"
  )
    return method === "GET";
  if (path === "connections/start") return method === "POST";
  if (path.startsWith("connections/")) {
    const [, , action] = path.split("/");
    return action === "sync" ? method === "POST" : method === "DELETE";
  }
  if (path === "transactions") return method === "GET";
  if (path === "transactions/import" || path === "transactions/import/analyze")
    return method === "POST";
  if (path.startsWith("transactions/")) {
    return path.endsWith("/annotations") && method === "PATCH";
  }
  if (path === "accounts") return method === "GET" || method === "POST";
  if (path.startsWith("accounts/"))
    return method === "PATCH" || method === "DELETE";
  const [root, id, action] = path.split("/");
  if (!["entries", "budgets", "goals"].includes(root)) return false;
  if (root === "budgets" && id && action === "period") return method === "PUT";
  if (!id) return method === "GET" || method === "POST";
  return method === "PATCH" || method === "DELETE";
}

/** @param {Request} request @param {string} path @param {typeof fetch} send */
export async function forwardFinance(request, path, send = fetch) {
  return forwardRoot(request, path, send, "/api/finance", allowFinance);
}

/** @param {string} method @param {string} path */
function allowTravel(method, path) {
  if (!travelPath.test(path)) return false;
  if (!path) return false;
  if (path === "trips") return method === "GET" || method === "POST";
  return method === "PATCH" || method === "DELETE";
}

/** @param {Request} request @param {string} path @param {typeof fetch} send */
export async function forwardTravel(request, path, send = fetch) {
  return forwardRoot(request, path, send, "/api/travel", allowTravel);
}

/** @param {Request} request @param {typeof fetch} send */
export async function forwardAiChat(request, send = fetch) {
  if (request.method !== "GET") return error(404, "Unknown request.");
  const refused = guard(request, false);
  if (refused) return refused;
  return relay(
    request,
    new URL(
      "/api/ai/chat-link",
      process.env.HQ_API_URL || "http://127.0.0.1:8000",
    ),
    send,
  );
}

/** @param {Request} request @param {typeof fetch} send */
export async function forwardAiUsage(request, send = fetch) {
  if (request.method !== "GET") return error(404, "Unknown request.");
  const refused = guard(request, false);
  if (refused) return refused;
  return relay(
    request,
    new URL("/api/ai/usage", process.env.HQ_API_URL || "http://127.0.0.1:8000"),
    send,
  );
}

/** @param {Request} request @param {typeof fetch} send */
export async function forwardAiFocus(request, send = fetch) {
  if (request.method !== "POST" && request.method !== "DELETE")
    return error(404, "Unknown request.");
  const refused = guard(request, true);
  if (refused) return refused;
  return relay(
    request,
    new URL("/api/ai/focus", process.env.HQ_API_URL || "http://127.0.0.1:8000"),
    send,
  );
}
