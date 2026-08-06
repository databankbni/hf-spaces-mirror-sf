import 'dotenv/config';
import { createClient } from '@supabase/supabase-js';
import pkg from 'xlsx';
import * as path from 'path';
import * as fs from 'fs';
import { execSync } from 'child_process';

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

  while (selected.length < 3) {
    const randomSkill = getRandomItem(COMMON_SKILLS);
    if (!selected.includes(randomSkill)) {
      selected.push(randomSkill);
    }
  }

  return selected.slice(0, 4);
}

function parseDrawings(drawingXmlPath: string, relsPath: string): Record<number, string> {
  if (!fs.existsSync(drawingXmlPath) || !fs.existsSync(relsPath)) {
    console.warn(`Drawing files not found at ${drawingXmlPath}`);
    return {};
  }

  const drawingXml = fs.readFileSync(drawingXmlPath, 'utf-8');
  const relsXml = fs.readFileSync(relsPath, 'utf-8');

  const relMap: Record<string, string> = {};
  const relRegex = /<Relationship\s+Id="([^"]+)"[^>]+Target="([^"]+)"/g;
  let match;
  while ((match = relRegex.exec(relsXml)) !== null) {
    const target = match[2];
    const filename = path.basename(target);
    relMap[match[1]] = filename;
  }

  const anchorRegex = /<xdr:twoCellAnchor[^>]*>([\s\S]*?)<\/xdr:twoCellAnchor>/g;
  const rowMap: Record<number, string> = {};

  while ((match = anchorRegex.exec(drawingXml)) !== null) {
    const anchorContent = match[1];
    
    const fromRegex = /<xdr:from>([\s\S]*?)<\/xdr:from>/;
    const fromMatch = fromRegex.exec(anchorContent);
    if (!fromMatch) continue;
    
    const fromContent = fromMatch[1];
    const rowMatch = /<xdr:row>(\d+)<\/xdr:row>/.exec(fromContent);
    if (!rowMatch) continue;
    
    const row = parseInt(rowMatch[1], 10);

    const embedMatch = /r:embed="([^"]+)"/.exec(anchorContent);
    if (!embedMatch) continue;

    const rId = embedMatch[1];
    const imageFile = relMap[rId];
    if (imageFile) {
      rowMap[row] = imageFile;
    }
  }

  return rowMap;
}

function getStandardizedName(company: string): string {
  return company.toLowerCase().trim().replace(/[^a-z0-9]/g, '_').replace(/_+/g, '_');
}

async function run() {
  console.log('Extracting drawing files and mapping company logos...');

  const tempJobsDir = path.resolve(process.cwd(), 'temp_jobs');
  const tempInternshipDir = path.resolve(process.cwd(), 'temp_internships');

  // Parse Excel contents using SheetJS
  const jobsPath = path.resolve(process.cwd(), 'Jobs.xlsx');
  const internshipPath = path.resolve(process.cwd(), 'Internship.xlsx');

  const jobsWorkbook = readFile(jobsPath);
  const jobsSheet = jobsWorkbook.Sheets[jobsWorkbook.SheetNames[0]];
  const jobsData = utils.sheet_to_json(jobsSheet) as any[];

  const internshipWorkbook = readFile(internshipPath);
  const internshipSheet = internshipWorkbook.Sheets[internshipWorkbook.SheetNames[0]];
  const internshipsData = utils.sheet_to_json(internshipSheet) as any[];

  // Parse Drawings row maps
  const jobsRowMap = parseDrawings(
    path.resolve(tempJobsDir, 'xl/drawings/drawing1.xml'),
    path.resolve(tempJobsDir, 'xl/drawings/_rels/drawing1.xml.rels')
  );

  const internshipsRowMap = parseDrawings(
    path.resolve(tempInternshipDir, 'xl/drawings/drawing1.xml'),
    path.resolve(tempInternshipDir, 'xl/drawings/_rels/drawing1.xml.rels')
  );

  // Copy images to frontend logos dir and map them
  const frontendLogosDir = path.resolve(process.cwd(), '../frontend/public/company-logos');
  fs.mkdirSync(frontendLogosDir, { recursive: true });

  const mappingJsonPath = path.resolve(frontendLogosDir, 'mapping.json');
  let mappingList: any[] = [];
  if (fs.existsSync(mappingJsonPath)) {
    mappingList = JSON.parse(fs.readFileSync(mappingJsonPath, 'utf-8'));
  }

  function addOrUpdateMapping(companyName: string, relativePath: string) {
    const existingIndex = mappingList.findIndex(m => m.name.toLowerCase() === companyName.toLowerCase());
    if (existingIndex > -1) {
      mappingList[existingIndex].logo = relativePath;
    } else {
      const maxId = mappingList.reduce((max, curr) => {
        const numericId = parseInt(curr.id, 10);
        return isNaN(numericId) ? max : Math.max(max, numericId);
      }, 0);
      const newId = String(maxId + 1);
      mappingList.push({
        id: newId,
        name: companyName,
        logo: relativePath
      });
    }
  }

  // Map and copy Job logos
  console.log('Processing Job logos...');
  jobsData.forEach((row, index) => {
    const excelRow = index + 1; // row 1 in XML maps to data row 0
    const imageFile = jobsRowMap[excelRow];
    const company = row['Company Name'];
    if (company && imageFile) {
      const srcPath = path.resolve(tempJobsDir, 'xl/media', imageFile);
      const filename = `${getStandardizedName(company)}.png`;
      const destPath = path.resolve(frontendLogosDir, filename);
      if (fs.existsSync(srcPath)) {
        fs.copyFileSync(srcPath, destPath);
        addOrUpdateMapping(company, `/company-logos/${filename}`);
        console.log(`Copied Job logo for ${company} -> /company-logos/${filename}`);
      }
    }
  });

  // Map and copy Internship logos
  console.log('Processing Internship logos...');
  internshipsData.forEach((row, index) => {
    const excelRow = index + 1;
    const imageFile = internshipsRowMap[excelRow];
    const company = row['Company'];
    if (company && imageFile) {
      const srcPath = path.resolve(tempInternshipDir, 'xl/media', imageFile);
      const filename = `${getStandardizedName(company)}.png`;
      const destPath = path.resolve(frontendLogosDir, filename);
      if (fs.existsSync(srcPath)) {
        fs.copyFileSync(srcPath, destPath);
        addOrUpdateMapping(company, `/company-logos/${filename}`);
        console.log(`Copied Internship logo for ${company} -> /company-logos/${filename}`);
      }
    }
  });

  // Save mapping.json
  fs.writeFileSync(mappingJsonPath, JSON.stringify(mappingList, null, 2), 'utf-8');
  console.log(`Updated mapping.json with ${mappingList.length} mappings!`);

  // Now seed database
  const payloadList: any[] = [];

  // Map Jobs payload
  for (const row of jobsData) {
    const company = row['Company Name'] || 'Unknown Company';
    const role = row['Job Role'] || 'Software Engineer';
    const applyLink = row['Link to Apply'] || 'https://www.accenture.com/in-en/careers/jobsearch';
    const location = getRandomItem(LOCATIONS);
    const salary = getRandomItem(JOB_SALARIES);
    const skills = getRandomSkills(role);
    const description = `${company} is looking for a qualified professional to join our team as ${role}. In this role, you will collaborate with cross-functional teams to build, deploy, and maintain scalable solutions. Candidates should possess strong problem-solving skills, and deep analytical capabilities. Click Register to submit your application.`;

    payloadList.push({
      title: role,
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

  // Map Internships payload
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

  // Clear and insert opportunities
  console.log(`Clearing existing opportunities in database...`);
  const { error: clearError } = await supabase
    .from('opportunities')
    .delete()
    .neq('title', 'XYZ_CLEAR_ALL');

  if (clearError) {
    console.warn('Could not clear opportunities table:', clearError.message);
  }

  console.log(`Inserting ${payloadList.length} opportunities into Supabase...`);
  const { error: insertError } = await supabase
    .from('opportunities')
    .insert(payloadList);

  if (insertError) {
    console.error('Failed to seed opportunities into Supabase:', insertError);
    process.exit(1);
  }

  // Clear and insert partner logos
  console.log('Syncing partner logos with Supabase...');
  const { error: clearLogosError } = await supabase
    .from('partner_logos')
    .delete()
    .neq('company_name', 'XYZ_CLEAR_ALL');

  if (clearLogosError) {
    console.warn('Could not clear partner_logos table:', clearLogosError.message);
  }

  const logosPayload = mappingList.map(m => ({
    company_name: m.name,
    logo_url: m.logo
  }));

  const { error: insertLogosError } = await supabase
    .from('partner_logos')
    .insert(logosPayload);

  if (insertLogosError) {
    console.error('Failed to seed partner logos into Supabase:', insertLogosError);
    process.exit(1);
  }

  console.log('Successfully seeded database with opportunities and partner logos!');

  // Cleanup temp unzipped directories
  console.log('Cleaning up temp unzipped files...');
  fs.rmSync(tempJobsDir, { recursive: true, force: true });
  fs.rmSync(tempInternshipDir, { recursive: true, force: true });

  console.log('Done!');
  process.exit(0);
}

run();
