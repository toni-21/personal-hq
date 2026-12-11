import { forwardAiFocus } from "../../auth/forward.mjs";

export const dynamic = "force-dynamic";

export async function POST(request: Request) {
  return forwardAiFocus(request);
}

export async function DELETE(request: Request) {
  return forwardAiFocus(request);
}
