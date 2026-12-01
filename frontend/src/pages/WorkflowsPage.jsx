import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { 
  Plus, 
  Search, 
  Filter, 
  Trash2, 
  Pencil,
  FileText, 
  ChevronRight, 
  ChevronLeft,
  AlertTriangle 
} from 'lucide-react';
import { Card, CardBody } from '../components/common/Card';
import { Button } from '../components/common/Button';
import { Badge } from '../components/common/Badge';
import { EmptyState } from '../components/common/EmptyState';
import { Spinner } from '../components/common/Spinner';
import { Modal } from '../components/common/Modal';
import { EditWorkflowModal } from '../components/workflows/EditWorkflowModal';
import workflowService from '../services/workflowService';

export const WorkflowsPage = () => {
  const [workflows, setWorkflows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [totalCount, setTotalCount] = useState(0);

  // Delete & Edit modal state
  const [deletingId, setDeletingId] = useState(null);
  const [deleteLoading, setDeleteLoading] = useState(false);
  const [editingWorkflow, setEditingWorkflow] = useState(null);

  const fetchWorkflows = async () => {
    try {
      setLoading(true);
      const data = await workflowService.getWorkflows({
        page,
        limit: 10,
        search,
        status: statusFilter
      });
      setWorkflows(data.workflows || []);
      setTotalPages(data.pagination?.totalPages || 1);
      setTotalCount(data.pagination?.total ?? data.pagination?.totalCount ?? 0);
    } catch (err) {
      console.error('Failed to fetch workflows:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchWorkflows();
  }, [page, statusFilter]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    setPage(1);
    fetchWorkflows();
  };

  const handleDelete = async () => {
    if (!deletingId) return;
    try {
      setDeleteLoading(true);
      await workflowService.deleteWorkflow(deletingId);
      setDeletingId(null);
      fetchWorkflows();
    } catch (err) {
      console.error('Failed to delete workflow:', err);
    } finally {
      setDeleteLoading(false);
    }
  };

  const handleUpdate = async (workflowId, payload) => {
    await workflowService.updateWorkflow(workflowId, payload);
    await fetchWorkflows();
  };

  return (
    <div className="space-y-6">
      {/* Top Header & Actions */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight">Workflows</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Manage your AI automation pipelines ({totalCount} total)
          </p>
        </div>
        <Link to="/workflows/new">
          <Button icon={Plus}>New Workflow</Button>
        </Link>
      </div>

      {/* Filters & Search */}
      <Card className="p-4">
        <form onSubmit={handleSearchSubmit} className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search workflows by name or description..."
              className="w-full pl-9 pr-4 py-2 text-xs rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-brand-primary"
            />
          </div>

          <div className="flex items-center gap-2">
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="text-xs rounded-lg border border-slate-300 px-3 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-brand-primary"
            >
              <option value="">All Statuses</option>
              <option value="Pending">Pending</option>
              <option value="Planning">Planning</option>
              <option value="Awaiting Approval">Awaiting Approval</option>
              <option value="Approved">Approved</option>
              <option value="Running">Running</option>
              <option value="Completed">Completed</option>
              <option value="Failed">Failed</option>
            </select>

            <Button type="submit" size="sm" variant="secondary">
              Filter
            </Button>
          </div>
        </form>
      </Card>

      {/* Workflows Table */}
      {loading ? (
        <div className="py-20 flex justify-center">
          <Spinner size="lg" />
        </div>
      ) : workflows.length === 0 ? (
        <EmptyState
          title="No workflows found"
          description="Create your first workflow or adjust your search filter."
          actionLabel="Create Workflow"
          onAction={() => window.location.href = '/workflows/new'}
        />
      ) : (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-brand-border text-slate-500 uppercase tracking-wider font-semibold">
                <tr>
                  <th className="py-3 px-5">Name & Description</th>
                  <th className="py-3 px-4">Dataset</th>
                  <th className="py-3 px-4">Plan Ver.</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4">Updated</th>
                  <th className="py-3 px-5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {workflows.map((wf) => (
                  <tr key={wf._id} className="hover:bg-slate-50/70 transition-colors">
                    <td className="py-4 px-5">
                      <Link
                        to={`/workflows/${wf._id}`}
                        className="font-semibold text-slate-900 hover:text-brand-primary transition-colors block text-sm"
                      >
                        {wf.name}
                      </Link>
                      {wf.description && (
                        <p className="text-slate-500 text-[11px] mt-0.5 line-clamp-1">
                          {wf.description}
                        </p>
                      )}
                    </td>
                    <td className="py-4 px-4 text-slate-600">
                      {(wf.uploadedFile?.originalName || wf.dataset?.originalName) ? (
                        <div className="flex items-center gap-1.5 font-mono text-[11px]">
                          <FileText className="h-3.5 w-3.5 text-slate-400" />
                          <span>{wf.uploadedFile?.originalName || wf.dataset?.originalName}</span>
                        </div>
                      ) : (
                        <span className="text-slate-400 italic">No dataset</span>
                      )}
                    </td>
                    <td className="py-4 px-4 font-mono font-medium text-slate-600">
                      {(wf.currentPlan?.version ?? wf.currentPlan?.planVersion) ? `v${wf.currentPlan?.version ?? wf.currentPlan?.planVersion}` : '—'}
                    </td>
                    <td className="py-4 px-4">
                      <Badge status={wf.status} />
                    </td>
                    <td className="py-4 px-4 text-slate-500">
                      {new Date(wf.updatedAt || wf.createdAt).toLocaleDateString()}
                    </td>
                    <td className="py-4 px-5 text-right space-x-1.5 whitespace-nowrap">
                      <Link
                        to={`/workflows/${wf._id}`}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium transition-colors"
                      >
                        <span>Open</span>
                        <ChevronRight className="h-3 w-3" />
                      </Link>
                      <button
                        onClick={() => setEditingWorkflow(wf)}
                        disabled={wf.status === 'Running'}
                        className="p-1 text-slate-400 hover:text-indigo-600 hover:bg-indigo-50 rounded transition-colors disabled:opacity-40"
                        title="Edit workflow"
                      >
                        <Pencil className="h-4 w-4" />
                      </button>
                      <button
                        onClick={() => setDeletingId(wf._id)}
                        className="p-1 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded transition-colors"
                        title="Delete workflow"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination Bar */}
          {totalPages > 1 && (
            <div className="p-4 border-t border-brand-border flex items-center justify-between text-xs text-slate-600">
              <span>
                Page {page} of {totalPages}
              </span>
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

      {/* Edit Workflow Modal */}
      <EditWorkflowModal
        isOpen={!!editingWorkflow}
        onClose={() => setEditingWorkflow(null)}
        workflow={editingWorkflow}
        onSave={handleUpdate}
      />

      {/* Delete Confirmation Modal */}
      <Modal
        isOpen={!!deletingId}
        onClose={() => setDeletingId(null)}
        title="Delete Workflow"
        subtitle="Permanent action"
        footer={
          <>
            <Button variant="secondary" onClick={() => setDeletingId(null)}>
              Cancel
            </Button>
            <Button variant="danger" loading={deleteLoading} onClick={handleDelete}>
              Delete Permanently
            </Button>
          </>
        }
      >
        <div className="flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 text-rose-500 shrink-0 mt-0.5" />
          <p className="text-xs text-slate-600 leading-relaxed">
            Are you sure you want to delete this workflow and all associated plan versions, datasets, and execution traces? This operation cannot be undone.
          </p>
        </div>
      </Modal>
    </div>
  );
};

export default WorkflowsPage;
