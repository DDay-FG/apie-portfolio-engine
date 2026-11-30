export const dynamic = "force-dynamic";
export const runtime = "nodejs";

const INTERNAL_API_BASE_URL = (
  process.env.INTERNAL_API_BASE_URL ?? "http://127.0.0.1:8000"
).replace(/\/$/, "");

const HOP_BY_HOP_HEADERS = new Set([
  "connection",
  "content-length",
  "host",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
]);

function buildUpstreamUrl(request, pathSegments) {
  const url = new URL(request.url);
  const suffix = Array.isArray(pathSegments) ? pathSegments.join("/") : "";
  return `${INTERNAL_API_BASE_URL}/api/${suffix}${url.search}`;
}

async function proxyToApi(request, context) {
  const params = await context.params;
  const upstreamUrl = buildUpstreamUrl(request, params?.path);
  const headers = new Headers(request.headers);

  for (const headerName of HOP_BY_HOP_HEADERS) {
    headers.delete(headerName);
  }

  const init = {
    method: request.method,
    headers,
    cache: "no-store",
    redirect: "manual",
  };

  if (!["GET", "HEAD"].includes(request.method)) {
    init.body = await request.arrayBuffer();
  }

  const upstreamResponse = await fetch(upstreamUrl, init);
  const responseHeaders = new Headers(upstreamResponse.headers);

  for (const headerName of HOP_BY_HOP_HEADERS) {
    responseHeaders.delete(headerName);
  }

  return new Response(upstreamResponse.body, {
    status: upstreamResponse.status,
    headers: responseHeaders,
  });
}

export const GET = proxyToApi;
export const HEAD = proxyToApi;
export const POST = proxyToApi;
export const PUT = proxyToApi;
export const PATCH = proxyToApi;
export const DELETE = proxyToApi;
export const OPTIONS = proxyToApi;
