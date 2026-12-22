import { pgTable, text, timestamp, jsonb, primaryKey, index } from "drizzle-orm/pg-core";
import type { Preferences, Itinerary } from "@/lib/types";

export const savedDestinations = pgTable("roam_saved_destinations", {
  sessionId: text("session_id").notNull(),
  destinationId: text("destination_id").notNull(),
  createdAt: timestamp("created_at").defaultNow().notNull(),
}, (table) => [primaryKey({ columns: [table.sessionId, table.destinationId] })]);

export const trips = pgTable("roam_trips", {
  id: text("id").primaryKey(),
  sessionId: text("session_id").notNull(),
  destinationId: text("destination_id").notNull(),
  title: text("title").notNull(),
  preferences: jsonb("preferences").$type<Preferences>().notNull(),
  itinerary: jsonb("itinerary").$type<Itinerary>().notNull(),
  createdAt: timestamp("created_at").defaultNow().notNull(),
  updatedAt: timestamp("updated_at").defaultNow().notNull(),
}, (table) => [index("roam_trips_session_idx").on(table.sessionId)]);
