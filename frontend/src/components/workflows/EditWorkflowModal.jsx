import React, { useEffect, useState } from 'react';
import { AlertCircle, Save, FileText } from 'lucide-react';
import { Modal } from '../common/Modal';
import { Button } from '../common/Button';
import { Input, TextArea } from '../common/Input';
import { CsvUploader } from './CsvUploader';
import { extractApiError } from '../../services/apiClient';

export const EditWorkflowModal = ({ isOpen, onClose, workflow, onSave }) => {
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [originalPrompt, setOriginalPrompt] = useState('');
  const [replacementFile, setReplacementFile] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (workflow && isOpen) {
      setName(workflow.name || '');
      setDescription(workflow.description || '');
      setOriginalPrompt(workflow.originalPrompt || workflow.prompt || '');
      setReplacementFile(null);
      setError('');
    }
  }, [workflow, isOpen]);

  if (!workflow) return null;

  const currentFileName = workflow.uploadedFile?.originalName || workflow.dataset?.originalName;

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!name.trim()) {
      setError('Workflow name cannot be empty.');
      return;
    }
    if (originalPrompt.trim().length < 5) {
      setError('Analysis goal must be at least 5 characters long.');
      return;
    }

    setSaving(true);
    setError('');
    try {
      const formData = new FormData();
      formData.append('name', name.trim());
      formData.append('description', description.trim());
      formData.append('originalPrompt', originalPrompt.trim());
      if (replacementFile) {
        formData.append('file', replacementFile);
      }

      await onSave(workflow._id, formData);
      onClose();
    } catch (err) {
      setError(extractApiError(err, 'Failed to update workflow.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Edit Workflow"
      subtitle="Update workflow details, prompt, or replace the imported CSV dataset"
      maxWidth="max-w-xl"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="edit-workflow-form"
            variant="primary"
            loading={saving}
            icon={Save}
          >
            Save Changes
          </Button>
        </>
      }
    >
      <form id="edit-workflow-form" onSubmit={handleSubmit} className="space-y-4">
        {error && (
          <div className="flex items-center gap-2 p-3 bg-red-50 border border-red-200 text-xs text-brand-error rounded-lg">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <Input
          label="Workflow Name"
          id="edit-wf-name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
        />

        <Input
          label="Description"
          id="edit-wf-desc"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Optional description"
        />

        <div>
          <TextArea
            label="Analysis Goal / Prompt"
            id="edit-wf-prompt"
            rows={3}
            value={originalPrompt}
            onChange={(e) => setOriginalPrompt(e.target.value)}
            required
          />
          {workflow.approvedPlan && (
            <p className="mt-1 text-[11px] text-amber-700">
              Note: modifying the prompt resets prior human approval for safety.
            </p>
          )}
        </div>

        <div className="pt-1 space-y-2">
          <div className="flex items-center justify-between">
            <label className="block text-xs font-semibold text-slate-700">
              Replace CSV Dataset (Optional)
            </label>
            {currentFileName && (
              <span className="inline-flex items-center gap-1 text-[11px] text-slate-500 font-mono">
                <FileText className="h-3 w-3 text-emerald-600" />
                Current: {currentFileName}
              </span>
            )}
          </div>
          <CsvUploader
            selectedFile={replacementFile}
            onFileSelected={(f) => setReplacementFile(f)}
          />
          {replacementFile && (
            <p className="text-[11px] text-amber-700">
              Replacing the CSV resets the current plan so Agent 1 can plan accurately for the new dataset.
            </p>
          )}
        </div>
      </form>
    </Modal>
  );
};

export default EditWorkflowModal;
