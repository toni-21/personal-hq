import { forwardReports } from "../../auth/forward.mjs";

export const dynamic = "force-dynamic";

async function handle(
  request: Request,
  context: { params: Promise<{ path?: string[] }> },
) {
  const path = ((await context.params).path ?? []).join("/");
  return forwardReports(request, path);
}

export { handle as GET, handle as POST };
