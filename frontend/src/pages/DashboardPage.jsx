import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { 
  Workflow, 
  ShieldCheck, 
  PlayCircle, 
  CheckCircle2, 
  AlertCircle,
  Plus,
  Sparkles,
  ArrowRight
} from 'lucide-react';
import { StatCard } from '../components/dashboard/StatCard';
import { ActivityChart } from '../components/dashboard/ActivityChart';
import { RecentWorkflowsTable } from '../components/dashboard/RecentWorkflowsTable';
import { Button } from '../components/common/Button';
import { Spinner } from '../components/common/Spinner';
import dashboardService from '../services/dashboardService';
import workflowService from '../services/workflowService';

export const DashboardPage = () => {
  const [stats, setStats] = useState(null);
  const [recentWorkflows, setRecentWorkflows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const fetchDashboardData = async () => {
      try {
        setLoading(true);
        const [statsRes, workflowsRes] = await Promise.allSettled([
          dashboardService.getStats(),
          workflowService.getWorkflows({ page: 1, limit: 50 })
        ]);

        const wfList = workflowsRes.status === 'fulfilled' ? (workflowsRes.value?.workflows || []) : [];
        setRecentWorkflows(wfList.slice(0, 5));

        const baseStats = statsRes.status === 'fulfilled' ? statsRes.value : {};
        const countByStatus = (status) => wfList.filter((w) => w.status === status).length;

        setStats({
          ...baseStats,
          pendingWorkflows: baseStats.pendingWorkflows ?? countByStatus('Pending'),
          awaitingApprovalWorkflows: baseStats.awaitingApprovalWorkflows ?? countByStatus('Awaiting Approval'),
          approvedWorkflows: baseStats.approvedWorkflows ?? countByStatus('Approved'),
          runningWorkflows: baseStats.runningWorkflows ?? countByStatus('Running'),
          completedWorkflows: baseStats.completedWorkflows ?? (baseStats.successfulExecutions ?? countByStatus('Completed')),
          failedWorkflows: baseStats.failedWorkflows ?? (baseStats.failedExecutions ?? countByStatus('Failed'))
        });
      } catch (err) {
        setError('Failed to load dashboard data.');
      } finally {
        setLoading(false);
      }
    };

    fetchDashboardData();
  }, []);

  if (loading) {
    return (
      <div className="py-24 flex items-center justify-center">
        <Spinner size="lg" />
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {/* Welcome Banner */}
      <div className="relative overflow-hidden rounded-2xl bg-gradient-to-r from-slate-900 via-indigo-950 to-slate-900 p-8 text-white shadow-xl border border-slate-800">
        <div className="relative z-10 max-w-2xl">
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 text-xs font-semibold mb-3">
            <Sparkles className="h-3.5 w-3.5" />
            <span>Intelligent Dual-Agent Pipeline</span>
          </div>
          <h2 className="text-2xl font-bold tracking-tight">
            Automate tabular data intelligence with verified mathematical precision.
          </h2>
          <p className="mt-2 text-sm text-slate-300 leading-relaxed">
            Upload your CSV dataset, generate a structured decomposition with Gemini 2.5 Flash, review cryptographic SHA-256 hashes, and execute deterministic Pandas operations safely.
          </p>
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <Link to="/workflows/new">
              <Button size="md" icon={Plus} className="shadow-lg shadow-indigo-600/30">
                Launch New Workflow
              </Button>
            </Link>
            <Link to="/workflows">
              <Button size="md" variant="secondary" className="bg-slate-800/80 text-white border-slate-700 hover:bg-slate-800">
                View All Workflows
              </Button>
            </Link>
          </div>
        </div>

        {/* Decorative corner visual */}
        <div className="absolute right-0 top-0 bottom-0 w-1/3 bg-radial from-indigo-500/10 to-transparent pointer-events-none hidden md:block" />
      </div>

      {/* KPI Cards Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Total Workflows"
          value={stats?.totalWorkflows ?? 0}
          subtitle="Configured pipelines"
          icon={Workflow}
          color="indigo"
        />
        <StatCard
          title="Awaiting Approval"
          value={stats?.awaitingApprovalWorkflows ?? 0}
          subtitle="Human review required"
          icon={ShieldCheck}
          color="amber"
        />
        <StatCard
          title="Running Pipelines"
          value={stats?.runningWorkflows ?? 0}
          subtitle="Active agent executions"
          icon={PlayCircle}
          color="purple"
        />
        <StatCard
          title="Completed Runs"
          value={stats?.completedWorkflows ?? 0}
          subtitle="Verified report outputs"
          icon={CheckCircle2}
          color="emerald"
        />
      </div>

      {/* Analytics & Pipeline Chart */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2">
          <ActivityChart stats={stats} />
        </div>
        <div className="lg:col-span-1 flex flex-col justify-between">
          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-xs space-y-4 h-full flex flex-col justify-between">
            <div>
              <h4 className="text-sm font-semibold text-slate-900">Governance & Safety</h4>
              <p className="text-xs text-slate-500 mt-1">
                AutoFlow AI enforces strict non-bypassable constraints on all workflows:
              </p>
              <ul className="mt-4 space-y-2.5 text-xs text-slate-600">
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" />
                  <span>Agent 1 decomposes tasks into canonical tools</span>
                </li>
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" />
                  <span>SHA-256 hash locked before Agent 2 is triggered</span>
                </li>
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" />
                  <span>Agent 2 executes deterministic Pandas math</span>
                </li>
                <li className="flex items-start gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" />
                  <span>Zero LLM hallucinations on raw numerical sums</span>
                </li>
              </ul>
            </div>
            <div className="pt-4 border-t border-slate-100">
              <Link to="/history" className="text-xs font-semibold text-indigo-600 hover:text-indigo-700 flex items-center justify-between">
                <span>Inspect full execution audit log</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </div>
        </div>
      </div>

      {/* Recent Workflows */}
      <RecentWorkflowsTable workflows={recentWorkflows} />
    </div>
  );
};

export default DashboardPage;
