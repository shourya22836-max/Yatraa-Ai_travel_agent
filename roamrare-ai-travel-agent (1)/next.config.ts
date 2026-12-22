import type { NextConfig } from "next";
import { PHASE_PRODUCTION_BUILD } from "next/constants";
import { execFileSync } from "node:child_process";

export default function config(phase:string):NextConfig {
  // Resolve Python dependencies at build time. Runtime requests never need npm/pip
  // on a correctly prepared deployment, and an external FastAPI service can be used instead.
  if(phase===PHASE_PRODUCTION_BUILD&&!process.env.ROAMRARE_FASTAPI_URL){
    execFileSync(process.env.ROAMRARE_PYTHON||"python3",["-B","backend/run.py","--prepare"],{cwd:process.cwd(),stdio:"inherit",timeout:180000});
  }
  return {};
}
