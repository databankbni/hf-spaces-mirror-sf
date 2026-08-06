import fs from 'fs';
import path from 'path';
import xlsx from 'xlsx';
import dotenv from 'dotenv';
import crypto from 'crypto';
import { createClient } from '@supabase/supabase-js';

// Load environment variables
dotenv.config();

const alumniDir = '/home/akeno/Projects/SRM-PORTAL/Alumni';
const outputJsonPath = '/home/akeno/Projects/SRM-PORTAL/SRM-PORTAL-BACK/src/data/alumni_records.json';

const supabaseUrl = process.env.SUPABASE_URL || '';
const supabaseAnonKey = process.env.SUPABASE_ANON_KEY || '';
const supabase = supabaseUrl && supabaseAnonKey ? createClient(supabaseUrl, supabaseAnonKey) : null;

// Helpers to find value by aliases
function getValueByAliases(row: any, aliases: string[]): any {
  for (const key of Object.keys(row)) {
    const cleanKey = key.toLowerCase().trim().replace(/\s+/g, ' ');
    if (aliases.includes(cleanKey)) {
      const val = row[key];
      if (val === undefined || val === null || String(val).trim() === '' || String(val).trim().toUpperCase() === 'NAN') {
        continue;
      }
      return val;
    }
  }
  return null;
}

// Column aliases mapping
const aliasesMap = {
  registerNumber: ['register number', 'register number ', 'reg no', 'reg no ', 's', 'register number'],
  name: ['name', 'name of the alumni', 'name of the alumni ', 'name of the alumni  ', 'name of the alumni', 'name of the alumni ', 'name of the alumni  '],
  dob: ['dob', 'dob ', 'date of birth'],
  department: ['department'],
  batch: ['batch', 'year of studying', 'year of studying '],
  phone: ['phone number', 'phone number ', 'mobile no', 'contact no', 'contact no ', 'phone number', 'phone number '],
  emailOfficial: ['srm alumni mail id', 'email address', 'email address '],
  emailPersonal: ['personal email id', 'personal mail id', 'email id', 'email id ', 'e mail id', 'e mail id ', 'email address', 'email address ']
};

function parseGraduationYear(batchStr: string): number | null {
  if (!batchStr) return null;
  const matches = batchStr.match(/\b(20\d{2})\b/g);
  if (matches && matches.length > 0) {
    return parseInt(matches[matches.length - 1], 10);
  }
  return null;
}

async function importAlumni() {
  console.log('🔍 Scanning Alumni directory...');
  
  if (!fs.existsSync(alumniDir)) {
    console.error(`❌ Alumni directory not found at: ${alumniDir}`);
    process.exit(1);
  }

  const files = fs.readdirSync(alumniDir).filter(f => f.endsWith('.xlsx'));
  console.log(`Found ${files.length} Excel files.`);

  // 1. Fetch existing records to preserve IDs (prevent duplicates on null register_number)
  const existingRecords = new Map<string, string>(); // Key: regNum or email, Value: ID
  
  // Try loading from existing JSON first
  if (fs.existsSync(outputJsonPath)) {
    try {
      const existingJson = JSON.parse(fs.readFileSync(outputJsonPath, 'utf-8'));
      if (Array.isArray(existingJson)) {
        for (const r of existingJson) {
          if (r.id) {
            if (r.register_number) existingRecords.set(`reg:${r.register_number}`, r.id);
            if (r.email) existingRecords.set(`email:${r.email}`, r.id);
          }
        }
      }
    } catch (e) {}
  }

  // Try loading from Supabase if configured
  if (supabase) {
    try {
      const { data, error } = await supabase.from('alumni_records').select('id, register_number, email');
      if (!error && data) {
        for (const r of data) {
          if (r.register_number) existingRecords.set(`reg:${r.register_number}`, r.id);
          if (r.email) existingRecords.set(`email:${r.email}`, r.id);
        }
      }
    } catch (e) {}
  }

  const allRecords: any[] = [];
  const processedRegs = new Set<string>();
  const processedEmails = new Set<string>();

  for (const file of files) {
    const filePath = path.join(alumniDir, file);
    console.log(`\nProcessing file: ${file}`);
    
    try {
      const workbook = xlsx.readFile(filePath);
      const sheetName = workbook.SheetNames[0];
      const sheet = workbook.Sheets[sheetName];
      const rows = xlsx.utils.sheet_to_json(sheet);
      
      console.log(`- Loaded sheet with ${rows.length} rows`);
      
      let fileCount = 0;
      for (const row of rows as any[]) {
        // Extract fields
        let regNum = getValueByAliases(row, aliasesMap.registerNumber);
        const name = getValueByAliases(row, aliasesMap.name);
        const dobVal = getValueByAliases(row, aliasesMap.dob);
        const department = getValueByAliases(row, aliasesMap.department);
        const batch = getValueByAliases(row, aliasesMap.batch);
        const phone = getValueByAliases(row, aliasesMap.phone);
        
        const emailOfficial = getValueByAliases(row, aliasesMap.emailOfficial);
        const emailPersonal = getValueByAliases(row, aliasesMap.emailPersonal);
        
        let email = emailOfficial || emailPersonal;
        let personalEmail = emailPersonal !== email ? emailPersonal : null;

        // Clean and validate register number
        if (regNum) {
          regNum = String(regNum).trim();
          if (regNum.endsWith('.0')) {
            regNum = regNum.slice(0, -2);
          }
          if (regNum.toLowerCase().startsWith('temp_') || regNum === '') {
            regNum = null;
          }
        } else {
          regNum = null;
        }

        if (email) {
          email = String(email).trim().toLowerCase();
        } else {
          email = null;
        }

        // Must have at least a register number or an email
        if (!regNum && !email) {
          continue;
        }

        // Skip duplicates within the current run
        if (regNum && processedRegs.has(regNum)) {
          continue;
        }
        if (email && processedEmails.has(email)) {
          continue;
        }

        // Find existing record ID to preserve it (updates instead of inserting duplicates)
        let recordId: string | null = null;
        if (regNum && existingRecords.has(`reg:${regNum}`)) {
          recordId = existingRecords.get(`reg:${regNum}`)!;
        } else if (email && existingRecords.has(`email:${email}`)) {
          recordId = existingRecords.get(`email:${email}`)!;
        }

        if (!recordId) {
          recordId = crypto.randomUUID();
        }

        // Format DOB
        let dobStr: string | null = null;
        if (dobVal) {
          if (dobVal instanceof Date) {
            dobStr = dobVal.toISOString().split('T')[0];
          } else if (typeof dobVal === 'number') {
            const dateObj = xlsx.SSF.parse_date_code(dobVal);
            if (dateObj) {
              const month = String(dateObj.m).padStart(2, '0');
              const day = String(dateObj.d).padStart(2, '0');
              dobStr = `${dateObj.y}-${month}-${day}`;
            }
          } else {
            dobStr = String(dobVal).trim();
          }
        }

        const graduationYear = parseGraduationYear(String(batch || ''));

        const record = {
          id: recordId,
          register_number: regNum,
          name: String(name || '').trim(),
          dob: dobStr,
          department: String(department || '').trim(),
          batch: String(batch || '').trim(),
          graduation_year: graduationYear,
          phone_number: phone ? String(phone).trim() : null,
          email: email,
          personal_email: personalEmail ? String(personalEmail).trim().toLowerCase() : null,
          status: 'pre_registered'
        };

        allRecords.push(record);
        if (regNum) processedRegs.add(regNum);
        if (email) processedEmails.add(email);
        fileCount++;
      }
      console.log(`- Successfully parsed ${fileCount} records`);
    } catch (err: any) {
      console.error(`❌ Error parsing ${file}:`, err.message);
    }
  }

  console.log(`\nTotal unique alumni records parsed: ${allRecords.length}`);

  // 1. Write fallback JSON file
  try {
    const dataDir = path.dirname(outputJsonPath);
    if (!fs.existsSync(dataDir)) {
      fs.mkdirSync(dataDir, { recursive: true });
    }
    fs.writeFileSync(outputJsonPath, JSON.stringify(allRecords, null, 2));
    console.log(`💾 Fallback JSON saved to: ${outputJsonPath}`);
  } catch (err: any) {
    console.error(`❌ Failed to save fallback JSON:`, err.message);
  }

  // 2. Upload to Supabase if configured
  if (supabase) {
    console.log('🚀 Uploading to Supabase...');
    const batchSize = 500;
    let successCount = 0;
    
    for (let i = 0; i < allRecords.length; i += batchSize) {
      const batch = allRecords.slice(i, i + batchSize);
      const { error } = await supabase
        .from('alumni_records')
        .upsert(batch, { onConflict: 'id' }); // Upsert on conflict of 'id' which handles null register numbers perfectly
        
      if (error) {
        console.error(`❌ Error uploading batch starting at index ${i}:`, error.message);
      } else {
        successCount += batch.length;
        console.log(`Uploaded ${successCount}/${allRecords.length} records`);
      }
    }
  } else {
    console.log('⚠️ Supabase credentials not set. Skipping DB upload.');
  }

  console.log('\n✅ Import process completed!');
}

importAlumni();
