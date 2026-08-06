import { createClient, SupabaseClient } from '@supabase/supabase-js';
import dotenv from 'dotenv';

dotenv.config();

const supabaseUrl = process.env.SUPABASE_URL || '';
const supabaseAnonKey = process.env.SUPABASE_ANON_KEY || '';

if (!supabaseUrl || !supabaseAnonKey) {
  console.warn('⚠️  Supabase credentials not configured. Running with mock data only.');
}

export const supabase: SupabaseClient | null =
  supabaseUrl && supabaseAnonKey
    ? createClient(supabaseUrl, supabaseAnonKey)
    : null;

export function isTableMissingError(error: any): boolean {
  const msg = (error?.message || '').toLowerCase();
  return msg.includes('does not exist') || msg.includes('could not find');
}

export function mapDbUserToAppUser(dbUser: any): any {
  if (!dbUser) return null;
  return {
    id: dbUser.register_number || dbUser.id,
    name: dbUser.name,
    email: dbUser.email,
    registerNumber: dbUser.register_number,
    role: dbUser.role,
    department: dbUser.department,
    graduationYear: dbUser.graduation_year,
    avatar: dbUser.avatar,
    bio: dbUser.bio,
    linkedIn: dbUser.linkedin || dbUser.social_links?.linkedin || '',
    company: dbUser.current_company || dbUser.company || '',
    currentCompany: dbUser.current_company || dbUser.company || '',
    designation: dbUser.designation,
    location: dbUser.location,
    reputation: dbUser.reputation || { score: 0, level: 'Newcomer', badges: [] },
    profileCompleted: dbUser.profile_completed,
    createdAt: dbUser.created_at,
    updatedAt: dbUser.created_at,
    phone: dbUser.phone,
    banner: dbUser.banner,
    headline: dbUser.headline,
    skills: dbUser.skills,
    interests: dbUser.interests,
    achievements: dbUser.achievements,
    social_links: dbUser.social_links,
    socialLinks: dbUser.social_links || { github: '', linkedin: dbUser.linkedin || dbUser.social_links?.linkedin || '', portfolio: '' },
    experience: dbUser.experience,
    year: dbUser.year,
    profile_completion_percentage: dbUser.profile_completion_percentage,
    mentorship_availability: dbUser.mentorship_availability,
  };
}

export function mapAppUserToDbUser(appUser: any): any {
  if (!appUser) return null;
  
  const socialLinks = appUser.socialLinks || appUser.social_links || { github: '', linkedin: '', portfolio: '' };
  if (appUser.linkedIn !== undefined) {
    socialLinks.linkedin = appUser.linkedIn;
  }

  const dbUser: any = {
    name: appUser.name,
    email: appUser.email,
    register_number: appUser.registerNumber,
    role: appUser.role,
    department: appUser.department,
    graduation_year: appUser.graduationYear,
    avatar: appUser.avatar,
    bio: appUser.bio,
    social_links: socialLinks,
    current_company: appUser.company,
    designation: appUser.designation,
    location: appUser.location,
    reputation: appUser.reputation,
    profile_completed: appUser.profileCompleted,
  };
  
  if (appUser.createdAt) dbUser.created_at = appUser.createdAt;
  if (appUser.phone) dbUser.phone = appUser.phone;
  if (appUser.banner) dbUser.banner = appUser.banner;
  if (appUser.headline) dbUser.headline = appUser.headline;
  if (appUser.skills) dbUser.skills = appUser.skills;
  if (appUser.interests) dbUser.interests = appUser.interests;
  if (appUser.achievements) dbUser.achievements = appUser.achievements;
  if (appUser.experience) dbUser.experience = appUser.experience;
  if (appUser.year) dbUser.year = appUser.year;
  if (appUser.profile_completion_percentage) dbUser.profile_completion_percentage = appUser.profile_completion_percentage;
  if (appUser.mentorship_availability) dbUser.mentorship_availability = appUser.mentorship_availability;

  return dbUser;
}
