"use client";
import { useMemo, useState } from "react";
import dynamic from "next/dynamic";
import { ArrowDownToLine, ArrowUpRight, BedDouble, Bike, Bus, CalendarDays, Car, Check, CheckCircle2, ChevronLeft, ChevronRight, Clock3, Compass, Edit3, Leaf, MapPin, Moon, Plane, Route, ShieldCheck, Sparkles, Sun, Sunrise, TrainFront, Users, UtensilsCrossed, Wallet } from "lucide-react";
import type { SavedTrip, TripActivity, TravelStyle } from "@/lib/types";
import { findDestination, money } from "@/lib/destinations";
import { Brand, ExternalLink, Modal, api } from "./ui";
import type { MapPoint } from "./trip-map";
const TripMap=dynamic(()=>import("./trip-map"),{ssr:false,loading:()=> <div className="map-loading"><Route size={27}/><span>Unfolding your little corner of the world…</span></div>});
interface Props {trip:SavedTrip;onClose:()=>void;onUpdate:(trip:SavedTrip)=>void;onCompare:()=>void;notify:(message:string)=>void}

const formatDuration=(minutes?:number)=>{
  if(!minutes||minutes<=0)return "";
  const hrs=Math.floor(minutes/60);
  const mins=minutes%60;
  if(hrs&&mins)return `${hrs} hr${hrs!==1?"s":""} ${mins} min`;
  if(hrs)return `${hrs} hr${hrs!==1?"s":""}`;
  return `${mins} min`;
};
const formatHours=(hours?:number|null)=>hours?formatDuration(Math.round(hours*60)):"";
const ModeIcon=({mode,size=14}:{mode?:string;size?:number})=>{
  switch(mode){
    case "Bike": return <Bike size={size}/>;
    case "Car": return <Car size={size}/>;
    case "Flight": return <Plane size={size}/>;
    case "Bus": return <Bus size={size}/>;
    default: return <TrainFront size={size}/>;
  }
};
const ActivityGlyph=({activity,mode}:{activity:TripActivity;mode?:string})=>{
  if(activity.kind==="transport"||activity.kind==="return")return <ModeIcon mode={mode} size={18}/>;
  if(activity.kind==="stay")return <BedDouble size={18}/>;
  if(activity.kind==="food")return <UtensilsCrossed size={18}/>;
  if(activity.kind==="explore")return <Compass size={18}/>;
  if(activity.kind==="leisure")return <Moon size={18}/>;
  return activity.time==="Morning"?<Sunrise size={18}/>:activity.time==="Afternoon"?<Sun size={18}/>:<Moon size={18}/>;
};

export default function ItineraryView({trip,onClose,onUpdate,onCompare,notify}:Props) {
  const [day,setDay]=useState(1);
  const [selected,setSelected]=useState<string|null>(null);
  const [editing,setEditing]=useState<string|null>(null);
  const [text,setText]=useState("");
  const [busy,setBusy]=useState(false);
  const d=findDestination(trip.destinationId)!;
  const p=trip.preferences;
  const itinerary=trip.itinerary;
  const budget=itinerary.budget;
  const current=itinerary.days.find((item)=>item.day===day)??itinerary.days[0];
  const perPersonTotal=budget.perPersonTotal??Math.round(budget.total/Math.max(1,p.travellers));
  const effectiveTransport=budget.transportMode||p.transport;
  const practicalTotal=budget.practicalBudgetTotal??Math.ceil(budget.total*1.12/500)*500;
  const practicalPerPerson=budget.practicalBudgetPerPerson??Math.round(practicalTotal/Math.max(1,p.travellers));
  const bufferAmount=budget.bufferAmount??(practicalTotal-budget.total);
  const residencyName=itinerary.residencyName||(p.style==="premium"?d.premiumStay:d.stay);
  const nights=Math.max(0,p.days-1);
  const residencyNightlyTotal=itinerary.residencyNightlyTotal??(nights>0?Math.round(budget.accommodation/nights):budget.accommodation);
  const residencyNightlyPerPerson=itinerary.residencyNightlyPerPerson??Math.round(residencyNightlyTotal/Math.max(1,p.travellers));
  const bestSeason=itinerary.bestSeason||d.season;
  const seasonNote=itinerary.seasonNote||`Best season for ${d.name}: ${d.season}.`;
  const points=useMemo<MapPoint[]>(()=>{
    const unique=new Set<string>();
    return trip.itinerary.days.flatMap((item)=>item.activities.map((a)=>({...a,day:item.day}))).filter((a)=>{const key=`${a.lat},${a.lng}`;if(unique.has(key))return false;unique.add(key);return true;}).map((a)=>({id:a.id,name:a.place,lat:a.lat,lng:a.lng,day:a.day}));
  },[trip.itinerary.days]);
  async function changeStyle(style:TravelStyle){
    if(style===p.style||busy)return;setBusy(true);setEditing(null);
    try{const data=await api<{trip:SavedTrip}>("/api/trips",{method:"PATCH",body:JSON.stringify({id:trip.id,action:"style",style})});onUpdate(data.trip);notify(`Your ${style} itinerary is ready and saved.`);}
    catch(error){notify(error instanceof Error?error.message:"Couldn't update your trip.");}finally{setBusy(false);}
  }
  async function saveEdit(){
    if(!text.trim()||busy)return;setBusy(true);
    try{const data=await api<{trip:SavedTrip}>("/api/trips",{method:"PATCH",body:JSON.stringify({id:trip.id,action:"edit",activityId:editing,description:text})});onUpdate(data.trip);setEditing(null);notify("A little more you. Your activity is saved.");}
    catch(error){notify(error instanceof Error?error.message:"Couldn't save this change.");}finally{setBusy(false);}
  }
  function download(){
    const transportLines=budget.transportOptions?.length?["TRANSPORT COST COMPARISON:",...budget.transportOptions.map((opt)=>`- ${opt.mode}${opt.recommended?" (recommended)":""}: ~${money(opt.total)} total (~${money(opt.perPerson)}/person)${opt.oneWayHours?` · ~${formatHours(opt.oneWayHours)} one-way`:""} — ${opt.summary}`),""]:[];
    const content=[
      `ROAMRARE — ${trip.title}`,
      `Discover Hidden Places. Travel Your Way.`,
      "",
      `${p.party} (${p.travellers} traveller${p.travellers>1?"s":""}) · ${p.days} days · ${p.style} style`,
      p.startDate?`Dates: ${p.startDate} to ${p.endDate}`:`Preferred month: ${p.month||"Flexible"}`,
      `Best season: ${bestSeason} — ${seasonNote}`,
      `Transport: ${effectiveTransport}${itinerary.transportSummary?` · ${itinerary.transportSummary}`:""}`,
      `Residency: ${residencyName}${nights>0?` (~${money(residencyNightlyTotal)}/night group · ~${money(residencyNightlyPerPerson)}/person/night)`:""}`,
      "",
      `COST SCALING (1 PERSON vs ${p.travellers} ${p.travellers===1?"PERSON":"PEOPLE"}):`,
      budget.scalingNote||`1 person: ~${money(perPersonTotal)} · ${p.travellers} people: ~${money(budget.total)}`,
      `Estimated group total: ${money(budget.total)} (not a booking quote)`,
      `Recommended practical budget (incl. ~${money(bufferAmount)} buffer): ~${money(practicalTotal)} (~${money(practicalPerPerson)}/person)`,
      itinerary.practicalBudgetNote||"",
      "",
      ...transportLines,
      ...itinerary.days.flatMap((item)=>[
        `DAY ${item.day}: ${item.title}`,
        ...item.activities.map((a)=>`${a.timeSlot?`${a.timeSlot} (${a.time})`:a.time}${a.durationMinutes?` · ${formatDuration(a.durationMinutes)}`:""}: ${a.title}\n${a.description}\nPlace: ${a.place}${a.distance?` · Approx. ${a.distance} km / ${a.travelMinutes} min`:""}${a.costEstimate?` · Est. slot cost: ~${money(a.costEstimate)}`:""}`),
        `Estimated local group cost: ${money(item.estimate)}`,
        ""
      ]),
      `FOOD: ${d.food}`,
      `STAY IDEA: ${residencyName}`,
      "",
      `BEFORE YOU GO: ${d.caution}`,
      itinerary.note,
      `Destination guide: ${d.source}`
    ].filter((line,i,arr)=>!(line===""&&arr[i-1]==="")).join("\n");
    const url=URL.createObjectURL(new Blob([content],{type:"text/plain;charset=utf-8"}));const a=document.createElement("a");a.href=url;a.download=`roamrare-${d.id}-itinerary.txt`;a.click();URL.revokeObjectURL(url);notify("Your itinerary is ready to take with you.");
  }
  const styleOptions:TravelStyle[]=["budget","balanced","premium"];
  const budgetRows=[
    {label:"A place to stay",amount:budget.accommodation,color:"#548465"},
    {label:"Local flavours",amount:budget.food,color:"#9cbb8d"},
    {label:"Little experiences",amount:budget.experiences,color:"#b2a9d4"},
    {label:"Getting around locally",amount:budget.localTransport,color:"#e4c590"},
    ...(budget.arrivalIncluded?[{label:"Return-travel allowance",amount:budget.arrival,color:"#94bccb"}]:[])
  ];
  return <Modal label={`${d.name} travel itinerary`} onClose={onClose} className="itinerary-modal"><header className="itinerary-top"><Brand small/><span><CheckCircle2 size={14}/> SAVED TO MY TRIPS</span></header><div className="itinerary-banner"><img src={d.image} alt={d.imageNote}/><div className="itinerary-banner-shade"/><div className="itinerary-banner-content"><span className="eyebrow"><MapPin size={13}/>{d.region}, India</span><h2>{p.days} slow {p.days===1?"day":"days"} in <em>{d.name}.</em></h2><div><span><CalendarDays size={14}/>{p.startDate?`${p.startDate} — ${p.endDate}`:p.month||"Whenever you're ready"}</span><span><Users size={14}/>{p.travellers} traveller{p.travellers>1?"s":""}</span><span><Leaf size={14}/>{itinerary.mode==="ai-assisted"?"AI-assisted, editable itinerary":"Curated, editable itinerary"}</span></div></div><button className="button export-button" onClick={download}><ArrowDownToLine size={16}/><span>Take it with me</span></button></div><div className="itinerary-toolbar"><div className="trip-style-control"><span>YOUR WAY TO WANDER</span><div>{styleOptions.map((style)=><button key={style} disabled={busy} onClick={()=>void changeStyle(style)} className={p.style===style?"active":""}>{style==="premium"?<Sparkles size={13}/>:style==="budget"?<Leaf size={13}/>:<Sun size={13}/>} {style}</button>)}</div></div><small>{busy?"Saving a little magic…":"Changing style rebuilds activities and replaces edits."}</small></div><div className="itinerary-layout"><div className="itinerary-timeline-column"><nav className="day-tabs" aria-label="Itinerary days">{itinerary.days.map((item)=><button key={item.day} className={item.day===day?"active":""} aria-pressed={item.day===day} onClick={()=>{setDay(item.day);setEditing(null);}}>Day {item.day}</button>)}</nav><div className="day-heading"><span className="eyebrow">A LITTLE PLAN. ROOM TO WANDER.</span><h3>{current.title}</h3><p><Wallet size={13}/> ~{money(current.estimate)} estimated local costs for your group today</p></div><div className="timeline">{current.activities.map((a)=>{const tone=a.kind==="food"?"time-1":a.kind==="leisure"?"time-2":"time-0";return <article className={`timeline-item ${selected===a.id?"timeline-selected":""}`} key={a.id}><span className={`timeline-icon ${tone}`}><ActivityGlyph activity={a} mode={effectiveTransport}/></span><div className="timeline-item-head"><span>{a.timeSlot||a.time.toUpperCase()}</span><button className="icon-button" aria-label={`Edit ${a.time.toLowerCase()} activity`} onClick={()=>{setEditing(a.id);setText(a.description);}}><Edit3 size={14}/></button></div><h4>{a.title}</h4>{editing===a.id?<div className="activity-editor"><label className="sr-only" htmlFor={`edit-${a.id}`}>Activity description</label><textarea id={`edit-${a.id}`} maxLength={2000} value={text} onChange={(e)=>setText(e.target.value)} rows={5}/><div><button className="button button-green button-small" disabled={busy||!text.trim()} onClick={()=>void saveEdit()}><Check size={13}/> Save my change</button><button className="button button-small button-outline" onClick={()=>setEditing(null)}>Cancel</button></div></div>:<p>{a.description}</p>}<button className="timeline-place" onClick={()=>{setSelected(points.find((point)=>point.lat===a.lat&&point.lng===a.lng)?.id??a.id);}}><MapPin size={12}/>{a.place}<ArrowUpRight size={12}/></button>{a.distance>0&&<div className="travel-distance"><Route size={12}/> ~{a.distance} km <span>·</span><Clock3 size={12}/> ~{formatDuration(a.travelMinutes)||`${a.travelMinutes} min`} <small>{a.kind==="transport"||a.kind==="return"?"one-way journey estimate":"rough driving estimate"}</small></div>}</article>;})}</div><div className="local-suggestions"><div><span className="suggestion-icon"><UtensilsCrossed size={19}/></span><span><strong>A taste of somewhere new</strong><p>{d.food}</p><ExternalLink href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`local restaurants ${d.name} ${d.region}`)}`}>Explore local eateries</ExternalLink></span></div><div><span className="suggestion-icon lavender"><BedDouble size={19}/></span><span><strong>A lovely place to land</strong><p>{residencyName}. These are stay types, not confirmed properties or availability.</p><ExternalLink href={`https://www.booking.com/searchresults.html?ss=${encodeURIComponent(`${d.name} India`)}`}>Find stays on Booking.com</ExternalLink></span></div></div><div className="day-navigation"><button className="back-button" disabled={day===1} onClick={()=>setDay((v)=>v-1)}><ChevronLeft size={16}/> Previous day</button><span>{day} of {p.days} little adventures</span><button className="back-button" disabled={day===p.days} onClick={()=>setDay((v)=>v+1)}>Next day <ChevronRight size={16}/></button></div></div><aside className="itinerary-sidebar"><div className="map-card"><div className="map-card-title"><Route size={16}/><strong>Your little corner of the world</strong></div><TripMap points={points} selected={selected} onSelect={(id)=>{const point=points.find((item)=>item.id===id);setSelected(id);if(point)setDay(point.day);}}/><p><MapPin size={11}/> Tap a pin to explore. Lines are illustrative, not road routes.</p></div><div className="trip-budget-card"><span className="eyebrow"><Wallet size={13}/> ROOM FOR THE GOOD THINGS</span><h3>Your trip, at a glance.</h3><div className="trip-total"><strong>~{money(budget.total)}</strong><span>{p.days} {p.days===1?"day":"days"} · {p.travellers} {p.travellers===1?"person":"people"} · estimated total</span></div><div className="cost-bar">{budgetRows.map((row)=><span key={row.label} style={{width:`${row.amount/Math.max(1,budget.total)*100}%`,background:row.color}}/>)}</div><div className="budget-breakdown">{budgetRows.map((row)=><div key={row.label}><span><i style={{background:row.color}}/>{row.label}</span><strong>{money(row.amount)}</strong></div>)}</div>{budget.fuel>0&&<small className="road-note">Return road trip: ~{(budget.roadDistance??0)*2} km. Fuel ~{money(budget.fuel)} + toll allowance ~{money(budget.tolls)}. Car: 15 km/L; bike: 40 km/L; fuel ₹105/L. Distances are heuristic estimates.</small>}{!budget.arrivalIncluded&&<div className="budget-exclusion"><ShieldCheck size={13}/> Arrival/return travel excluded: starting city couldn&apos;t be mapped.</div>}{budget.total>p.budget&&<div className="over-budget-note">~{money(budget.total-p.budget)} above your target. Try Budget mode or a shorter trip.</div>}<button className="button button-green" onClick={onCompare}>Explore travel &amp; stay options <ArrowUpRight size={16}/></button><small className="not-live-note">Planning estimates, not live prices or reservations.</small></div><div className="itinerary-safety"><ShieldCheck size={19}/><div><strong>Before you wander</strong><p>{d.caution}</p><ExternalLink href={d.source}>Check {d.sourceName}</ExternalLink></div></div></aside></div><div className="itinerary-disclaimer"><Leaf size={15}/><p>{itinerary.note}</p></div></Modal>;
}
