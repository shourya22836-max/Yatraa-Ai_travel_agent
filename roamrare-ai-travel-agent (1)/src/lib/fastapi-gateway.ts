import "server-only";
import { spawn, type ChildProcess } from "node:child_process";
import { mkdtemp, rm } from "node:fs/promises";
import http, { type IncomingHttpHeaders } from "node:http";
import https from "node:https";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";

// Transport only. All public API behavior and storage authorization are in FastAPI.
type Backend = {socketPath:string} | {origin:URL};
type Reply = {status:number;headers:IncomingHttpHeaders;body:Buffer};
type State = {ready?:Promise<Backend>;child?:ChildProcess};
const globe=globalThis as typeof globalThis & {__roamrareFastApi?:State};
const state=globe.__roamrareFastApi??={};
const MAX_BODY=65536;

function exchange(target:Backend,path:string,method:string,headers:Record<string,string>,body:Buffer|null,timeout=35000):Promise<Reply> {
  return new Promise((resolve,reject)=>{
    const remote="origin" in target?target.origin:null;
    const transport=remote?.protocol==="https:"?https:http;
    const request=transport.request({...(remote?{hostname:remote.hostname,port:remote.port||undefined,protocol:remote.protocol}:{socketPath:(target as {socketPath:string}).socketPath}),
      path,method,headers,agent:false},response=>{
      const chunks:Buffer[]=[];
      let length=0;
      response.on("data",(chunk:Buffer)=>{
        length+=chunk.length;
        if(length>16*1024*1024){request.destroy(new Error("API response exceeded allowed size"));return;}
        chunks.push(chunk);
      });
      response.once("error",reject);
      response.once("end",()=>resolve({status:response.statusCode??502,headers:response.headers,body:Buffer.concat(chunks)}));
    });
    request.setTimeout(timeout,()=>request.destroy(new Error("API timeout")));
    request.once("error",reject);
    request.end(body);
  });
}

async function startManagedBackend():Promise<Backend> {
  const configured=process.env.ROAMRARE_FASTAPI_URL;
  if(configured){
    const origin=new URL(configured);
    if(!["http:","https:"].includes(origin.protocol)||origin.username||origin.password||origin.pathname!=="/"||origin.search||origin.hash)throw Error("ROAMRARE_FASTAPI_URL must be an HTTP(S) origin");
    return {origin};
  }
  const directory=await mkdtemp(join(tmpdir(),"roamrare-api-"));
  const target={socketPath:join(directory,"api.sock")};
  const child=spawn(process.env.ROAMRARE_PYTHON||"python3",["-B","-u","backend/run.py","--socket",target.socketPath],{
    cwd:process.cwd(),env:{...process.env,PYTHONDONTWRITEBYTECODE:"1",ROAMRARE_NODE:process.execPath},stdio:["pipe","inherit","inherit"],shell:false,
  });
  state.child=child;
  let failed=false;
  const stop=()=>{if(child.exitCode===null)child.kill("SIGTERM");};
  process.once("exit",stop);
  child.once("error",()=>{failed=true;});
  child.once("close",()=>{
    failed=true;
    process.removeListener("exit",stop);
    if(state.child===child){state.child=undefined;state.ready=undefined;}
    void rm(directory,{recursive:true,force:true}).catch(()=>{});
  });
  const deadline=Date.now()+30000;
  while(!failed&&Date.now()<deadline){
    try {
      const reply=await exchange(target,"/_ready","GET",{host:"localhost"},null,800);
      if(reply.status===200)return target;
    }catch { /* The Unix socket does not exist until Uvicorn has finished startup. */ }
    await sleep(80);
  }
  stop();
  throw Error("FastAPI failed to become ready");
}
function backend():Promise<Backend> {
  if(!state.ready)state.ready=startManagedBackend().catch(error=>{state.ready=undefined;throw error;});
  return state.ready;
}
async function boundedBody(request:Request):Promise<Buffer|null> {
  if(!request.body)return null;
  const reader=request.body.getReader();
  const chunks:Buffer[]=[];
  let bytes=0;
  try {
    while(true){
      const {done,value}=await reader.read();
      if(done)break;
      bytes+=value.byteLength;
      if(bytes>MAX_BODY){await reader.cancel();throw new RangeError("Request too large");}
      chunks.push(Buffer.from(value));
    }
    return Buffer.concat(chunks);
  } finally {reader.releaseLock();}
}
export async function forwardToFastAPI(request:Request,segments:string[]):Promise<Response> {
  if(!segments.length||segments.some(s=>!/^[-a-zA-Z0-9_][a-zA-Z0-9_.-]*$/.test(s)))return Response.json({error:"Unknown API endpoint."},{status:404});
  if(Number(request.headers.get("content-length"))>MAX_BODY)return Response.json({error:"The request is too large."},{status:413});
  try {
    const url=new URL(request.url);
    const target=await backend();
    const headers:Record<string,string>={host:request.headers.get("x-forwarded-host")?.split(",")[0].trim()||request.headers.get("host")||url.host,"accept-encoding":"identity"};
    // Only RoamRare's session is passed upstream; unrelated site cookies and bearer tokens never leave the frontend.
    const cookie=request.headers.get("cookie")?.split(";").map(c=>c.trim()).find(c=>/^roamrare_session=[a-f0-9-]{36}$/.test(c));
    if(cookie)headers.cookie=cookie;
    for(const key of ["content-type","accept","origin","sec-fetch-site"]){const v=request.headers.get(key);if(v)headers[key]=v;}
    const body=await boundedBody(request);
    if(body)headers["content-length"]=String(body.length);
    const path="/api/"+segments.map(encodeURIComponent).join("/")+url.search;
    let reply:Reply;
    try {
      reply=await exchange(target,path,request.method,headers,body);
    } catch(error) {
      // A backend restart can drop a connection. Retry only read-only requests, never writes.
      if(!["GET","HEAD"].includes(request.method)) throw error;
      state.ready=undefined;
      reply=await exchange(await backend(),path,request.method,headers,body);
    }
    const out=new Headers({"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"});
    for(const key of ["content-type","x-roamrare-backend","retry-after","allow","location"]){const v=reply.headers[key];if(typeof v==="string")out.set(key,v);}
    for(const cookie of reply.headers["set-cookie"]??[])out.append("set-cookie",cookie);
    return new Response([204,205,304].includes(reply.status)||request.method==="HEAD"?null:new Uint8Array(reply.body),{status:reply.status,headers:out});
  }catch(error){
    if(error instanceof RangeError)return Response.json({error:"The request is too large."},{status:413});
    return Response.json({error:"The travel service is temporarily unavailable. Please try again."},{status:503,headers:{"Cache-Control":"no-store","Retry-After":"3"}});
  }
}
