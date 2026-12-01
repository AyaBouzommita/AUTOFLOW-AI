import React, { useState } from 'react';
import { FileText, Table, Code2, Download } from 'lucide-react';
import { Modal } from '../common/Modal';
import { Button } from '../common/Button';
import { Spinner } from '../common/Spinner';

export const CsvPreviewModal = ({
  isOpen,
  onClose,
  dataset,
  loading = false,
  error = '',
  onDownload
}) => {
  const [viewMode, setViewMode] = useState('table');

  const columns = dataset?.columns || [];
  const rows = dataset?.rows || [];

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title={dataset?.originalName || 'CSV Dataset Preview'}
      subtitle={
        dataset
          ? `${dataset.rowCount ?? rows.length} rows • ${dataset.columnCount ?? columns.length} columns${
              dataset.size ? ` • ${(dataset.size / 1024).toFixed(1)} KB` : ''
            }`
          : 'Inspecting dataset contents'
      }
      maxWidth="max-w-5xl"
      footer={
        <div className="flex items-center justify-between w-full">
          <div className="text-[11px] text-slate-500">
            {dataset?.truncated ? 'Showing first 200 rows for preview.' : 'Showing complete dataset.'}
          </div>
          <div className="flex items-center gap-2">
            {onDownload && (
              <Button size="sm" variant="secondary" onClick={onDownload} icon={Download}>
                Download CSV
              </Button>
            )}
            <Button size="sm" variant="primary" onClick={onClose}>
              Close
            </Button>
          </div>
        </div>
      }
    >
      {loading ? (
        <div className="py-12 flex justify-center">
          <Spinner size="lg" />
        </div>
      ) : error ? (
        <div className="p-4 rounded-xl bg-red-50 border border-red-200 text-xs text-brand-error">
          {error}
        </div>
      ) : !dataset ? (
        <p className="text-xs text-slate-500 text-center py-8">No dataset preview available.</p>
      ) : (
        <div className="space-y-3">
          {/* View Toggle */}
          <div className="flex items-center justify-between">
            <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setViewMode('table')}
                className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-md font-medium transition-colors ${
                  viewMode === 'table'
                    ? 'bg-white text-slate-900 shadow-2xs'
                    : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                <Table className="h-3.5 w-3.5" />
                <span>Table View</span>
              </button>
              <button
                type="button"
                onClick={() => setViewMode('raw')}
                className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-md font-medium transition-colors ${
                  viewMode === 'raw'
                    ? 'bg-white text-slate-900 shadow-2xs'
                    : 'text-slate-500 hover:text-slate-800'
                }`}
              >
                <Code2 className="h-3.5 w-3.5" />
                <span>Raw CSV</span>
              </button>
            </div>

            <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
              <FileText className="h-3.5 w-3.5 text-emerald-600" />
              <span>Read-only safe preview</span>
            </div>
          </div>

          {/* Content Area */}
          {viewMode === 'table' ? (
            <div className="border border-slate-200 rounded-xl overflow-auto max-h-[60vh]">
              <table className="w-full text-left text-xs border-collapse">
                <thead className="bg-slate-900 text-slate-100 sticky top-0 z-10">
                  <tr>
                    <th className="py-2.5 px-3 font-mono text-[10px] text-slate-400 border-b border-slate-800">#</th>
                    {columns.map((col, idx) => (
                      <th
                        key={idx}
                        className="py-2.5 px-3 font-semibold whitespace-nowrap border-b border-slate-800"
                      >
                        {col}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white">
                  {rows.map((row, rIdx) => (
                    <tr key={rIdx} className="hover:bg-slate-50">
                      <td className="py-2 px-3 font-mono text-[10px] text-slate-400 bg-slate-50/50">
                        {rIdx + 1}
                      </td>
                      {columns.map((col, cIdx) => (
                        <td key={cIdx} className="py-2 px-3 text-slate-700 whitespace-nowrap font-mono text-[11px]">
                          {row[col] !== undefined && row[col] !== '' ? row[col] : '—'}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <pre className="bg-slate-950 text-slate-200 p-4 rounded-xl text-[11px] font-mono overflow-auto max-h-[60vh] whitespace-pre">
              {dataset.rawPreview || ''}
            </pre>
          )}
        </div>
      )}
    </Modal>
  );
};

export default CsvPreviewModal;
