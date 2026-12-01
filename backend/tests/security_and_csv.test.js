import { describe, it, expect, vi, beforeEach } from 'vitest';
import supertest from 'supertest';
import app from '../src/app.js';
import { inspectCsvFile, deleteTempFile, sanitizeFileName } from '../src/services/fileService.js';
import { env } from '../src/config/env.js';
import fs from 'fs';
import path from 'path';

const request = supertest(app);

describe('D. Upload CSV and File Security', () => {
  const tempDir = env.UPLOAD_DIR;

  beforeEach(() => {
    if (!fs.existsSync(tempDir)) {
      fs.mkdirSync(tempDir, { recursive: true });
    }
  });

  it('should sanitize dangerous file names and strip traversal characters', () => {
    expect(sanitizeFileName('../../etc/passwd.csv')).toBe('passwd.csv');
    expect(sanitizeFileName('..\\..\\windows\\system32\\cmd.exe.csv')).toBe('cmd.exe.csv');
    expect(sanitizeFileName('normal-file_123.csv')).toBe('normal-file_123.csv');
    expect(sanitizeFileName('')).toBe('unnamed.csv');
  });

  it('should accept and accurately inspect a valid CSV file', async () => {
    const validCsvPath = path.join(tempDir, 'valid-test.csv');
    fs.writeFileSync(validCsvPath, 'id,name,value\n1,alpha,100\n2,beta,200\n3,gamma,300\n');

    try {
      const inspection = await inspectCsvFile(validCsvPath);
      expect(inspection.rowCount).toBe(3);
      expect(inspection.columnCount).toBe(3);
      expect(inspection.columns).toEqual(['id', 'name', 'value']);
      expect(inspection.fileSize).toBeGreaterThan(0);
    } finally {
      await deleteTempFile(validCsvPath);
    }
  });

  it('should reject a disguised binary file (e.g. Windows PE executable magic bytes)', async () => {
    const binaryPath = path.join(tempDir, 'malicious.csv');
    // Write 'MZ' executable magic header
    fs.writeFileSync(binaryPath, Buffer.from([0x4d, 0x5a, 0x90, 0x00, 0x03, 0x00, 0x00, 0x00]));

    try {
      await expect(inspectCsvFile(binaryPath)).rejects.toThrow(
        'Security Violation: Disguised binary or executable file format detected.'
      );
    } finally {
      await deleteTempFile(binaryPath);
    }
  });

  it('should reject a disguised PDF file (%PDF magic header)', async () => {
    const pdfPath = path.join(tempDir, 'document.csv');
    fs.writeFileSync(pdfPath, Buffer.from('%PDF-1.4 Fake PDF Content'));

    try {
      await expect(inspectCsvFile(pdfPath)).rejects.toThrow(
        'Security Violation: Disguised binary or executable file format detected.'
      );
    } finally {
      await deleteTempFile(pdfPath);
    }
  });

  it('should reject a completely empty CSV file', async () => {
    const emptyPath = path.join(tempDir, 'empty.csv');
    fs.writeFileSync(emptyPath, '');

    try {
      await expect(inspectCsvFile(emptyPath)).rejects.toThrow(
        'The uploaded CSV file is completely empty.'
      );
    } finally {
      await deleteTempFile(emptyPath);
    }
  });

  it('should reject file deletion attempts outside UPLOAD_DIR (path traversal protection)', async () => {
    const outsidePath = path.resolve('../package.json');
    const result = await deleteTempFile(outsidePath);
    expect(result).toBe(false);
  });
});
