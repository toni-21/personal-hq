import { forwardMemories } from "../../auth/forward.mjs";

export const dynamic = "force-dynamic";

async function handle(
  request: Request,
  context: { params: Promise<{ path?: string[] }> },
) {
  const path = ((await context.params).path ?? []).join("/");
  return forwardMemories(request, path);
}

export { handle as GET, handle as POST, handle as PATCH, handle as DELETE };
