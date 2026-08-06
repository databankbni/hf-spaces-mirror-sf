import 'dotenv/config';
import { createClient } from '@supabase/supabase-js';

const supabaseUrl = process.env.SUPABASE_URL || '';
const supabaseAnonKey = process.env.SUPABASE_ANON_KEY || '';

const supabase = createClient(supabaseUrl, supabaseAnonKey);

async function run() {
  const { data: bookmarks, error } = await supabase.from('bookmarks').select('*').limit(1);
  console.log('Error querying bookmarks:', error);
  console.log('Bookmarks sample row in DB:', bookmarks);
}

run();
