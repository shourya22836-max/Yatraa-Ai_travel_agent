import { createClient, type SupabaseClient } from "@supabase/supabase-js";

const globalForDb = globalThis as typeof globalThis & {
  __roamrareSupabaseClient?: SupabaseClient;
};

export function getSupabase(): SupabaseClient {
  if (globalForDb.__roamrareSupabaseClient) {
    return globalForDb.__roamrareSupabaseClient;
  }

  const supabaseUrl = process.env.SUPABASE_URL;
  const supabaseServiceRoleKey = process.env.SUPABASE_SERVICE_ROLE_KEY;

  if (!supabaseUrl || !supabaseServiceRoleKey) {
    throw new Error("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required");
  }

  const client = createClient(supabaseUrl, supabaseServiceRoleKey, {
    auth: {
      persistSession: false,
      autoRefreshToken: false,
      detectSessionInUrl: false,
    },
  });

  if (process.env.NODE_ENV !== "production") {
    globalForDb.__roamrareSupabaseClient = client;
  }

  return client;
}
