import { forwardAiUsage } from "../../auth/forward.mjs";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  return forwardAiUsage(request);
}
