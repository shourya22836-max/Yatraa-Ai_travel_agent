"use client";
import { useEffect, useRef, type PointerEvent as ReactPointerEvent, type ReactNode } from "react";
import Scene3D from "./scene-3d";
import { ArrowUpRight, Compass, Leaf, Plane, Sparkles, X } from "lucide-react";
import type { Destination } from "@/lib/types";

export function Brand({small=false}: {small?:boolean}) {
  return <span className={`brand ${small?"brand-small":""}`}><span className="brand-symbol"><svg viewBox="0 0 32 32" fill="none" aria-hidden="true"><path d="M8 23V10.5C8 7.8 10.1 6 12.7 6h6.1c3.5 0 5.8 2 5.8 5.1 0 3.3-2.7 5.6-6.3 5.6H13l10.5 8.2" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round"/><path d="m13 17 3-5-6-1" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/><circle cx="8" cy="25" r="1.8" fill="currentColor"/></svg></span><span>roam<span className="brand-light">rare</span><span className="brand-dot">.</span></span></span>;
}
let openModalCount=0;
let originalBodyOverflow="";
export function Modal({children,onClose,label,className=""}:{children:ReactNode;onClose:()=>void;label:string;className?:string}) {
  const ref=useRef<HTMLDivElement>(null);
  const close=useRef(onClose); close.current=onClose;
  useEffect(()=>{
    const previous=document.activeElement as HTMLElement|null;
    if(openModalCount===0)originalBodyOverflow=document.body.style.overflow;
    openModalCount+=1;
    document.body.style.overflow="hidden";
    const timer=setTimeout(()=>ref.current?.focus(),30);
    const key=(event:KeyboardEvent)=>{
      const dialogs=document.querySelectorAll('[role="dialog"]');
      if(dialogs[dialogs.length-1]!==ref.current)return;
      if(event.key==="Escape") close.current();
      if(event.key!=="Tab"||!ref.current) return;
      const nodes=ref.current.querySelectorAll<HTMLElement>('button:not([disabled]),a[href],input:not([disabled]),select,textarea,[tabindex="0"]');
      const visible=Array.from(nodes).filter((node)=>node.getClientRects().length>0);
      const first=visible[0],last=visible[visible.length-1];
      if(!first){event.preventDefault();return;}
      if(event.shiftKey&&(document.activeElement===first||document.activeElement===ref.current)){event.preventDefault();last.focus();}
      else if(!event.shiftKey&&(document.activeElement===last||document.activeElement===ref.current)){event.preventDefault();first.focus();}
    };
    document.addEventListener("keydown",key);
    return()=>{clearTimeout(timer);openModalCount=Math.max(0,openModalCount-1);if(openModalCount===0)document.body.style.overflow=originalBodyOverflow;document.removeEventListener("keydown",key);previous?.focus();};
  },[]);
  return <div className="modal-backdrop" onMouseDown={(e)=>{if(e.target===e.currentTarget)onClose();}}><div ref={ref} tabIndex={-1} className={`modal ${className}`} role="dialog" aria-modal="true" aria-label={label}>{children}<button className="modal-close icon-button" onClick={onClose} aria-label="Close dialog"><X size={21}/></button></div></div>;
}
export function CrowdBadge({destination,compact=false}:{destination:Destination;compact?:boolean}) {
  return <span className={`crowd-badge ${destination.crowd==="Moderately Crowded"?"crowd-moderate":""}`} title={destination.crowdNote}><span className="status-dot"/>{destination.crowd}{!compact&&<span className="estimate-mark"> · est.</span>}</span>;
}
export function PlanningLoader({creating=false}:{creating?:boolean}) {
  return <div className="planning-loader" role="status" aria-live="polite"><Scene3D kind="orbit" className="loader-3d" fallback={<div className="loader-world"><span className="loader-orbit"/><span className="loader-orbit second"/><div className="loader-center"><Compass size={45} strokeWidth={1.3}/></div><Plane className="orbit-plane" size={26}/><Leaf className="loader-leaf" size={24}/><Sparkles className="loader-sparkle" size={22}/></div>}/><span className="eyebrow">A LITTLE WONDER IS ON ITS WAY</span><h2>{creating?"Making room for adventure.":"Taking the road less travelled…"}</h2><p>{creating?"Putting together your days, local discoveries, and a thoughtful budget.":"Matching your kind of travel with somewhere a little extraordinary."}</p><div className="loading-dots"><i/><i/><i/></div><small>Thoughtful suggestions. Transparent estimates. No pretend bookings.</small></div>;
}
/** Pointer-driven 3D tilt for cards and photos (mouse only; respects reduced motion). */
export function tilt(max=6) {
  return {
    onPointerMove:(event:ReactPointerEvent<HTMLElement>)=>{
      if(event.pointerType!=="mouse"||window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      const el=event.currentTarget, r=el.getBoundingClientRect();
      el.style.setProperty("--tx",((event.clientX-r.left)/r.width*2-1).toFixed(3));
      el.style.setProperty("--ty",((event.clientY-r.top)/r.height*2-1).toFixed(3));
      el.style.setProperty("--tilt",String(max));
      el.classList.add("is-tilting");
    },
    onPointerLeave:(event:ReactPointerEvent<HTMLElement>)=>{
      const el=event.currentTarget;
      el.style.setProperty("--tx","0");
      el.style.setProperty("--ty","0");
      el.classList.remove("is-tilting");
    },
  };
}
export function PartyIllustration({type}:{type:string}) {
  const count=type==="Solo"?1:type==="Couple"?2:type==="Family"?3:4;
  const colors=["#45745c","#c68a69","#8e8ac1","#c8aa64"];
  return <svg className="party-illustration" viewBox="0 0 200 145" fill="none" aria-hidden="true"><circle cx="149" cy="32" r="17" fill="#f1d9a3"/><path d="M8 119 55 62l41 52 32-40 62 45" fill="#dfe9dc"/><path d="m115 120 29-42 37 42" fill="#c6d9c4"/><path d="M8 123h184" stroke="#a9bea9" strokeWidth="2" strokeLinecap="round"/>{Array.from({length:count},(_,i)=>{const x=100+(i-(count-1)/2)*33;const child=type==="Family"&&i===2;const y=child?76:58;return <g key={i}><rect x={x-12} y={y+18} width="24" height={child?28:36} rx="10" fill={colors[i]}/><circle cx={x} cy={y+6} r={child?9:11} fill="#dfb596"/><path d={`M${x-10} ${y+4}q0-17 12-12 10 1 9 13l-6-4-5 1-4-4-6 6Z`} fill={i%2?"#664e3e":"#354b3c"}/><path d={`m${x-6} ${y+(child?44:52)}-3 ${child?7:13}m15-${child?7:13} 3 ${child?7:13}`} stroke="#4a5d56" strokeWidth="6" strokeLinecap="round"/><path d={`m${x-12} ${y+27}-6 16m30-16 6 16`} stroke="#dfb596" strokeWidth="5" strokeLinecap="round"/>{type==="Solo"&&<rect x={x+8} y={y+21} width="13" height="25" rx="5" fill="#d5ae72"/>}</g>;})}<path d="m25 123 1-17m-1 9-7-7m8 2 7-8m139 21v-14m0 5 5-6" stroke="#85a382" strokeWidth="2" strokeLinecap="round"/></svg>;
}
export function ExternalLink({href,children,className=""}:{href:string;children:ReactNode;className?:string}) {
  return <a href={href} target="_blank" rel="noopener noreferrer" className={className}>{children}<ArrowUpRight size={15}/></a>;
}
export async function api<T>(url:string,options?:RequestInit):Promise<T> {
  const response=await fetch(url,{...options,headers:{"Content-Type":"application/json",...options?.headers}});
  const data=await response.json();
  if(!response.ok)throw new Error(data.error||"Something went wrong. Please try again.");
  return data as T;
}
