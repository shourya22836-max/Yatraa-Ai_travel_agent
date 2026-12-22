"use client";
import { useEffect, useMemo } from "react";
import { MapContainer, TileLayer, Marker, Polyline, Popup, useMap } from "react-leaflet";
import { divIcon, latLngBounds } from "leaflet";
import "leaflet/dist/leaflet.css";

export interface MapPoint {id:string;name:string;lat:number;lng:number;day:number}
function MapFocus({points,selected}:{points:MapPoint[];selected:string|null}) {
  const map=useMap();
  useEffect(()=>{
    if(points.length>1)map.fitBounds(latLngBounds(points.map((p)=>[p.lat,p.lng])),{padding:[35,35],maxZoom:13});
    else if(points[0])map.setView([points[0].lat,points[0].lng],12);
    const timer=setTimeout(()=>map.invalidateSize(),120);return()=>clearTimeout(timer);
  },[map,points]);
  useEffect(()=>{const point=points.find((p)=>p.id===selected);if(point)map.flyTo([point.lat,point.lng],Math.max(map.getZoom(),12),{duration:.8});},[map,selected,points]);
  return null;
}
export default function TripMap({points,selected,onSelect}:{points:MapPoint[];selected:string|null;onSelect:(id:string)=>void}) {
  const icons=useMemo(()=>points.map((point,i)=>divIcon({className:"roam-map-marker",html:`<span class="${point.id===selected?"marker-selected":""}">${i+1}</span>`,iconSize:[32,32],iconAnchor:[16,16]})),[points,selected]);
  const first=points[0]??{lat:31.636,lng:77.407};
  return <MapContainer center={[first.lat,first.lng]} zoom={11} scrollWheelZoom={false} className="trip-leaflet-map" attributionControl={true}><TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"/><MapFocus points={points} selected={selected}/>{points.length>1&&<Polyline positions={points.map((p)=>[p.lat,p.lng])} pathOptions={{color:"#327658",weight:3,dashArray:"7 8",className:"animated-route"}}/>}{points.map((point,i)=><Marker key={point.id} position={[point.lat,point.lng]} icon={icons[i]} eventHandlers={{click:()=>onSelect(point.id)}}><Popup><strong>{point.name}</strong><br/>Day {point.day} · Suggested stop</Popup></Marker>)}</MapContainer>;
}
