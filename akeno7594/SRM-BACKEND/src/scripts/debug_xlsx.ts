import pkg from 'xlsx';
import * as path from 'path';

const { readFile, utils } = pkg;

function inspectFile(filename: string) {
  const filePath = path.resolve(process.cwd(), filename);
  console.log(`Inspecting ${filename} at ${filePath}...`);
  const workbook = readFile(filePath);
  const sheetName = workbook.SheetNames[0];
  const sheet = workbook.Sheets[sheetName];
  const data = utils.sheet_to_json(sheet);
  console.log(`Total rows: ${data.length}`);
  if (data.length > 0) {
    console.log('Columns:', Object.keys(data[0] as object));
    console.log('First row sample:', data[0]);
  }
  console.log('-----------------------------------');
}

inspectFile('Jobs.xlsx');
inspectFile('Internship.xlsx');
