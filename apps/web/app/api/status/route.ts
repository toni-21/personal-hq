export const dynamic = "force-dynamic";
export async function GET() {
  let ready = false;
  try {
    const response = await fetch(
      new URL("/ready", process.env.HQ_API_URL ?? "http://127.0.0.1:8000"),
      { cache: "no-store", signal: AbortSignal.timeout(5000) },
    );
    ready = response.ok && (await response.json()).status === "ready";
  } catch {
    ready = false;
  }
  return Response.json(
    { ready },
    { status: ready ? 200 : 503, headers: { "Cache-Control": "no-store" } },
  );
}
