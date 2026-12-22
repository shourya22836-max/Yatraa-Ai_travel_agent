"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowUp, ArrowUpRight, Compass, Leaf, MessageCircle, Sparkles, X } from "lucide-react";
import { defaultPreferences, type Destination, type Preferences } from "@/lib/types";
import { findDestination } from "@/lib/destinations";
import { api } from "./ui";
interface Message {id:string;role:"user"|"assistant";text:string;mode?:string;destinationIds?:string[]}
interface Props{preferences?:Preferences;destinationId?:string;onDestination:(d:Destination)=>void;hidden?:boolean;compact?:boolean}
const suggestions=["Peaceful places near Manali","A 5-day trip under ₹10,000","Somewhere beautiful for a bike trip","Make my trip luxurious"];
export default function TravelChat({preferences,destinationId,onDestination,hidden=false,compact=false}:Props){
  const [open,setOpen]=useState(false);
  const [input,setInput]=useState("");
  const [loading,setLoading]=useState(false);
  const [aiAvailable,setAIAvailable]=useState(false);
  const [messages,setMessages]=useState<Message[]>([]);
  const list=useRef<HTMLDivElement>(null);
  const field=useRef<HTMLInputElement>(null);
  useEffect(()=>{api<{aiAvailable:boolean}>("/api/recommendations").then((data)=>setAIAvailable(data.aiAvailable)).catch(()=>{});},[]);
  useEffect(()=>{if(list.current)list.current.scrollTop=list.current.scrollHeight;},[messages,loading,open]);
  useEffect(()=>{if(hidden)setOpen(false);else if(open)field.current?.focus();},[open,hidden]);
  async function send(message=input){
    const text=message.trim();if(!text||loading)return;setInput("");setLoading(true);
    setMessages((prev)=>[...prev,{id:crypto.randomUUID(),role:"user",text}]);
    try{
      const data=await api<{message:string;mode:string;destinationIds:string[]}>("/api/chat",{method:"POST",body:JSON.stringify({message:text,preferences:preferences??defaultPreferences,destinationId,history:messages.slice(-6).map((m)=>({role:m.role,content:m.text}))})});
      setMessages((prev)=>[...prev,{id:crypto.randomUUID(),role:"assistant",text:data.message,mode:data.mode,destinationIds:data.destinationIds}]);
    }catch(e){setMessages((prev)=>[...prev,{id:crypto.randomUUID(),role:"assistant",text:e instanceof Error?e.message:"Couldn't reach your guide. Please try again.",mode:"error"}]);}
    finally{setLoading(false);}
  }
  function submit(event:FormEvent){event.preventDefault();void send();}
  if(hidden)return null;
  return <div className={`travel-chat ${compact?"chat-compact":""}`}>{open&&<section className="chat-window" aria-label="RoamRare travel assistant"><header><span className="chat-avatar"><Sparkles size={21}/></span><div><strong>A little help from Roam.</strong><span><i/>{aiAvailable?"AI travel companion":"Curated travel guide · AI not connected"}</span></div><button className="icon-button" onClick={()=>setOpen(false)} aria-label="Close travel assistant"><X size={18}/></button></header>{destinationId&&<div className="chat-context"><MessageCircle size={12}/> A little help with {findDestination(destinationId)?.name}</div>}<div className="chat-messages" ref={list} aria-live="polite"><div className="chat-welcome"><div><Compass size={28} strokeWidth={1.3}/></div><h3>Hey, wanderer.</h3><p>A quieter place? A smarter budget?<br/>A little nudge towards somewhere new?</p>{!aiAvailable&&<small>I'm using our curated India guide, not live AI. All prices are estimates.</small>}</div>{messages.length===0&&<div className="chat-suggestions">{suggestions.map((text)=><button key={text} onClick={()=>void send(text)}>{text}<ArrowUpRight size={13}/></button>)}</div>}{messages.map((message)=><div className={`chat-message ${message.role}`} key={message.id}>{message.role==="assistant"&&<span className="message-source">{message.mode==="ai"?<><Sparkles size={10}/> AI-assisted guidance</>:message.mode==="error"?"A small detour":<><Leaf size={10}/> Curated guidance · not live AI</>}</span>}<p>{message.text}</p>{message.destinationIds&&message.destinationIds.length>0&&<div className="chat-destinations">{message.destinationIds.map((id)=>{const d=findDestination(id);return d?<button key={id} onClick={()=>onDestination(d)}><img src={d.image} alt=""/><span>{d.name}</span><ArrowUpRight size={12}/></button>:null;})}</div>}</div>)}{loading&&<div className="chat-thinking" role="status"><span/><span/><span/><small>A little thoughtfulness takes a moment…</small></div>}</div><form className="chat-input" onSubmit={submit}><input ref={field} aria-label="Ask your travel guide" value={input} onChange={(e)=>setInput(e.target.value)} placeholder="Where's your mind wandering?" maxLength={2000} disabled={loading}/><button type="submit" disabled={!input.trim()||loading} aria-label="Send message"><ArrowUp size={18}/></button></form><div className="chat-footer"><Leaf size={10}/> Travel thoughtfully. Verify before you book.</div></section>}<button className={`chat-launcher ${open?"chat-is-open":""}`} onClick={()=>setOpen(!open)} aria-label={open?"Close travel assistant":"Open RoamRare travel assistant"} aria-expanded={open}>{open?<X size={22}/>:<><span className="chat-launcher-icon"><Sparkles size={21}/></span><span>A little travel magic</span><span className="chat-online-dot"/></>}</button></div>;
}
