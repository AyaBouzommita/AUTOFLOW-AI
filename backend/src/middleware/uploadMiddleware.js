import multer from 'multer';
import path from 'path';
import fs from 'fs';
import { v4 as uuidv4 } from 'uuid';
import { env } from '../config/env.js';
import { inspectCsvFile, deleteTempFile, sanitizeFileName } from '../services/fileService.js';

// Ensure upload directory exists safely
if (!fs.existsSync(env.UPLOAD_DIR)) {
  fs.mkdirSync(env.UPLOAD_DIR, { recursive: true });
}

const storage = multer.diskStorage({
  destination: (req, file, cb) => {
    cb(null, env.UPLOAD_DIR);
  },
  filename: (req, file, cb) => {
    const sanitizedOriginal = sanitizeFileName(file.originalname);
    const uniqueName = `${uuidv4()}-${Date.now()}-${sanitizedOriginal}`;
    cb(null, uniqueName);
  }
});

const fileFilter = (req, file, cb) => {
  const allowedExtensions = ['.csv'];
  const ext = path.extname(file.originalname).toLowerCase();

  const allowedMimeTypes = ['text/csv', 'text/plain', 'application/vnd.ms-excel'];

  if (!allowedExtensions.includes(ext) || !allowedMimeTypes.includes(file.mimetype)) {
    return cb(new Error('Invalid file type. Only standard .csv files are supported.'), false);
  }

  cb(null, true);
};

export const uploadSingleCsv = multer({
  storage,
  limits: {
    fileSize: env.MAX_FILE_SIZE, // 5 MB
    files: 1
  },
  fileFilter
}).single('file');

// Middleware to perform deep magic-bytes content inspection on uploaded CSV
export const validateCsvFileContent = async (req, res, next) => {
  if (!req.file) {
    return next(); // CSV is optional for certain workflows
  }

  const filePath = req.file.path;

  try {
    const inspection = await inspectCsvFile(filePath);
    req.csvMetadata = {
      originalName: req.file.originalname,
      filename: req.file.filename,
      path: filePath,
      size: inspection.fileSize,
      mimeType: req.file.mimetype,
      rowCount: inspection.rowCount,
      columnCount: inspection.columnCount,
      columns: inspection.columns
    };
    next();
  } catch (error) {
    // Delete invalid or malicious file immediately
    await deleteTempFile(filePath);
    return res.status(400).json({
      success: false,
      error: `Invalid CSV file: ${error.message}`
    });
  }
};
