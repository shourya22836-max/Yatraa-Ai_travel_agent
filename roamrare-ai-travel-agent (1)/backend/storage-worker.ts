/** Private PostgreSQL adapter. No HTTP listener, SQL supplied by callers, or business logic.
 * FastAPI owns the worker's stdin/stdout pipes and the complete request lifecycle.
 */
import { createInterface } from "node:readline";
import { and, desc, eq, sql } from "drizzle-orm";
import { db, pool } from "@/db";
import { savedDestinations, trips } from "@/db/schema";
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
const publicTrip = { id:trips.id, destinationId:trips.destinationId, title:trips.title,
  preferences:trips.preferences, itinerary:trips.itinerary, createdAt:trips.createdAt };

async function run(c:Command):Promise<unknown> {
  if(c.op==="health") {
    // Verify both the connection and the actual application's tables.
    await db.select({id:trips.id}).from(trips).limit(0);
    await db.select({id:savedDestinations.destinationId}).from(savedDestinations).limit(0);
    return {ok:true};
  }
  if(!c.sessionId || !/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(c.sessionId)) throw Error("Invalid storage scope");
  const scope=eq(trips.sessionId,c.sessionId);
  const ownedTrip=and(scope,eq(trips.id,c.id??""));
  switch(c.op) {
    case "places.list": {
      const rows=await db.select({id:savedDestinations.destinationId}).from(savedDestinations)
        .where(eq(savedDestinations.sessionId,c.sessionId)).orderBy(desc(savedDestinations.createdAt));
      return rows.map((r)=>r.id);
    }
    case "places.add":
      if(!c.destinationId) throw Error("Missing place");
      await db.insert(savedDestinations).values({sessionId:c.sessionId,destinationId:c.destinationId}).onConflictDoNothing();
      return true;
    case "places.remove":
      await db.delete(savedDestinations).where(and(eq(savedDestinations.sessionId,c.sessionId),eq(savedDestinations.destinationId,c.destinationId??"")));
      return true;
    case "trips.list":
      return db.select(publicTrip).from(trips).where(scope).orderBy(desc(trips.createdAt)).limit(40);
    case "trips.get": {
      const [row]=await db.select({...publicTrip,revision:sql<string>`${trips.updatedAt}::text`}).from(trips).where(ownedTrip);
      return row??null;
    }
    case "trips.create": {
      if(!c.id||!c.destinationId||!c.title||!c.preferences||!c.itinerary) throw Error("Incomplete trip");
      const [row]=await db.insert(trips).values({id:c.id,sessionId:c.sessionId,destinationId:c.destinationId,
        title:c.title,preferences:c.preferences,itinerary:c.itinerary}).returning(publicTrip);
      return row;
    }
    case "trips.update": {
      if(!c.preferences||!c.itinerary||!c.revision) throw Error("Incomplete update");
      // Optimistic locking prevents two editors from silently overwriting a day's changes.
      const [row]=await db.update(trips).set({preferences:c.preferences,itinerary:c.itinerary,updatedAt:sql`clock_timestamp()`})
        .where(and(ownedTrip,eq(trips.updatedAt,sql`${c.revision}::timestamp`))).returning(publicTrip);
      return row??null;
    }
    case "trips.remove": {
      const removed=await db.delete(trips).where(ownedTrip).returning({id:trips.id});
      return removed.length>0;
    }
    default: throw Error("Unknown storage operation");
  }
}

async function main() {
  const lines=createInterface({input:process.stdin,crlfDelay:Infinity});
  try {
    for await(const line of lines) {
      let id="";
      try {
        const command=JSON.parse(line) as Command;
        id=command.requestId;
        const result=await run(command);
        process.stdout.write(JSON.stringify({id,result})+"\n");
      }catch {
        // Never return database/connection details or private query inputs.
        process.stdout.write(JSON.stringify({id,error:"Storage operation unavailable"})+"\n");
      }
    }
  } finally {await pool.end();}
}
void main().catch(()=>{console.error("RoamRare storage adapter stopped.");process.exitCode=1;});
