import { createClient } from '@supabase/supabase-js'

const supabaseUrl = "https://abdxjkzitusrpmjbugxc.supabase.co"
const supabaseKey = "sb_publishable_M9fZTqDHSqIync-SQX1FZw__nBh3I5U"

export const supabase = createClient(supabaseUrl, supabaseKey)