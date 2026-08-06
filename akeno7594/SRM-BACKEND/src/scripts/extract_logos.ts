import pkg from 'xlsx';
import * as fs from 'fs';
import * as path from 'path';

const { readFile, utils } = pkg;

interface DrawingMap {
  row: number;
  col: number;
  rId: string;
}

function parseDrawings(drawingXmlPath: string, relsPath: string): Record<string, string> {
  if (!fs.existsSync(drawingXmlPath) || !fs.existsSync(relsPath)) {
    console.warn(`Drawing files not found at ${drawingXmlPath}`);
    return {};
  }

  const drawingXml = fs.readFileSync(drawingXmlPath, 'utf-8');
  const relsXml = fs.readFileSync(relsPath, 'utf-8');

  // Parse Relationships: rId -> Target (e.g., ../media/image1.png)
  const relMap: Record<string, string> = {};
  const relRegex = /<Relationship\s+Id="([^"]+)"[^>]+Target="([^"]+)"/g;
  let match;
  while ((match = relRegex.exec(relsXml)) !== null) {
    const target = match[2];
    const filename = path.basename(target);
    relMap[match[1]] = filename;
  }

  // Parse drawing cell anchors to get row -> rId mapping
  // Since we want to find <xdr:row> inside <xdr:from> and then the r:embed in the same anchor
  const anchorRegex = /<xdr:twoCellAnchor[^>]*>([\s\S]*?)<\/xdr:twoCellAnchor>/g;
  const rowMap: Record<number, string> = {};

  while ((match = anchorRegex.exec(drawingXml)) !== null) {
    const anchorContent = match[1];
    
    // Find row in <xdr:from>
    const fromRegex = /<xdr:from>([\s\S]*?)<\/xdr:from>/;
    const fromMatch = fromRegex.exec(anchorContent);
    if (!fromMatch) continue;
    
    const fromContent = fromMatch[1];
    const rowMatch = /<xdr:row>(\d+)<\/xdr:row>/.exec(fromContent);
    if (!rowMatch) continue;
    
    const row = parseInt(rowMatch[1], 10);

    // Find r:embed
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

function mapLogos(excelFile: string, tempFolder: string, isJob: boolean) {
  const filePath = path.resolve(process.cwd(), excelFile);
  const workbook = readFile(filePath);
  const sheet = workbook.Sheets[workbook.SheetNames[0]];
  const rows = utils.sheet_to_json(sheet) as any[];

  const drawingXmlPath = path.resolve(process.cwd(), tempFolder, 'xl/drawings/drawing1.xml');
  const relsPath = path.resolve(process.cwd(), tempFolder, 'xl/drawings/_rels/drawing1.xml.rels');

  const rowToImage = parseDrawings(drawingXmlPath, relsPath);
  console.log(`\n=== Mapping for ${excelFile} ===`);
  console.log('Row -> Image mapping:', rowToImage);

  rows.forEach((row, index) => {
    // Spreadsheet rows usually start from row 1 (index 1) for the second row in excel, which corresponds to data index 0
    const excelRow = index + 1; // row 1 in drawing XML is row 2 in Excel sheet, which is rows[0]
    const image = rowToImage[excelRow];
    const company = isJob ? row['Company Name'] : row['Company'];
    const role = isJob ? row['Job Role'] : row['Internship Role'];
    console.log(`Excel Row ${excelRow + 1} | Data Index ${index} | Company: ${company} | Role: ${role} | Logo: ${image || 'None'}`);
  });
}

mapLogos('Jobs.xlsx', 'temp_jobs', true);
mapLogos('Internship.xlsx', 'temp_internships', false);
