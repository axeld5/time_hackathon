// Same-origin proxy to the BiscuitPilot API: the browser calls /api/... on the UI, and this handler forwards the
// call to API_ORIGIN, read at run time (server-only env var). No CORS, and the API can move without a rebuild.
// Only the method, path, query, JSON body and a few headers are forwarded: never cookies or credentials.

const TIMEOUT_MS = 120_000; // above the slowest API route (ClickHouse Cloud waking up takes ~30-60 s)
const FORWARDED_RESPONSE_HEADERS = ["content-type", "location", "cache-control", "retry-after"];

function origin(): string | null {
  const raw = process.env.API_ORIGIN?.trim();
  return raw ? raw.replace(/\/+$/, "") : null;
}

async function forward(request: Request, ctx: RouteContext<"/api/[...path]">): Promise<Response> {
  const base = origin();
  if (!base) return Response.json({ detail: "API_ORIGIN is not set on the UI server" }, { status: 503 });
  const { path } = await ctx.params;
  if (path.some((seg) => seg === "." || seg === "..")) return Response.json({ detail: "bad path" }, { status: 400 });
  let url: URL;
  try {
    url = new URL(`${base}/api/${path.map(encodeURIComponent).join("/")}`);
  } catch {
    return Response.json({ detail: "API_ORIGIN is not a valid URL (e.g. https://api.example.com)" }, { status: 503 });
  }
  url.search = new URL(request.url).search;

  const hasBody = !["GET", "HEAD"].includes(request.method);
  const headers: Record<string, string> = { Accept: request.headers.get("accept") ?? "application/json" };
  const type = request.headers.get("content-type");
  if (hasBody && type) headers["Content-Type"] = type;

  let upstream: Response;
  try {
    upstream = await fetch(url, {
      method: request.method,
      headers,
      body: hasBody ? await request.arrayBuffer() : undefined,
      redirect: "manual",
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch (e) {
    const timedOut = e instanceof Error && e.name === "TimeoutError";
    return Response.json(
      { detail: timedOut ? "the API did not answer in time" : "the API is unreachable" },
      { status: timedOut ? 504 : 502 },
    );
  }
  const out = new Headers();
  for (const h of FORWARDED_RESPONSE_HEADERS) {
    const v = upstream.headers.get(h);
    if (v) out.set(h, v);
  }
  return new Response(upstream.body, { status: upstream.status, statusText: upstream.statusText, headers: out });
}

export { forward as DELETE, forward as GET, forward as PATCH, forward as POST, forward as PUT };
