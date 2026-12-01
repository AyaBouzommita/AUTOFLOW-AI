import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { 
  History, 
  FileText, 
  Hash, 
  Clock, 
  CheckCircle2, 
  XCircle, 
  ChevronRight,
  ChevronLeft,
  Eye
} from 'lucide-react';
import { Card, CardHeader, CardBody } from '../components/common/Card';
import { Button } from '../components/common/Button';
import { Badge } from '../components/common/Badge';
import { EmptyState } from '../components/common/EmptyState';
import { Spinner } from '../components/common/Spinner';
import { Modal } from '../components/common/Modal';
import { MarkdownRenderer } from '../components/common/MarkdownRenderer';
import workflowService from '../services/workflowService';

export const HistoryPage = () => {
  const [executions, setExecutions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [selectedExec, setSelectedExec] = useState(null);

  const fetchExecutions = async () => {
    try {
      setLoading(true);
      const data = await workflowService.getExecutions({ page, limit: 10 });
      setExecutions(data.executions || []);
      setTotalPages(data.pagination?.totalPages || 1);
    } catch (err) {
      console.error('Failed to load executions:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchExecutions();
  }, [page]);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-slate-900 tracking-tight">Executions History</h2>
        <p className="text-xs text-slate-500 mt-0.5">
          Audit trail of all Agent 2 executions and deterministic tool outputs
        </p>
      </div>

      {loading ? (
        <div className="py-20 flex justify-center">
          <Spinner size="lg" />
        </div>
      ) : executions.length === 0 ? (
        <EmptyState
          icon={History}
          title="No execution logs yet"
          description="Approve and execute a workflow to record execution traces."
          actionLabel="View Workflows"
          onAction={() => window.location.href = '/workflows'}
        />
      ) : (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-brand-border text-slate-500 uppercase tracking-wider font-semibold">
                <tr>
                  <th className="py-3 px-5">Execution ID</th>
                  <th className="py-3 px-4">Workflow Target</th>
                  <th className="py-3 px-4">Plan Hash</th>
                  <th className="py-3 px-4">Duration</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Executed At</th>
                  <th className="py-3 px-5 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {executions.map((exec) => (
                  <tr key={exec._id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-3.5 px-5 font-mono text-[11px] font-semibold text-slate-800">
                      {exec._id.substring(0, 10)}...
                    </td>
                    <td className="py-3.5 px-4 font-semibold text-slate-800">
                      {exec.workflowId?.name || exec.workflow?.name || 'Workflow'}
                    </td>
                    <td className="py-3.5 px-4 font-mono text-[11px] text-amber-700">
                      {exec.planHash ? `${exec.planHash.substring(0, 12)}...` : 'N/A'}
                    </td>
                    <td className="py-3.5 px-4 text-slate-600 font-mono">
                      {exec.durationMs ? `${(exec.durationMs / 1000).toFixed(2)}s` : '—'}
                    </td>
                    <td className="py-3.5 px-4">
                      <Badge status={exec.executionStatus || exec.status} />
                    </td>
                    <td className="py-3.5 px-4 text-slate-500">
                      {new Date(exec.createdAt).toLocaleString()}
                    </td>
                    <td className="py-3.5 px-5 text-right">
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => setSelectedExec(exec)}
                        icon={Eye}
                      >
                        Inspect
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="p-4 border-t border-brand-border flex items-center justify-between text-xs text-slate-600">
              <span>Page {page} of {totalPages}</span>
              <div className="flex items-center gap-2">
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  icon={ChevronLeft}
                >
                  Previous
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  icon={ChevronRight}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </Card>
      )}

      {/* Detail Inspection Modal */}
      <Modal
        isOpen={!!selectedExec}
        onClose={() => setSelectedExec(null)}
        title="Execution Trace Audit"
        subtitle={`ID: ${selectedExec?._id || ''}`}
        maxWidth="max-w-2xl"
        footer={
          <Button variant="secondary" onClick={() => setSelectedExec(null)}>
            Close
          </Button>
        }
      >
        {selectedExec && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3 bg-slate-50 p-3.5 rounded-xl border border-slate-200">
              <div>
                <span className="text-slate-400 block font-medium">Status</span>
                <Badge status={selectedExec.executionStatus || selectedExec.status} />
              </div>
              <div>
                <span className="text-slate-400 block font-medium">Duration</span>
                <span className="font-mono text-slate-800 font-semibold">
                  {selectedExec.durationMs ? `${(selectedExec.durationMs / 1000).toFixed(2)}s` : 'N/A'}
                </span>
              </div>
              <div className="col-span-2">
                <span className="text-slate-400 block font-medium mb-0.5">Approved SHA-256 Hash</span>
                <span className="font-mono text-[11px] bg-slate-900 text-amber-300 p-2 rounded block break-all">
                  {selectedExec.planHash}
                </span>
              </div>
            </div>

            {/* Task outputs */}
            {selectedExec.taskResults && (
              <div>
                <h5 className="font-semibold text-slate-800 mb-2">Executed Steps</h5>
                <div className="space-y-2 max-h-48 overflow-y-auto">
                  {selectedExec.taskResults.map((t, idx) => (
                    <div key={idx} className="p-2.5 bg-slate-50 rounded-lg border border-slate-200 flex items-center justify-between">
                      <div>
                        <p className="font-semibold text-slate-800">{t.taskName || t.title || `Task #${idx + 1}`}</p>
                        <p className="text-[11px] font-mono text-slate-500">Tool: {t.toolUsed || t.tool}</p>
                      </div>
                      <Badge status={t.status || 'Completed'} />
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Final Markdown Report Preview */}
            {(selectedExec.finalReport?.markdownContent || selectedExec.reportMarkdown) && (
              <div>
                <h5 className="font-semibold text-slate-800 mb-1.5">Generated Report</h5>
                <div className="bg-slate-50 border border-slate-200 p-4 rounded-xl overflow-y-auto max-h-64">
                  <MarkdownRenderer
                    content={selectedExec.finalReport?.markdownContent || selectedExec.reportMarkdown}
                  />
                </div>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
};

export default HistoryPage;
