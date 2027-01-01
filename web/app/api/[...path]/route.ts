// Forwards /api/* to the API, so the browser only talks to this origin.
// API_BASE_URL is read at run time, so one build works in every environment. Some hosts only give "name:port".

const PASS_ON = ["authorization", "content-type", "idempotency-key", "x-correlation-id", "x-forwarded-for"];

async function forward(request: Request, { params }: { params: Promise<{ path: string[] }> }) {
  const address = process.env.API_BASE_URL ?? "http://127.0.0.1:8000";
  const base = address.includes("://") ? address : `http://${address}`;
  const { path } = await params;
  const target = `${base}/${path.map(encodeURIComponent).join("/")}${new URL(request.url).search}`;
  const headers = new Headers();
  for (const name of PASS_ON) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  try {
    const answer = await fetch(target, {
      method: request.method,
      headers,
      body: request.method === "GET" ? undefined : await request.text(),
      cache: "no-store",
      signal: AbortSignal.timeout(60_000),
    });
    return new Response(answer.body, {
      status: answer.status,
      headers: {
        "content-type": answer.headers.get("content-type") ?? "application/json",
        "cache-control": "no-store",
      },
    });
  } catch {
    return Response.json(
      { code: "API_UNREACHABLE", message: "The server is not answering. Trying again.", details: {}, correlation_id: null },
      { status: 502 },
    );
  }
}

export { forward as GET, forward as POST };
