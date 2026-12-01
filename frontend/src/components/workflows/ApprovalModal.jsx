import React, { useState } from 'react';
import { ShieldAlert, ShieldCheck, Hash, Layers, CheckCircle2, AlertTriangle } from 'lucide-react';
import { Modal } from '../common/Modal';
import { Button } from '../common/Button';
import { extractApiError } from '../../services/apiClient';

export const ApprovalModal = ({ isOpen, onClose, onConfirm, workflow, plan }) => {
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  if (!plan) return null;

  const planVersion = plan.version ?? plan.planVersion;
  const planHash = plan.hash ?? plan.planHash;

  const handleApprove = async () => {
    setSubmitting(true);
    setError('');
    try {
      await onConfirm({
        planVersion,
        planHash
      });
      onClose();
    } catch (err) {
      setError(extractApiError(err, 'Failed to approve workflow'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Human-in-the-Loop Approval Barrier"
      subtitle="Strict authorization gate prior to Agent 2 execution"
      maxWidth="max-w-xl"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={submitting}>
            Cancel
          </Button>
          <Button
            variant="primary"
            onClick={handleApprove}
            loading={submitting}
            icon={ShieldCheck}
            className="bg-emerald-600 hover:bg-emerald-700 focus:ring-emerald-500"
          >
            Authorize & Lock Plan
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {/* Security Alert Header */}
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 flex items-start gap-3">
          <ShieldAlert className="h-5 w-5 text-amber-600 shrink-0 mt-0.5" />
          <div className="text-xs text-amber-900 leading-relaxed">
            <p className="font-semibold mb-1">Cryptographic Plan Verification Required</p>
            You are explicitly authorizing Agent 2 (Execution & Validation) to execute deterministic Python / Pandas calculations based on this exact plan version and SHA-256 hash. Any subsequent plan change will revoke this approval.
          </div>
        </div>

        {/* Verification Summary Card */}
        <div className="bg-slate-50 rounded-xl border border-slate-200 p-4 space-y-3">
          <div className="flex items-center justify-between text-xs pb-2 border-b border-slate-200">
            <span className="text-slate-500">Workflow Target:</span>
            <span className="font-semibold text-slate-800">{workflow?.name || 'Workflow'}</span>
          </div>

          <div className="flex items-center justify-between text-xs pb-2 border-b border-slate-200">
            <span className="text-slate-500">Plan Version:</span>
            <span className="inline-flex items-center gap-1 font-mono font-bold text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded">
              <Layers className="h-3 w-3" /> v{planVersion}
            </span>
          </div>

          <div className="flex items-center justify-between text-xs pb-2 border-b border-slate-200">
            <span className="text-slate-500">Tasks to Execute:</span>
            <span className="font-semibold text-slate-800">{plan.tasks?.length || 0} tasks</span>
          </div>

          {/* Cryptographic SHA-256 Hash Display */}
          <div className="text-xs pt-1">
            <span className="text-slate-500 block mb-1">SHA-256 Cryptographic Hash:</span>
            <div className="font-mono text-[11px] bg-slate-900 text-amber-300 p-2.5 rounded-lg break-all border border-slate-800">
              {planHash}
            </div>
          </div>
        </div>

        {/* Error notification if approval failed */}
        {error && (
          <div className="p-3 bg-red-50 border border-red-200 text-xs text-brand-error rounded-lg flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}
      </div>
    </Modal>
  );
};

export default ApprovalModal;
