"use client";
import { useEffect, useRef, useState, type ReactNode } from "react";

/** Lazy WebGL canvas. If 3D isn't available, the optional fallback is shown instead. */
export default function Scene3D({kind,className="",fallback=null}:{kind:"idle"|"orbit";className?:string;fallback?:ReactNode}) {
  const canvas=useRef<HTMLCanvasElement>(null);
  const [failed,setFailed]=useState(false);
  const [ready,setReady]=useState(false);
  useEffect(()=>{
    let cleanup=()=>{};
    let alive=true;
    import("./plane-scene").then((scene)=>{
      if(!alive||!canvas.current) return;
      try {
        const reduced=window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        cleanup=(kind==="idle"?scene.idlePlane:scene.orbitPlane)(canvas.current,reduced);
        setReady(true);
      } catch { setFailed(true); }
    }).catch(()=>{ if(alive) setFailed(true); });
    return ()=>{alive=false;cleanup();};
  },[kind]);
  if(failed) return <>{fallback}</>;
  return <canvas ref={canvas} className={`scene-3d ${ready?"scene-ready":""} ${className}`} aria-hidden="true"/>;
}
