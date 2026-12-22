import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "RoamRare — Discover Hidden Places. Travel Your Way.",
  description: "Your next adventure starts here. Discover less-crowded hidden gems, create a personal travel itinerary, and plan a thoughtful escape with RoamRare.",
  applicationName: "RoamRare",
};
export default function RootLayout({children}:{children:ReactNode}) {
  return <html lang="en"><head><link rel="preconnect" href="https://fonts.googleapis.com"/><link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous"/><link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;450;500;550;600;650;700;750;800&family=DM+Serif+Display:ital@0;1&display=swap" rel="stylesheet"/></head><body>{children}</body></html>;
}
