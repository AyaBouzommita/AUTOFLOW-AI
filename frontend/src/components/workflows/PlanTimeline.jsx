import React, { useState } from 'react';
import { 
  Bot, 
  Hash, 
  Copy, 
  Check, 
  Layers, 
  ShieldCheck, 
  Calendar, 
  Wrench,
  CheckCircle2,
  Clock
} from 'lucide-react';
import { Card, CardHeader, CardBody } from '../common/Card';
import { Badge } from '../common/Badge';
import { Button } from '../common/Button';

export const PlanTimeline = ({ plan, workflowStatus }) => {
  const [copiedHash, setCopiedHash] = useState(false);
  const [copiedPlan, setCopiedPlan] = useState(false);

  if (!plan || !plan.tasks || plan.tasks.length === 0) {
    return (
      <Card>
        <CardBody className="text-center py-8 text-slate-500 text-sm">
          No structured execution plan generated yet. Trigger Agent 1 (Planner) to formulate tasks.
        </CardBody>
      </Card>
    );
  }

  const planVersion = plan.version ?? plan.planVersion ?? 1;
  const planHash = plan.hash ?? plan.planHash;

  const copyToClipboard = (text, setFlag) => {
    if (!text) return;
    navigator.clipboard.writeText(text);
    setFlag(true);
    setTimeout(() => setFlag(false), 2000);
  };

  return (
    <Card className="overflow-hidden">
      <CardHeader
        title="Agent 1 — Structured Execution Plan"
        subtitle="Formulated by Google Gemini 2.5 Flash via LangGraph orchestration"
        action={
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="secondary"
              onClick={() => copyToClipboard(JSON.stringify(plan, null, 2), setCopiedPlan)}
              icon={copiedPlan ? Check : Copy}
            >
              {copiedPlan ? 'Copied' : 'Copy Plan'}
            </Button>
            <Badge status={workflowStatus} />
          </div>
        }
      />

      {/* Plan Cryptographic Metadata Bar */}
      <div className="bg-slate-900 text-slate-200 px-6 py-3.5 flex flex-wrap items-center justify-between gap-4 text-xs font-mono border-y border-slate-800">
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-1.5">
            <Layers className="h-4 w-4 text-indigo-400" />
            <span className="text-slate-400 font-sans text-[11px]">Version:</span>
            <span className="text-white font-semibold">v{planVersion}</span>
          </div>
          <div className="flex items-center gap-1.5">
            <Calendar className="h-4 w-4 text-slate-400" />
            <span className="text-slate-400 font-sans text-[11px]">Tasks:</span>
            <span className="text-white font-semibold">{plan.tasks.length} total</span>
          </div>
        </div>

        {/* SHA-256 Plan Hash */}
        <div className="flex items-center gap-2 bg-slate-800/90 px-2.5 py-1 rounded-md border border-slate-700/80">
          <Hash className="h-3.5 w-3.5 text-amber-400" />
          <span className="text-[11px] text-slate-400 font-sans">SHA-256:</span>
          <span className="text-amber-300 font-mono text-[11px] truncate max-w-[200px]" title={planHash}>
            {planHash ? `${planHash.substring(0, 16)}...${planHash.substring(planHash.length - 8)}` : 'N/A'}
          </span>
          <button
            onClick={() => copyToClipboard(planHash, setCopiedHash)}
            className="text-slate-400 hover:text-white transition-colors p-1"
            title="Copy full cryptographic hash"
          >
            {copiedHash ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
          </button>
        </div>
      </div>

      {/* Tasks Timeline */}
      <CardBody className="p-6">
        <div className="space-y-4">
          {plan.tasks.map((task, index) => {
            const isLast = index === plan.tasks.length - 1;

            return (
              <div key={task.id || index} className="relative flex items-start gap-4">
                {/* Timeline connector line */}
                {!isLast && (
                  <span
                    className="absolute left-4 top-8 -bottom-4 w-0.5 bg-slate-200"
                    aria-hidden="true"
                  />
                )}

                {/* Step number badge */}
                <div className="relative z-10 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-indigo-50 border-2 border-brand-primary text-brand-primary font-bold text-xs shadow-xs">
                  {task.stepNumber || index + 1}
                </div>

                {/* Task Details Card */}
                <div className="flex-1 bg-slate-50/70 border border-slate-200/90 rounded-xl p-4 transition-all hover:border-slate-300 hover:bg-slate-50">
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                    <h4 className="text-sm font-semibold text-slate-900">
                      {task.name || task.title || `Task #${task.stepNumber || index + 1}`}
                    </h4>
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-md bg-white border border-slate-200 text-xs font-mono text-indigo-700 font-medium">
                      <Wrench className="h-3 w-3 text-indigo-500" />
                      {task.tool || 'pandas_tool'}
                    </span>
                  </div>

                  <p className="text-xs text-slate-600 leading-relaxed mb-3">
                    {task.description}
                  </p>

                  {/* Explicit Plan Parameters (Metrics, Group By, Derived Formulas) */}
                  {task.parameters && (
                    task.parameters.metrics?.length > 0 ||
                    task.parameters.group_by?.length > 0 ||
                    task.parameters.derived_metrics?.length > 0
                  ) && (
                    <div className="flex flex-wrap gap-1.5 mb-3">
                      {task.parameters.metrics?.length > 0 && (
                        <span className="text-[10px] font-mono bg-indigo-50 text-indigo-700 px-2 py-0.5 rounded border border-indigo-200">
                          Metrics: {task.parameters.metrics.join(', ')}
                        </span>
                      )}
                      {task.parameters.group_by?.length > 0 && (
                        <span className="text-[10px] font-mono bg-purple-50 text-purple-700 px-2 py-0.5 rounded border border-purple-200">
                          Group by: {task.parameters.group_by.join(', ')}
                        </span>
                      )}
                      {task.parameters.derived_metrics?.map((dm, dIdx) => (
                        <span
                          key={dIdx}
                          className="text-[10px] font-mono bg-emerald-50 text-emerald-700 px-2 py-0.5 rounded border border-emerald-200"
                        >
                          {dm.name}: {dm.numerator && dm.denominator ? `${dm.numerator} / ${dm.denominator}` : dm.operation}
                        </span>
                      ))}
                    </div>
                  )}

                  {/* Dependencies & Parameters metadata */}
                  <div className="flex flex-wrap items-center gap-3 pt-2 border-t border-slate-200/60 text-[11px] text-slate-500">
                    <div>
                      <span className="font-medium text-slate-700">Dependencies: </span>
                      {task.dependencies && task.dependencies.length > 0 ? (
                        <span className="font-mono text-indigo-600 font-medium">
                          {task.dependencies.join(', ')}
                        </span>
                      ) : (
                        <span className="text-slate-400">None (Root)</span>
                      )}
                    </div>

                    {(task.expected_output || task.expectedOutput) && (
                      <div className="ml-auto">
                        <span className="font-medium text-slate-700">Expected: </span>
                        <span className="text-slate-600">{task.expected_output || task.expectedOutput}</span>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </CardBody>
    </Card>
  );
};

export default PlanTimeline;
