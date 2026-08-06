import fs from 'fs';
import path from 'path';
import xlsx from 'xlsx';
import dotenv from 'dotenv';
import crypto from 'crypto';
import { createClient } from '@supabase/supabase-js';

// Load environment variables
dotenv.config();

const excelPath = path.resolve(process.cwd(), 'Proper_RegNo.xlsx');
const outputJsonPath = path.resolve(process.cwd(), 'src/data/alumni_records.json');

const supabaseUrl = process.env.SUPABASE_URL || '';
const supabaseAnonKey = process.env.SUPABASE_ANON_KEY || '';
const supabase = supabaseUrl && supabaseAnonKey ? createClient(supabaseUrl, supabaseAnonKey) : null;

function parseExcelDate(val: any): string | null {
  if (!val) return null;
  if (typeof val === 'number') {
    try {
      const dateObj = xlsx.SSF.parse_date_code(val);
      if (dateObj) {
        const month = String(dateObj.m).padStart(2, '0');
        const day = String(dateObj.d).padStart(2, '0');
        return `${dateObj.y}-${month}-${day}`;
      }
    } catch (e) {}
  }
  return String(val).trim();
}

function parseGraduationYear(batchStr: string): number | null {
  if (!batchStr) return null;
  const matches = batchStr.match(/\b(20\d{2})\b/g);
  if (matches && matches.length > 0) {
    return parseInt(matches[matches.length - 1], 10);
  }
  return null;
}

async function importAlumni() {
  console.log(`🔍 Loading Excel file: ${excelPath}`);
  if (!fs.existsSync(excelPath)) {
    console.error(`❌ Excel file not found at: ${excelPath}`);
    process.exit(1);
  }

  const workbook = xlsx.readFile(excelPath);
  const sheetName = workbook.SheetNames[0];
  const sheet = workbook.Sheets[sheetName];
  const rows = xlsx.utils.sheet_to_json(sheet);

  console.log(`Loaded ${rows.length} rows from Excel sheet.`);

  // Load existing records if any
  const existingRecords = new Map<string, string>(); // Key: register_number, Value: ID
  if (fs.existsSync(outputJsonPath)) {
    try {
      const existingJson = JSON.parse(fs.readFileSync(outputJsonPath, 'utf-8'));
      if (Array.isArray(existingJson)) {
        for (const r of existingJson) {
          if (r.register_number) {
            existingRecords.set(r.register_number.trim().toUpperCase(), r.id);
          }
        }
      }
    } catch (e) {}
  }

  if (supabase) {
    try {
      const { data, error } = await supabase.from('alumni_records').select('id, register_number');
      if (!error && data) {
        for (const r of data) {
          if (r.register_number) {
            existingRecords.set(r.register_number.trim().toUpperCase(), r.id);
          }
        }
      }
    } catch (e) {}
  }

  const allRecords: any[] = [];
  const processedRegs = new Set<string>();
  const processedEmails = new Set<string>();

  for (const row of rows as any[]) {
    const rawReg = row['Register Number'];
    if (!rawReg) continue;

    const regNum = String(rawReg).trim().toUpperCase();
    if (processedRegs.has(regNum)) continue;

    const emailRaw = row['Email ID'];
    const email = emailRaw ? String(emailRaw).trim().toLowerCase() : null;
    
    if (email && processedEmails.has(email)) {
      console.warn(`⚠️ Skipping row with duplicate email: ${email} (Reg: ${regNum})`);
      continue;
    }

    const name = String(row['Full Name of Alumni'] || '').trim();
    const dob = parseExcelDate(row['Date of Birth']);
    const department = String(row['Programme Studied '] || row['Programme Studied'] || 'MCA').trim();
    const batch = String(row['Batch'] || '').trim();
    const company = String(row['Company Name'] || '').trim();
    const designation = String(row['Job Role / Designation / Entrepreneurship'] || '').trim();
    const skills = String(row['Core Skills & Areas of Expertise'] || '').trim();
    const phone = row['Phone Number'] ? String(row['Phone Number']).trim() : null;
    const linkedin = row['LinkedIn Profile URL'] ? String(row['LinkedIn Profile URL']).trim() : null;
    const gradYear = parseGraduationYear(batch);

    let id = existingRecords.get(regNum);
    if (!id) {
      id = crypto.randomUUID();
    }

    const record = {
      id,
      register_number: regNum,
      name,
      dob,
      department,
      batch,
      graduation_year: gradYear,
      phone_number: phone,
      email,
      personal_email: email,
      status: 'pre_registered',
      company_name: company === 'NA' ? '' : company,
      designation: designation === 'NA' ? '' : designation,
      skills: skills === 'NA' ? '' : skills,
      linkedin_url: linkedin === 'NA' ? '' : linkedin
    };

    allRecords.push(record);
    processedRegs.add(regNum);
    if (email) processedEmails.add(email);
  }

  console.log(`Parsed ${allRecords.length} unique alumni records.`);

  // Write to local fallback JSON
  const dataDir = path.dirname(outputJsonPath);
  if (!fs.existsSync(dataDir)) {
    fs.mkdirSync(dataDir, { recursive: true });
  }
  fs.writeFileSync(outputJsonPath, JSON.stringify(allRecords, null, 2));
  console.log(`💾 Saved local backup JSON to: ${outputJsonPath}`);

  // Upload to Supabase
  if (supabase) {
    console.log('🚀 Uploading/upserting to Supabase...');
    const batchSize = 100;
    let successCount = 0;

    for (let i = 0; i < allRecords.length; i += batchSize) {
      const batch = allRecords.slice(i, i + batchSize);
      const { error } = await supabase
        .from('alumni_records')
        .upsert(batch, { onConflict: 'register_number' });

      if (error) {
        console.error(`❌ Failed to upload batch starting at index ${i}:`, error.message);
      } else {
        successCount += batch.length;
        console.log(`Uploaded ${successCount}/${allRecords.length} records`);
      }
    }
    console.log('✅ Supabase sync complete.');
  } else {
    console.log('⚠️ Supabase config missing. Skipped database insert.');
  }
}

importAlumni();
