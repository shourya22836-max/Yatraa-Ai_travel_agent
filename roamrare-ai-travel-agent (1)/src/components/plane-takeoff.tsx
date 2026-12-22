"use client";
import { useEffect, useRef } from "react";

interface Props { origin:{x:number;y:number}; onOpen:()=>void; onDone:()=>void }

/** A 3D plane takes off from the clicked button, then the planner opens beneath it. */
export default function PlaneTakeoff({origin,onOpen,onDone}:Props) {
  const canvas=useRef<HTMLCanvasElement>(null);
  const callbacks=useRef({onOpen,onDone});
  callbacks.current={onOpen,onDone};
  useEffect(()=>{
    let alive=true, started=false, opened=false, finished=false, cancel=()=>{};
    const open=()=>{ if(!opened){opened=true;callbacks.current.onOpen();} };
    const done=()=>{ if(!finished){finished=true;open();callbacks.current.onDone();} };
    // Never keep the traveller waiting: skip the flourish if 3D is slow or unavailable.
    const slow=window.setTimeout(()=>{ if(!started) done(); },700);
    const safety=window.setTimeout(done,3500);
    import("./plane-scene").then(({flyPlane})=>{
      if(!alive||finished||!canvas.current) return;
      try { started=true; cancel=flyPlane({canvas:canvas.current,origin,onOpen:open,onDone:done}); }
      catch { done(); }
    }).catch(done);
    return ()=>{alive=false;window.clearTimeout(slow);window.clearTimeout(safety);cancel();};
  },[origin]);
  return <div className="takeoff-layer" aria-hidden="true"><canvas ref={canvas}/></div>;
}
