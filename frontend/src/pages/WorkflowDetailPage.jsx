import React, { useEffect, useState, useCallback } from 'react';
import { useParams, Link, useNavigate } from 'react-router-dom';
import { 
  ArrowLeft, 
  Bot, 
  ShieldCheck, 
  Play, 
  RefreshCw, 
  FileText, 
  AlertCircle,
  Clock,
  CheckCircle2,
  Lock,
  Eye,
  Download,
  Pencil,
  Trash2,
  AlertTriangle
} from 'lucide-react';
import { Card, CardHeader, CardBody } from '../components/common/Card';
import { Button } from '../components/common/Button';
import { Badge } from '../components/common/Badge';
import { Spinner } from '../components/common/Spinner';
import { Modal } from '../components/common/Modal';
import { PlanTimeline } from '../components/workflows/PlanTimeline';
import { ApprovalModal } from '../components/workflows/ApprovalModal';
import { ExecutionTracker } from '../components/workflows/ExecutionTracker';
import { CsvPreviewModal } from '../components/workflows/CsvPreviewModal';
import { EditWorkflowModal } from '../components/workflows/EditWorkflowModal';
import workflowService from '../services/workflowService';
import { extractApiError } from '../services/apiClient';

export const WorkflowDetailPage = () => {
  const { id } = useParams();
  const navigate = useNavigate();

  const [workflow, setWorkflow] = useState(null);
  const [latestExecution, setLatestExecution] = useState(null);
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [isApprovalOpen, setIsApprovalOpen] = useState(false);
  const [isCsvModalOpen, setIsCsvModalOpen] = useState(false);
  const [csvPreviewData, setCsvPreviewData] = useState(null);
  const [csvLoading, setCsvLoading] = useState(false);
  const [csvError, setCsvError] = useState('');
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [isDeleteOpen, setIsDeleteOpen] = useState(false);
  const [deleteLoading, setDeleteLoading] = useState(false);
  const [error, setError] = useState('');

  const fetchWorkflowDetails = useCallback(async () => {
    try {
      const wf = await workflowService.getWorkflowById(id);
      setWorkflow(wf);

      // If workflow has a latest execution, fetch it (also support legacy executions array)
      const execId = wf.latestExecutionId || (wf.executions && wf.executions.length > 0
        ? (typeof wf.executions[wf.executions.length - 1] === 'object'
            ? wf.executions[wf.executions.length - 1]._id
            : wf.executions[wf.executions.length - 1])
        : null);

      if (execId) {
        try {
          const exec = await workflowService.getExecutionById(execId);
          setLatestExecution(exec);
        } catch (e) {
          console.warn('Could not fetch execution details');
        }
      } else {
        setLatestExecution(null);
      }
    } catch (err) {
      setError(extractApiError(err, 'Failed to load workflow.'));
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    fetchWorkflowDetails();
  }, [fetchWorkflowDetails]);

  // Polling when workflow is Planning or Running
  useEffect(() => {
    if (!workflow) return;
    const shouldPoll = workflow.status === 'Planning' || workflow.status === 'Running';
    if (!shouldPoll) return;

    const interval = setInterval(() => {
      fetchWorkflowDetails();
    }, 3000);

    return () => clearInterval(interval);
  }, [workflow?.status, fetchWorkflowDetails]);

  const handleGeneratePlan = async () => {
    setActionLoading(true);
    setError('');
    try {
      await workflowService.generatePlan(id, { force: Boolean(workflow?.currentPlan) });
      await fetchWorkflowDetails();
    } catch (err) {
      setError(extractApiError(err, 'Agent 1 failed to generate plan.'));
    } finally {
      setActionLoading(false);
    }
  };

  const handleApprovePlan = async ({ planVersion, planHash }) => {
    await workflowService.approvePlan(id, { planVersion, planHash });
    await fetchWorkflowDetails();
  };

  const handleExecute = async () => {
    setActionLoading(true);
    setError('');
    try {
      await workflowService.executeWorkflow(id);
      await fetchWorkflowDetails();
    } catch (err) {
      setError(extractApiError(err, 'Agent 2 execution failed.'));
    } finally {
      setActionLoading(false);
    }
  };

  const handleOpenCsvPreview = async () => {
    setIsCsvModalOpen(true);
    setCsvError('');
    if (csvPreviewData) return;
    setCsvLoading(true);
    try {
      const data = await workflowService.getWorkflowDataset(id);
      setCsvPreviewData(data);
    } catch (err) {
      setCsvError(extractApiError(err, 'Failed to load CSV preview.'));
    } finally {
      setCsvLoading(false);
    }
  };

  const handleDownloadCsv = async () => {
    try {
      const fileName = workflow?.uploadedFile?.originalName || 'dataset.csv';
      await workflowService.downloadWorkflowDataset(id, fileName);
    } catch (err) {
      setError(extractApiError(err, 'Failed to download CSV file.'));
    }
  };

  const handleUpdateWorkflow = async (workflowId, payload) => {
    await workflowService.updateWorkflow(workflowId, payload);
    setCsvPreviewData(null);
    await fetchWorkflowDetails();
  };

  const handleDeleteWorkflow = async () => {
    setDeleteLoading(true);
    try {
      await workflowService.deleteWorkflow(id);
      navigate('/workflows');
    } catch (err) {
      setError(extractApiError(err, 'Failed to delete workflow.'));
      setIsDeleteOpen(false);
    } finally {
      setDeleteLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="py-24 flex justify-center">
        <Spinner size="lg" />
      </div>
    );
  }

  if (!workflow) {
    return (
      <div className="text-center py-16">
        <p className="text-sm text-slate-500">Workflow not found.</p>
        <Link to="/workflows" className="mt-4 inline-block text-xs font-semibold text-brand-primary">
          Back to Workflows
        </Link>
      </div>
    );
  }

  const currentPlan = workflow.currentPlan;
  const isAwaitingApproval = workflow.status === 'Awaiting Approval';
  const isApproved = workflow.status === 'Approved';
  const isRunning = workflow.status === 'Running';

  return (
    <div className="space-y-6">
      {/* Navigation & Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <button
            onClick={() => navigate('/workflows')}
            className="inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-800 transition-colors mb-2"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            <span>All Workflows</span>
          </button>
          <div className="flex items-center gap-3">
            <h2 className="text-xl font-bold text-slate-900 tracking-tight">{workflow.name}</h2>
            <Badge status={workflow.status} />
          </div>
          {workflow.description && (
            <p className="text-xs text-slate-500 mt-1">{workflow.description}</p>
          )}
        </div>

        {/* Action Buttons Bar */}
        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            variant="secondary"
            onClick={fetchWorkflowDetails}
            icon={RefreshCw}
            title="Refresh state"
          >
            Refresh
          </Button>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => setIsEditOpen(true)}
            disabled={isRunning || actionLoading}
            icon={Pencil}
            title="Edit workflow"
          >
            Edit
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => setIsDeleteOpen(true)}
            disabled={isRunning || actionLoading}
            icon={Trash2}
            className="text-rose-600 hover:bg-rose-50 hover:text-rose-700"
            title="Delete workflow"
          >
            Delete
          </Button>

          {/* Trigger Agent 1 (Planner) */}
          {(!currentPlan || workflow.status === 'Pending' || workflow.status === 'Awaiting Approval' || workflow.status === 'Failed') && (
            <Button
              size="sm"
              variant={workflow.status === 'Pending' || workflow.status === 'Failed' ? 'primary' : 'secondary'}
              onClick={handleGeneratePlan}
              loading={actionLoading}
              disabled={isRunning || actionLoading}
              icon={Bot}
            >
              {currentPlan ? 'Regenerate Plan (Agent 1)' : 'Formulate Plan (Agent 1)'}
            </Button>
          )}

          {/* Review & Authorize Button (HITL Gate) */}
          {isAwaitingApproval && (
            <Button
              size="sm"
              variant="primary"
              onClick={() => setIsApprovalOpen(true)}
              disabled={isRunning || actionLoading}
              icon={ShieldCheck}
              className="bg-amber-600 hover:bg-amber-700 focus:ring-amber-500 shadow-amber-500/20"
            >
              Review & Authorize (HITL)
            </Button>
          )}

          {/* Trigger Agent 2 (Execution) */}
          {isApproved && (
            <Button
              size="sm"
              variant="primary"
              onClick={handleExecute}
              loading={actionLoading}
              disabled={isRunning || actionLoading}
              icon={Play}
              className="bg-emerald-600 hover:bg-emerald-700 focus:ring-emerald-500"
            >
              Execute Workflow (Agent 2)
            </Button>
          )}
        </div>
      </div>

      {/* Global Error Banner */}
      {error && (
        <div className="flex items-center gap-2 p-3.5 bg-red-50 border border-red-200 text-xs text-brand-error rounded-xl">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Dataset & Objective Banner */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card className="p-4 md:col-span-2">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-1">
            Analysis Goal / Prompt
          </span>
          <p className="text-xs text-slate-800 leading-relaxed font-medium">
            {workflow.originalPrompt || workflow.prompt || 'No explicit goal specified.'}
          </p>
        </Card>

        <Card className="p-4">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block mb-1">
            Attached Dataset
          </span>
          {(workflow.uploadedFile?.originalName || workflow.dataset?.originalName) ? (
            <div className="space-y-3 mt-1">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-emerald-600 shrink-0" />
                <div className="truncate">
                  <p className="text-xs font-semibold text-slate-800 truncate">
                    {workflow.uploadedFile?.originalName || workflow.dataset?.originalName}
                  </p>
                  <p className="text-[10px] text-slate-500">
                    {(((workflow.uploadedFile?.size ?? workflow.dataset?.size) || 0) / 1024).toFixed(1)} KB •{' '}
                    {workflow.uploadedFile?.rowCount ? `${workflow.uploadedFile.rowCount} rows • ` : ''}
                    Verified CSV
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <Button size="sm" variant="secondary" onClick={handleOpenCsvPreview} icon={Eye}>
                  View CSV
                </Button>
                <Button size="sm" variant="ghost" onClick={handleDownloadCsv} icon={Download}>
                  Download
                </Button>
              </div>
            </div>
          ) : (
            <p className="text-xs text-slate-400 italic mt-1">No dataset uploaded</p>
          )}
        </Card>
      </div>

      {/* Plan Timeline (Agent 1) */}
      <PlanTimeline
        plan={currentPlan}
        workflowStatus={workflow.status}
      />

      {/* Execution Tracker (Agent 2) */}
      <ExecutionTracker
        execution={latestExecution}
        workflow={workflow}
      />

      {/* Approval Modal */}
      <ApprovalModal
        isOpen={isApprovalOpen}
        onClose={() => setIsApprovalOpen(false)}
        onConfirm={handleApprovePlan}
        workflow={workflow}
        plan={currentPlan}
      />

      {/* CSV Preview Modal */}
      <CsvPreviewModal
        isOpen={isCsvModalOpen}
        onClose={() => setIsCsvModalOpen(false)}
        dataset={csvPreviewData}
        loading={csvLoading}
        error={csvError}
        onDownload={handleDownloadCsv}
      />

      {/* Edit Workflow Modal */}
      <EditWorkflowModal
        isOpen={isEditOpen}
        onClose={() => setIsEditOpen(false)}
        workflow={workflow}
        onSave={handleUpdateWorkflow}
      />

      {/* Delete Confirmation Modal */}
      <Modal
        isOpen={isDeleteOpen}
        onClose={() => setIsDeleteOpen(false)}
        title="Delete Workflow"
        subtitle="Permanent action"
        footer={
          <>
            <Button variant="secondary" onClick={() => setIsDeleteOpen(false)} disabled={deleteLoading}>
              Cancel
            </Button>
            <Button variant="danger" loading={deleteLoading} onClick={handleDeleteWorkflow}>
              Delete Permanently
            </Button>
          </>
        }
      >
        <div className="flex items-start gap-3">
          <AlertTriangle className="h-5 w-5 text-rose-500 shrink-0 mt-0.5" />
          <p className="text-xs text-slate-600 leading-relaxed">
            Are you sure you want to delete <span className="font-semibold text-slate-800">{workflow.name}</span> and all associated plan versions, datasets, and execution traces? This operation cannot be undone.
          </p>
        </div>
      </Modal>
    </div>
  );
};

export default WorkflowDetailPage;
