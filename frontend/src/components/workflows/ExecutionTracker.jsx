import React, { useState } from 'react';
import { 
  Bot, 
  Cpu, 
  CheckCircle2, 
  XCircle, 
  Clock, 
  Download, 
  Copy, 
  Check, 
  FileText,
  TrendingUp,
  BarChart2,
  Table
} from 'lucide-react';
import { Card, CardHeader, CardBody } from '../common/Card';
import { Button } from '../common/Button';
import { Badge } from '../common/Badge';
import { MarkdownRenderer } from '../common/MarkdownRenderer';

export const ExecutionTracker = ({ execution, workflow }) => {
  const [copied, setCopied] = useState(false);
  const [copiedTraces, setCopiedTraces] = useState(false);

  if (!execution) {
    return (
      <Card>
        <CardBody className="text-center py-8 text-slate-500 text-sm">
          No execution in progress or completed yet. Approve the plan to run Agent 2.
        </CardBody>
      </Card>
    );
  }

  const execStatus = execution.executionStatus || execution.status;
  const markdownContent = execution.finalReport?.markdownContent || execution.reportMarkdown;
  const validationResults = execution.validationResults;

  const copyToClipboard = (text, setFlag) => {
    if (!text) return;
    navigator.clipboard.writeText(text);
    setFlag(true);
    setTimeout(() => setFlag(false), 2000);
  };

  const handleCopyReport = () => copyToClipboard(markdownContent, setCopied);

  const handleCopyTraces = () => {
    if (execution.taskResults?.length) {
      copyToClipboard(JSON.stringify(execution.taskResults, null, 2), setCopiedTraces);
    }
  };

  const handleDownloadReport = () => {
    if (!markdownContent) return;
    const blob = new Blob([markdownContent], { type: 'text/markdown;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', `${workflow?.name || 'autoflow'}_execution_report.md`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <div className="space-y-6">
      {/* Dual-Agent Status Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* Agent 1: Planner */}
        <Card className="border-indigo-100 bg-gradient-to-br from-white to-indigo-50/30">
          <CardBody className="p-5">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2.5">
                <div className="h-9 w-9 rounded-xl bg-indigo-600 text-white flex items-center justify-center shadow-xs">
                  <Bot className="h-5 w-5" />
                </div>
                <div>
                  <h4 className="text-sm font-bold text-slate-900">Agent 1: Planner</h4>
                  <p className="text-[11px] text-slate-500">Google Gemini 2.5 Flash</p>
                </div>
              </div>
              <Badge status="Completed" />
            </div>
            <p className="text-xs text-slate-600 mb-2">
              Structured workflow decomposed into atomic tool actions and canonicalized for SHA-256 verification.
            </p>
            <div className="text-[11px] text-indigo-700 bg-indigo-50 px-2.5 py-1 rounded font-mono font-medium">
              Plan Hash: {execution.planHash ? `${execution.planHash.substring(0, 16)}...` : 'Verified'}
            </div>
          </CardBody>
        </Card>

        {/* Agent 2: Execution & Validation */}
        <Card className="border-purple-100 bg-gradient-to-br from-white to-purple-50/30">
          <CardBody className="p-5">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2.5">
                <div className="h-9 w-9 rounded-xl bg-purple-600 text-white flex items-center justify-center shadow-xs">
                  <Cpu className="h-5 w-5" />
                </div>
                <div>
                  <h4 className="text-sm font-bold text-slate-900">Agent 2: Executor</h4>
                  <p className="text-[11px] text-slate-500">Deterministic Python / Pandas</p>
                </div>
              </div>
              <Badge status={execStatus} />
            </div>
            <p className="text-xs text-slate-600 mb-2">
              Mathematical formulas calculated deterministically with Pandas tools; output verified and cross-checked.
            </p>
            <div className="text-[11px] text-purple-700 bg-purple-50 px-2.5 py-1 rounded font-mono font-medium">
              Duration: {execution.durationMs ? `${(execution.durationMs / 1000).toFixed(2)}s` : 'Processing...'}
            </div>
          </CardBody>
        </Card>
      </div>

      {/* Compatibility / Execution Error Banner */}
      {execution.errorDetails?.message && (
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-start gap-2.5">
          <XCircle className="h-4 w-4 text-rose-600 shrink-0 mt-0.5" />
          <div>
            <p className="font-semibold">Execution Stopped ({execution.errorDetails.code || 'ERROR'})</p>
            <p className="mt-0.5 text-rose-700">{execution.errorDetails.message}</p>
          </div>
        </div>
      )}

      {/* Deterministic Validation Checks */}
      {validationResults?.checksPerformed?.length > 0 && (
        <Card>
          <CardHeader
            title="Deterministic Validation Checks"
            subtitle="Automated consistency, aggregation reconciliation, and division-by-zero checks"
            action={<Badge status={validationResults.isValid ? 'Completed' : 'Failed'} />}
          />
          <CardBody className="p-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              {validationResults.checksPerformed.map((chk, i) => (
                <div key={i} className="flex items-start gap-2 p-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs">
                  {chk.passed ? (
                    <CheckCircle2 className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" />
                  ) : (
                    <XCircle className="h-4 w-4 text-rose-500 shrink-0 mt-0.5" />
                  )}
                  <div>
                    <p className="font-mono font-semibold text-slate-800">{chk.checkName}</p>
                    <p className="text-[11px] text-slate-500 mt-0.5">{chk.details}</p>
                  </div>
                </div>
              ))}
            </div>
          </CardBody>
        </Card>
      )}

      {/* Execution Task Steps */}
      {execution.taskResults && execution.taskResults.length > 0 && (
        <Card>
          <CardHeader
            title="Task Execution Traces"
            subtitle="Step-by-step tool results and calculated outputs"
            action={
              <Button size="sm" variant="secondary" onClick={handleCopyTraces} icon={copiedTraces ? Check : Copy}>
                {copiedTraces ? 'Copied' : 'Copy Traces'}
              </Button>
            }
          />
          <CardBody className="p-0">
            <div className="divide-y divide-slate-200">
              {execution.taskResults.map((result, idx) => {
                const isSuccess = result.status === 'success' || result.status === 'Completed';
                const isFailed = result.status === 'failed' || result.status === 'Failed';
                const outputPayload = result.outputData ?? result.outputSummary;

                return (
                  <div key={idx} className="p-4.5 hover:bg-slate-50/70 transition-colors flex items-start justify-between gap-4">
                    <div className="flex items-start gap-3 min-w-0 flex-1">
                      <div className="mt-0.5 shrink-0">
                        {isSuccess ? (
                          <CheckCircle2 className="h-5 w-5 text-emerald-500" />
                        ) : isFailed ? (
                          <XCircle className="h-5 w-5 text-rose-500" />
                        ) : (
                          <Clock className="h-5 w-5 text-amber-500" />
                        )}
                      </div>
                      <div className="min-w-0 flex-1">
                        <h5 className="text-sm font-semibold text-slate-800">
                          {result.taskName || result.title || `Task #${idx + 1}`}
                        </h5>
                        <span className="text-[11px] font-mono text-slate-500 block mb-1">
                          Tool: {result.toolUsed || result.tool || 'pandas_calculation'}
                          {result.durationMs ? ` • ${result.durationMs}ms` : ''}
                        </span>
                        {outputPayload && (
                          <pre className="text-[11px] text-slate-700 bg-slate-100/80 p-2.5 rounded-lg mt-1 font-mono overflow-x-auto max-h-40 whitespace-pre-wrap">
                            {typeof outputPayload === 'object'
                              ? JSON.stringify(outputPayload, null, 2)
                              : outputPayload}
                          </pre>
                        )}
                      </div>
                    </div>
                    <Badge status={result.status || 'Completed'} />
                  </div>
                );
              })}
            </div>
          </CardBody>
        </Card>
      )}

      {/* Verified Final Report */}
      {markdownContent && (
        <Card>
          <CardHeader
            title="Verified Execution Report"
            subtitle="Deterministic analytics summary synthesized for stakeholders"
            action={
              <div className="flex items-center gap-2">
                <Button size="sm" variant="secondary" onClick={handleCopyReport} icon={copied ? Check : Copy}>
                  {copied ? 'Copied' : 'Copy'}
                </Button>
                <Button size="sm" variant="secondary" onClick={handleDownloadReport} icon={Download}>
                  Export .MD
                </Button>
              </div>
            }
          />
          <CardBody className="p-6">
            <div className="bg-slate-50/80 rounded-xl p-5 border border-slate-200">
              <MarkdownRenderer content={markdownContent} />
            </div>
          </CardBody>
        </Card>
      )}
    </div>
  );
};

export default ExecutionTracker;
