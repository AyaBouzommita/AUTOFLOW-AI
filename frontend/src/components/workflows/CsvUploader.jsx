import React, { useState, useRef } from 'react';
import { UploadCloud, FileText, CheckCircle, AlertCircle, X, Eye } from 'lucide-react';
import { CsvPreviewModal } from './CsvPreviewModal';

const MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024; // 5MB

const parseLocalCsv = (text, maxRows = 200) => {
  const lines = text.split(/\r?\n/).filter((l) => l.trim().length > 0);
  if (lines.length === 0) return { columns: [], rows: [], rowCount: 0, columnCount: 0, rawPreview: '', truncated: false };
  const header = lines[0];
  const delimiter = header.includes(';') && !header.includes(',') ? ';' : header.includes('\t') && !header.includes(',') ? '\t' : ',';
  const splitRow = (line) => line.split(delimiter).map((v) => v.replace(/^["']|["']$/g, '').trim());
  const columns = splitRow(header);
  const dataLines = lines.slice(1, maxRows + 1);
  const rows = dataLines.map((line) => {
    const vals = splitRow(line);
    const obj = {};
    columns.forEach((col, i) => { obj[col] = vals[i] ?? ''; });
    return obj;
  });
  return {
    columns,
    rows,
    rowCount: Math.max(0, lines.length - 1),
    columnCount: columns.length,
    truncated: lines.length - 1 > maxRows,
    rawPreview: [header, ...dataLines].join('\n')
  };
};

export const CsvUploader = ({ onFileSelected, selectedFile, error, clearError, metadata }) => {
  const [isDragging, setIsDragging] = useState(false);
  const [validationError, setValidationError] = useState('');
  const [previewOpen, setPreviewOpen] = useState(false);
  const [localPreview, setLocalPreview] = useState(null);
  const fileInputRef = useRef(null);

  const validateAndSelect = (file) => {
    setValidationError('');
    if (clearError) clearError();

    if (!file) return;

    // Check extension and mime type
    const isCsv = file.name.toLowerCase().endsWith('.csv') || file.type === 'text/csv' || file.type === 'application/vnd.ms-excel';
    if (!isCsv) {
      setValidationError('Only CSV files (.csv) are supported.');
      return;
    }

    // Check size limit (5MB)
    if (file.size > MAX_FILE_SIZE_BYTES) {
      setValidationError(`File size exceeds 5 MB limit (${(file.size / (1024 * 1024)).toFixed(2)} MB).`);
      return;
    }

    onFileSelected(file);
  };

  const handleDragOver = (e) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = () => {
    setIsDragging(false);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      validateAndSelect(e.dataTransfer.files[0]);
    }
  };

  const handleRemove = (e) => {
    e.stopPropagation();
    onFileSelected(null);
    setLocalPreview(null);
    setValidationError('');
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const handleOpenLocalPreview = async () => {
    if (!selectedFile) return;
    const text = await selectedFile.text();
    const parsed = parseLocalCsv(text, 200);
    setLocalPreview({
      originalName: selectedFile.name,
      size: selectedFile.size,
      ...parsed
    });
    setPreviewOpen(true);
  };

  const formatFileSize = (bytes) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  };

  const activeError = error || validationError;

  return (
    <div className="w-full space-y-3">
      <input
        ref={fileInputRef}
        type="file"
        accept=".csv,text/csv"
        className="hidden"
        onChange={(e) => {
          if (e.target.files && e.target.files.length > 0) {
            validateAndSelect(e.target.files[0]);
          }
        }}
      />

      {!selectedFile ? (
        <div
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          className={`cursor-pointer border-2 border-dashed rounded-xl p-8 text-center transition-all ${
            isDragging
              ? 'border-brand-primary bg-indigo-50/50 scale-[1.005]'
              : activeError
              ? 'border-brand-error/60 bg-red-50/30 hover:border-brand-error'
              : 'border-slate-300 hover:border-slate-400 bg-white hover:bg-slate-50/50'
          }`}
        >
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-indigo-50 text-brand-primary mb-3">
            <UploadCloud className="h-6 w-6" />
          </div>
          <p className="text-sm font-semibold text-slate-800">
            Click to upload CSV dataset or drag and drop
          </p>
          <p className="text-xs text-slate-500 mt-1">
            CSV format only, strictly up to 5 MB
          </p>
        </div>
      ) : (
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-2xs">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-50 text-emerald-600">
                <FileText className="h-5 w-5" />
              </div>
              <div>
                <p className="text-sm font-semibold text-slate-900">{selectedFile.name}</p>
                <div className="flex items-center gap-2 mt-0.5 text-xs text-slate-500">
                  <span>{formatFileSize(selectedFile.size)}</span>
                  <span>•</span>
                  <span className="flex items-center gap-1 text-emerald-600 font-medium">
                    <CheckCircle className="h-3.5 w-3.5" /> Ready for Analysis
                  </span>
                </div>
              </div>
            </div>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={handleOpenLocalPreview}
                className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium text-indigo-700 bg-indigo-50 hover:bg-indigo-100 rounded-lg border border-indigo-200 transition-colors"
                title="Preview CSV contents"
              >
                <Eye className="h-3.5 w-3.5" />
                <span>View CSV</span>
              </button>
              <button
                type="button"
                onClick={handleRemove}
                className="p-1.5 text-slate-400 hover:text-slate-600 hover:bg-slate-100 rounded-lg transition-colors"
                title="Remove file"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* Dataset Metadata Preview if available */}
          {metadata && (
            <div className="mt-3 pt-3 border-t border-slate-100 grid grid-cols-3 gap-2 text-center text-xs">
              <div className="bg-slate-50 rounded p-1.5">
                <span className="text-slate-400 text-[10px] uppercase font-bold block">Rows</span>
                <span className="font-semibold text-slate-800">{metadata.rowCount ?? '—'}</span>
              </div>
              <div className="bg-slate-50 rounded p-1.5">
                <span className="text-slate-400 text-[10px] uppercase font-bold block">Columns</span>
                <span className="font-semibold text-slate-800">{metadata.columnCount ?? '—'}</span>
              </div>
              <div className="bg-slate-50 rounded p-1.5">
                <span className="text-slate-400 text-[10px] uppercase font-bold block">Type</span>
                <span className="font-semibold text-slate-800">CSV Dataset</span>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Error Notice */}
      {activeError && (
        <div className="flex items-center gap-2 text-xs text-brand-error bg-red-50/80 border border-red-200 px-3 py-2 rounded-lg">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{activeError}</span>
        </div>
      )}

      {/* Local Pre-Upload CSV Preview Modal */}
      <CsvPreviewModal
        isOpen={previewOpen}
        onClose={() => setPreviewOpen(false)}
        dataset={localPreview}
      />
    </div>
  );
};

export default CsvUploader;
