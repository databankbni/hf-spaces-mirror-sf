import 'dotenv/config';
import { createClient } from '@supabase/supabase-js';
import pkg from 'xlsx';
import * as path from 'path';

const { readFile, utils } = pkg;

const supabaseUrl = process.env.SUPABASE_URL || '';
const supabaseAnonKey = process.env.SUPABASE_ANON_KEY || '';

const supabase = createClient(supabaseUrl, supabaseAnonKey);

const LOCATIONS = ['Bangalore', 'Chennai', 'Remote', 'Mumbai', 'Hyderabad', 'Pune', 'Gurgaon'];

const JOB_SALARIES = [
  '₹6,00,000 - ₹8,00,000 / year',
  '₹10,00,000 - ₹12,00,000 / year',
  '₹15,00,000 - ₹18,00,000 / year',
  '₹8,00,000 - ₹10,00,000 / year',
  '₹12,00,000 - ₹15,00,000 / year'
];

const INTERNSHIP_SALARIES = [
  '₹15,000/month',
  '₹25,000/month',
  '₹35,000/month',
  '₹20,000/month',
  'Unpaid (Academic Credit)'
];

const COMMON_SKILLS = ['React', 'TypeScript', 'Node.js', 'Python', 'AWS', 'SQL', 'Docker', 'Kubernetes', 'Java', 'Go', 'Machine Learning', 'UI/UX Design', 'C++', 'System Design'];

function getRandomItem<T>(arr: T[]): T {
  return arr[Math.floor(Math.random() * arr.length)];
}

function getRandomSkills(role: string): string[] {
  const lowercaseRole = role.toLowerCase();
  const selected: string[] = [];
  
  if (lowercaseRole.includes('data') || lowercaseRole.includes('analytics')) {
    selected.push('SQL', 'Python');
  }
  if (lowercaseRole.includes('ai') || lowercaseRole.includes('machine') || lowercaseRole.includes('ml')) {
    selected.push('Machine Learning', 'Python');
  }
  if (lowercaseRole.includes('cloud') || lowercaseRole.includes('devops')) {
    selected.push('AWS', 'Docker');
  }
  if (lowercaseRole.includes('frontend') || lowercaseRole.includes('react') || lowercaseRole.includes('ui') || lowercaseRole.includes('ux')) {
    selected.push('React', 'TypeScript', 'UI/UX Design');
  }
  if (lowercaseRole.includes('software') || lowercaseRole.includes('developer') || lowercaseRole.includes('engineer')) {
    selected.push('Java', 'System Design', 'Git');
  }

  // Fallback if no matching keywords, pick 2-3 random
  while (selected.length < 3) {
    const randomSkill = getRandomItem(COMMON_SKILLS);
    if (!selected.includes(randomSkill)) {
      selected.push(randomSkill);
    }
  }

  return selected.slice(0, 4);
}

async function run() {
  console.log('Starting Excel Parsing and Supabase Seeding...');

  const jobsPath = path.resolve(process.cwd(), 'Jobs.xlsx');
  const internshipPath = path.resolve(process.cwd(), 'Internship.xlsx');

  // Parse Jobs
  console.log('Parsing Jobs.xlsx...');
  const jobsWorkbook = readFile(jobsPath);
  const jobsSheet = jobsWorkbook.Sheets[jobsWorkbook.SheetNames[0]];
  const jobsData = utils.sheet_to_json(jobsSheet) as any[];

  // Parse Internships
  console.log('Parsing Internship.xlsx...');
  const internshipWorkbook = readFile(internshipPath);
  const internshipSheet = internshipWorkbook.Sheets[internshipWorkbook.SheetNames[0]];
  const internshipsData = utils.sheet_to_json(internshipSheet) as any[];

  const payloadList: any[] = [];

  // Map Jobs
  for (const row of jobsData) {
    const company = row['Company Name'] || 'Unknown Company';
    const role = row['Job Role'] || 'Software Engineer';
    const applyLink = row['Link to Apply'] || 'https://www.accenture.com/in-en/careers/jobsearch';
    const location = getRandomItem(LOCATIONS);
    const salary = getRandomItem(JOB_SALARIES);
    const skills = getRandomSkills(role);
    const description = `${company} is looking for a qualified professional to join our team as ${role}. In this role, you will collaborate with cross-functional teams to build, deploy, and maintain scalable solutions. Candidates should possess strong problem-solving skills, and deep analytical capabilities. Click Register to submit your application.`;

    payloadList.push({
      title: role, // Keep backend matching title
      company,
      type: 'Job',
      location,
      salary,
      skills,
      description,
      applicants_count: Math.floor(Math.random() * 15) + 2,
      approved: true,
      status: 'Published',
      link_to_apply: applyLink,
      publisher_id: 'admin',
      publisher_name: 'Admin'
    });
  }

  // Map Internships
  for (const row of internshipsData) {
    const company = row['Company'] || 'Unknown Company';
    const role = row['Internship Role'] || 'Software Engineering Intern';
    const applyLink = row['Apply Link'] || 'https://careers.microsoft.com/students/';
    const location = getRandomItem(LOCATIONS);
    const salary = getRandomItem(INTERNSHIP_SALARIES);
    const skills = getRandomSkills(role);
    const description = `${company} is offering a premium ${role} role. This program is designed to provide hands-on experience, mentorship from industry veterans, and opportunities to work on high-impact projects. Ideal for students and recent grads seeking to fast-track their tech careers. Click Register to apply.`;

    payloadList.push({
      title: role,
      company,
      type: 'Internship',
      location,
      salary,
      skills,
      description,
      applicants_count: Math.floor(Math.random() * 10) + 1,
      approved: true,
      status: 'Published',
      link_to_apply: applyLink,
      publisher_id: 'admin',
      publisher_name: 'Admin'
    });
  }

  console.log(`Clearing existing opportunities in database...`);
  const { error: clearError } = await supabase
    .from('opportunities')
    .delete()
    .neq('title', 'XYZ_CLEAR_ALL');

  if (clearError) {
    console.warn('Could not clear opportunities table (might not exist yet):', clearError.message);
  }

  console.log(`Inserting ${payloadList.length} opportunities into Supabase...`);
  const { data, error } = await supabase
    .from('opportunities')
    .insert(payloadList);

  if (error) {
    console.error('Failed to seed opportunities into Supabase:', error);
    process.exit(1);
  }

  console.log('Successfully seeded database with Excel opportunities!');
  process.exit(0);
}

run();
