import { forwardToFastAPI } from "@/lib/fastapi-gateway";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 60;

type Context = {params:Promise<{path:string[]}>};
async function proxy(request:Request,context:Context) {
  const {path}=await context.params;
  return forwardToFastAPI(request,path);
}
export {proxy as GET,proxy as HEAD,proxy as POST,proxy as PUT,proxy as PATCH,proxy as DELETE,proxy as OPTIONS};
