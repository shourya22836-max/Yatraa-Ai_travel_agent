/** Private Supabase adapter. No HTTP listener, SQL supplied by callers, or business logic.
 * FastAPI owns the worker's stdin/stdout pipes and the complete request lifecycle.
 */
import { createInterface } from "node:readline";
import { getSupabase } from "@/db";
import type { Itinerary, Preferences } from "@/lib/types";

interface Command {
  requestId: string;
  op: string;
  sessionId?: string;
  id?: string;
  destinationId?: string;
  title?: string;
  preferences?: Preferences;
  itinerary?: Itinerary;
  revision?: string;
}

interface TripRow {
  id: string;
  destination_id: string;
  title: string;
  preferences: Preferences;
  itinerary: Itinerary;
  created_at: string;
  updated_at?: string;
}

const PUBLIC_TRIP_COLUMNS = "id,destination_id,title,preferences,itinerary,created_at";
const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

function mapPublicTrip(row: TripRow) {
  return {
    id: row.id,
    destinationId: row.destination_id,
    title: row.title,
    preferences: row.preferences,
    itinerary: row.itinerary,
    createdAt: row.created_at,
  };
}

function nextRevision(previous: string): string {
  const now = Date.now();
  const prevMs = Date.parse(previous);
  const nextMs = Number.isFinite(prevMs) && now <= prevMs ? prevMs + 1 : now;
  return new Date(nextMs).toISOString();
}

async function run(c: Command): Promise<unknown> {
  const supabase = getSupabase();

  if (c.op === "health") {
    // Verify both Supabase connectivity and existence of both application tables.
    const tripsCheck = await supabase.from("roam_trips").select("id", { head: true }).limit(1);
    if (tripsCheck.error) throw Error("Trips table check failed");
    const savedCheck = await supabase
      .from("roam_saved_destinations")
      .select("destination_id", { head: true })
      .limit(1);
    if (savedCheck.error) throw Error("Saved destinations table check failed");
    return { ok: true };
  }

  if (!c.sessionId || !UUID_V4.test(c.sessionId)) {
    throw Error("Invalid storage scope");
  }

  switch (c.op) {
    case "places.list": {
      const { data, error } = await supabase
        .from("roam_saved_destinations")
        .select("destination_id")
        .eq("session_id", c.sessionId)
        .order("created_at", { ascending: false });
      if (error) throw Error("Failed to list saved places");
      return (data ?? []).map((row) => row.destination_id as string);
    }

    case "places.add": {
      if (!c.destinationId) throw Error("Missing place");
      const { error } = await supabase
        .from("roam_saved_destinations")
        .upsert(
          { session_id: c.sessionId, destination_id: c.destinationId },
          { onConflict: "session_id,destination_id", ignoreDuplicates: true },
        );
      if (error) throw Error("Failed to save place");
      return true;
    }

    case "places.remove": {
      const { error } = await supabase
        .from("roam_saved_destinations")
        .delete()
        .eq("session_id", c.sessionId)
        .eq("destination_id", c.destinationId ?? "");
      if (error) throw Error("Failed to remove saved place");
      return true;
    }

    case "trips.list": {
      const { data, error } = await supabase
        .from("roam_trips")
        .select(PUBLIC_TRIP_COLUMNS)
        .eq("session_id", c.sessionId)
        .order("created_at", { ascending: false })
        .limit(40);
      if (error) throw Error("Failed to list trips");
      return ((data ?? []) as TripRow[]).map(mapPublicTrip);
    }

    case "trips.get": {
      const { data, error } = await supabase
        .from("roam_trips")
        .select(`${PUBLIC_TRIP_COLUMNS},updated_at`)
        .eq("session_id", c.sessionId)
        .eq("id", c.id ?? "")
        .maybeSingle();
      if (error) throw Error("Failed to fetch trip");
      if (!data) return null;
      const row = data as TripRow;
      return {
        ...mapPublicTrip(row),
        revision: row.updated_at,
      };
    }

    case "trips.create": {
      if (!c.id || !c.destinationId || !c.title || !c.preferences || !c.itinerary) {
        throw Error("Incomplete trip");
      }
      const now = new Date().toISOString();
      const { data, error } = await supabase
        .from("roam_trips")
        .insert({
          id: c.id,
          session_id: c.sessionId,
          destination_id: c.destinationId,
          title: c.title,
          preferences: c.preferences,
          itinerary: c.itinerary,
          created_at: now,
          updated_at: now,
        })
        .select(PUBLIC_TRIP_COLUMNS)
        .single();
      if (error) throw Error("Failed to create trip");
      return mapPublicTrip(data as TripRow);
    }

    case "trips.update": {
      if (!c.preferences || !c.itinerary || !c.revision) {
        throw Error("Incomplete update");
      }
      // Optimistic locking prevents two editors from silently overwriting a day's changes.
      const { data, error } = await supabase
        .from("roam_trips")
        .update({
          preferences: c.preferences,
          itinerary: c.itinerary,
          updated_at: nextRevision(c.revision),
        })
        .eq("session_id", c.sessionId)
        .eq("id", c.id ?? "")
        .eq("updated_at", c.revision)
        .select(PUBLIC_TRIP_COLUMNS)
        .maybeSingle();
      if (error) throw Error("Failed to update trip");
      return data ? mapPublicTrip(data as TripRow) : null;
    }

    case "trips.remove": {
      const { data, error } = await supabase
        .from("roam_trips")
        .delete()
        .eq("session_id", c.sessionId)
        .eq("id", c.id ?? "")
        .select("id");
      if (error) throw Error("Failed to delete trip");
      return (data ?? []).length > 0;
    }

    default:
      throw Error("Unknown storage operation");
  }
}

async function main() {
  const lines = createInterface({ input: process.stdin, crlfDelay: Infinity });
  for await (const line of lines) {
    let id = "";
    try {
      const command = JSON.parse(line) as Command;
      id = command.requestId;
      const result = await run(command);
      process.stdout.write(JSON.stringify({ id, result }) + "\n");
    } catch {
      // Never return Supabase credentials, URLs, or private query inputs.
      process.stdout.write(JSON.stringify({ id, error: "Storage operation unavailable" }) + "\n");
    }
  }
}

void main().catch(() => {
  console.error("RoamRare storage adapter stopped.");
  process.exitCode = 1;
});
