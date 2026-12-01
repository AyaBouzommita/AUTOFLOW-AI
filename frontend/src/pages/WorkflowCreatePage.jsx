import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, Sparkles, Send, AlertCircle } from 'lucide-react';
import { Card, CardHeader, CardBody, CardFooter } from '../components/common/Card';
import { Button } from '../components/common/Button';
import { Input, TextArea } from '../components/common/Input';
import { CsvUploader } from '../components/workflows/CsvUploader';
import workflowService from '../services/workflowService';
import { extractApiError } from '../services/apiClient';

const EXAMPLE_PROMPTS = [
  'Calculate total values, averages, and category shares across groups, and detect outliers or anomalies.',
  'Inspect dataset quality, summarize numeric distributions, and rank top-performing segments.',
  'Analyze operational metrics by department or region, check missing values, and compile an executive report.'
];

export const WorkflowCreatePage = () => {
  const navigate = useNavigate();
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [prompt, setPrompt] = useState('');
  const [file, setFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!name.trim()) {
      setError('Please provide a workflow name.');
      return;
    }

    setError('');
    setLoading(true);

    try {
      const formData = new FormData();
      formData.append('name', name);
      if (description) formData.append('description', description);
      if (prompt) formData.append('originalPrompt', prompt);
      if (file) formData.append('file', file);

      const workflow = await workflowService.createWorkflow(formData);
      navigate(`/workflows/${workflow._id}`);
    } catch (err) {
      setError(extractApiError(err, 'Failed to create workflow.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      {/* Back button */}
      <button
        onClick={() => navigate('/workflows')}
        className="inline-flex items-center gap-1.5 text-xs text-slate-500 hover:text-slate-800 transition-colors"
      >
        <ArrowLeft className="h-4 w-4" />
        <span>Back to Workflows</span>
      </button>

      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-slate-900 tracking-tight">Create New Workflow</h2>
        <p className="text-xs text-slate-500 mt-1">
          Define your analytics objective and attach a CSV dataset for Agent 1 (Planner).
        </p>
      </div>

      <form onSubmit={handleSubmit}>
        <Card>
          <CardHeader
            title="Workflow Specification"
            subtitle="Parameters configured for LangGraph multi-agent execution"
          />

          <CardBody className="p-6 space-y-5">
            {error && (
              <div className="flex items-center gap-2 p-3 bg-red-50 border border-red-200 text-xs text-brand-error rounded-lg">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{error}</span>
              </div>
            )}

            {/* Workflow Name */}
            <div>
              <Input
                label="Workflow Name"
                id="name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Q4 Operations & Financial Dataset Audit"
                required
              />
            </div>

            {/* Workflow Description */}
            <div>
              <Input
                label="Description (Optional)"
                id="description"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Brief summary of the business intent"
              />
            </div>

            {/* User Prompt / Goal */}
            <div>
              <TextArea
                label="Analysis Goal / Objective"
                id="prompt"
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder="Describe what Agent 1 should plan (e.g. inspect columns, compute totals/averages by category, detect anomalies)..."
                rows={3}
                required
              />

              {/* Example Prompts Chips */}
              <div className="mt-2.5">
                <p className="text-[11px] font-semibold text-slate-500 mb-1.5 flex items-center gap-1">
                  <Sparkles className="h-3.5 w-3.5 text-indigo-500" />
                  <span>Suggested Analysis Goals:</span>
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {EXAMPLE_PROMPTS.map((p, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => setPrompt(p)}
                      className="text-left text-[11px] bg-slate-100 hover:bg-indigo-50 hover:text-indigo-700 text-slate-600 px-2.5 py-1 rounded-md border border-slate-200 hover:border-indigo-200 transition-colors"
                    >
                      {p}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* CSV Dataset Upload */}
            <div className="pt-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                Dataset (CSV)
              </label>
              <CsvUploader
                selectedFile={file}
                onFileSelected={(f) => setFile(f)}
              />
            </div>
          </CardBody>

          <CardFooter>
            <Button
              type="button"
              variant="secondary"
              onClick={() => navigate('/workflows')}
              disabled={loading}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              loading={loading}
              icon={Send}
            >
              Initialize Workflow
            </Button>
          </CardFooter>
        </Card>
      </form>
    </div>
  );
};

export default WorkflowCreatePage;
