import { forward } from "../forward.mjs";
export const dynamic = "force-dynamic";
async function handle(
  request: Request,
  context: { params: Promise<{ action: string }> },
) {
  return forward(request, (await context.params).action);
}

export { handle as GET, handle as POST };
