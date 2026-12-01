import fs from 'fs';
import path from 'path';
import readline from 'readline';
import { env } from '../config/env.js';

export const sanitizeFileName = (fileName) => {
  if (!fileName || typeof fileName !== 'string') {
    return 'unnamed.csv';
  }
  // Normalize Windows and POSIX separators before extracting basename cross-platform
  const normalized = fileName.replace(/\\/g, '/');
  return path.posix.basename(normalized).replace(/[^a-zA-Z0-9._-]/g, '_') || 'unnamed.csv';
};

export const deleteTempFile = async (filePath) => {
  if (!filePath) return false;

  try {
    const resolvedPath = path.resolve(filePath);
    const resolvedUploadDir = path.resolve(env.UPLOAD_DIR);

    // Confinement check: path must reside strictly inside UPLOAD_DIR
    if (!resolvedPath.startsWith(resolvedUploadDir)) {
      console.warn(`[Security Alert] Denied attempt to delete file outside upload directory: ${filePath}`);
      return false;
    }

    if (fs.existsSync(resolvedPath)) {
      await fs.promises.unlink(resolvedPath);
      return true;
    }
  } catch (error) {
    console.error(`[FileService] Failed to clean up file ${filePath}: ${error.message}`);
  }
  return false;
};

// Known binary executable and archive magic byte signatures to reject
const DANGEROUS_MAGIC_SIGNATURES = [
  Buffer.from([0x4d, 0x5a]),             // 'MZ' Windows DOS/PE executable
  Buffer.from([0x7f, 0x45, 0x4c, 0x46]), // ELF Linux executable
  Buffer.from([0x25, 0x50, 0x44, 0x46]), // '%PDF'
  Buffer.from([0x50, 0x4b, 0x03, 0x04]), // 'PK..' Zip / JAR / Office XML
  Buffer.from([0x1f, 0x8b])              // Gzip
];

export const resolveConfinedUploadPath = (filePath) => {
  if (!filePath || typeof filePath !== 'string') {
    throw new Error('Security Violation: Missing file path.');
  }
  const resolvedPath = path.resolve(filePath);
  const resolvedUploadDir = path.resolve(env.UPLOAD_DIR);

  if (!resolvedPath.startsWith(resolvedUploadDir)) {
    throw new Error('Security Violation: File path traversal detected.');
  }

  return resolvedPath;
};

const detectDelimiter = (headerLine) => {
  if (headerLine.includes(';') && !headerLine.includes(',')) return ';';
  if (headerLine.includes('\t') && !headerLine.includes(',')) return '\t';
  return ',';
};

const parseCsvLine = (line, delimiter = ',') => {
  const values = [];
  let current = '';
  let inQuotes = false;

  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        current += '"';
        i++;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === delimiter && !inQuotes) {
      values.push(current.trim());
      current = '';
    } else {
      current += ch;
    }
  }
  values.push(current.trim());
  return values;
};

export const readCsvPreview = async (filePath, maxRows = 200) => {
  const resolvedPath = resolveConfinedUploadPath(filePath);
  if (!fs.existsSync(resolvedPath)) {
    throw new Error('Dataset file does not exist on disk.');
  }

  return new Promise((resolve, reject) => {
    const fileStream = fs.createReadStream(resolvedPath, { encoding: 'utf8' });
    const rl = readline.createInterface({ input: fileStream, crlfDelay: Infinity });

    let lineIndex = 0;
    let delimiter = ',';
    let columns = [];
    const rows = [];
    const rawLines = [];
    let truncated = false;

    rl.on('line', (line) => {
      const trimmed = line.trim();
      if (!trimmed) return;

      if (lineIndex === 0) {
        delimiter = detectDelimiter(trimmed);
        columns = parseCsvLine(trimmed, delimiter).map((c) => c.replace(/^["']|["']$/g, '').trim());
        rawLines.push(line);
      } else if (rows.length < maxRows) {
        const parsed = parseCsvLine(trimmed, delimiter);
        const rowObj = {};
        columns.forEach((col, idx) => {
          rowObj[col] = parsed[idx] ?? '';
        });
        rows.push(rowObj);
        rawLines.push(line);
      } else {
        truncated = true;
      }
      lineIndex++;
    });

    rl.on('close', () => {
      resolve({
        columns,
        rows,
        totalRows: Math.max(0, lineIndex - 1),
        truncated,
        rawPreview: rawLines.join('\n')
      });
    });

    rl.on('error', (err) => {
      reject(new Error(`Failed to read CSV stream: ${err.message}`));
    });
  });
};

export const inspectCsvFile = async (filePath) => {
  const resolvedPath = resolveConfinedUploadPath(filePath);

  if (!fs.existsSync(resolvedPath)) {
    throw new Error('File does not exist on disk.');
  }

  const stat = await fs.promises.stat(resolvedPath);
  if (stat.size === 0) {
    throw new Error('The uploaded CSV file is completely empty.');
  }

  // 1. Check first bytes for executable or binary file signatures
  const fd = await fs.promises.open(resolvedPath, 'r');
  const buffer = Buffer.alloc(16);
  await fd.read(buffer, 0, 16, 0);
  await fd.close();

  for (const sig of DANGEROUS_MAGIC_SIGNATURES) {
    if (buffer.subarray(0, sig.length).equals(sig)) {
      throw new Error('Security Violation: Disguised binary or executable file format detected.');
    }
  }

  // 2. Read first rows to extract headers and line counts safely via streaming
  return new Promise((resolve, reject) => {
    const fileStream = fs.createReadStream(resolvedPath, { encoding: 'utf8' });
    const rl = readline.createInterface({ input: fileStream, crlfDelay: Infinity });

    let lineCount = 0;
    let headerLine = null;
    let columns = [];

    rl.on('line', (line) => {
      const trimmed = line.trim();
      if (!trimmed) return; // skip empty lines

      if (lineCount === 0) {
        headerLine = trimmed;
        // Detect delimiter: comma, semicolon, tab
        let delimiter = ',';
        if (trimmed.includes(';') && !trimmed.includes(',')) delimiter = ';';
        else if (trimmed.includes('\t') && !trimmed.includes(',')) delimiter = '\t';

        columns = headerLine.split(delimiter).map((c) => c.replace(/^["']|["']$/g, '').trim());
      }
      lineCount++;
    });

    rl.on('close', () => {
      if (lineCount === 0 || columns.length === 0) {
        return reject(new Error('CSV file contains no valid tabular data or columns.'));
      }

      resolve({
        rowCount: Math.max(0, lineCount - 1), // Exclude header line
        columnCount: columns.length,
        columns: columns.slice(0, 100), // Cap at 100 columns metadata
        fileSize: stat.size
      });
    });

    rl.on('error', (err) => {
      reject(new Error(`Failed to read CSV stream: ${err.message}`));
    });
  });
};
