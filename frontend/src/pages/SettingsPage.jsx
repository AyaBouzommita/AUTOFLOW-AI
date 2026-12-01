import React, { useState } from 'react';
import { 
  Settings, 
  User, 
  Database, 
  Cpu, 
  ShieldCheck, 
  Copy, 
  Check, 
  HardDrive,
  Network
} from 'lucide-react';
import { Card, CardHeader, CardBody } from '../components/common/Card';
import { Button } from '../components/common/Button';
import { useAuth } from '../context/AuthContext';

export const SettingsPage = () => {
  const { user } = useAuth();
  const [copiedToken, setCopiedToken] = useState(false);

  const token = localStorage.getItem('autoflow_token') || 'No active session token';

  const handleCopyToken = () => {
    navigator.clipboard.writeText(token);
    setCopiedToken(true);
    setTimeout(() => setCopiedToken(false), 2000);
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      {/* Header */}
      <div>
        <h2 className="text-xl font-bold text-slate-900 tracking-tight">System & Account Settings</h2>
        <p className="text-xs text-slate-500 mt-0.5">
          Overview of user identity and multi-agent service integrations
        </p>
      </div>

      {/* User Profile Card */}
      <Card>
        <CardHeader
          title="User Profile"
          subtitle="Identity authenticated via JWT & bcrypt"
        />
        <CardBody className="p-6 space-y-4">
          <div className="flex items-center gap-4">
            <div className="h-14 w-14 rounded-2xl bg-indigo-600 text-white flex items-center justify-center font-bold text-xl shadow-md shadow-indigo-500/20">
              {user?.name ? user.name.charAt(0).toUpperCase() : 'U'}
            </div>
            <div>
              <h3 className="text-base font-semibold text-slate-900">{user?.name || 'Analyst'}</h3>
              <p className="text-xs text-slate-500">{user?.email || 'user@example.com'}</p>
              <span className="inline-flex items-center gap-1 mt-1 text-[11px] text-emerald-600 font-medium">
                <ShieldCheck className="h-3.5 w-3.5" /> Authenticated User
              </span>
            </div>
          </div>
        </CardBody>
      </Card>

      {/* Multi-Agent Architecture Configuration */}
      <Card>
        <CardHeader
          title="Multi-Agent Infrastructure"
          subtitle="Strictly verified production parameters"
        />
        <CardBody className="p-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
            {/* Agent 1 Configuration */}
            <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
              <div className="flex items-center gap-2 text-indigo-700 font-semibold">
                <Cpu className="h-4 w-4" />
                <span>Agent 1: Planner Agent</span>
              </div>
              <p className="text-slate-600 leading-relaxed text-[11px]">
                Orchestrated via LangGraph. Uses Google Gemini 2.5 Flash for structured decomposition and canonical task formatting.
              </p>
              <div className="pt-2 text-[10px] font-mono text-slate-500 space-y-1">
                <div>Model: <span className="text-slate-800 font-semibold">gemini-2.5-flash</span></div>
                <div>Temperature: <span className="text-slate-800 font-semibold">0.1</span></div>
                <div>Hash Verification: <span className="text-emerald-600 font-semibold">SHA-256</span></div>
              </div>
            </div>

            {/* Agent 2 Configuration */}
            <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
              <div className="flex items-center gap-2 text-purple-700 font-semibold">
                <HardDrive className="h-4 w-4" />
                <span>Agent 2: Execution & Validation</span>
              </div>
              <p className="text-slate-600 leading-relaxed text-[11px]">
                Deterministic Python / Pandas tools for calculation precision. Hallucination-free mathematical operations.
              </p>
              <div className="pt-2 text-[10px] font-mono text-slate-500 space-y-1">
                <div>Runtime: <span className="text-slate-800 font-semibold">Python 3.13 / Pandas</span></div>
                <div>Math Calculations: <span className="text-emerald-600 font-semibold">Deterministic</span></div>
                <div>HITL Approval Gate: <span className="text-emerald-600 font-semibold">Enforced</span></div>
              </div>
            </div>

            {/* Cloud Database */}
            <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
              <div className="flex items-center gap-2 text-emerald-700 font-semibold">
                <Database className="h-4 w-4" />
                <span>Database Cloud Tier</span>
              </div>
              <p className="text-slate-600 leading-relaxed text-[11px]">
                MongoDB Atlas M0 Cloud cluster exclusively. Zero local MongoDB binaries stored on host disk.
              </p>
              <div className="pt-2 text-[10px] font-mono text-slate-500 space-y-1">
                <div>Cluster: <span className="text-slate-800 font-semibold">Atlas M0 Free Tier</span></div>
                <div>Host Binaries: <span className="text-emerald-600 font-semibold">0 MB (Cloud-only)</span></div>
              </div>
            </div>

            {/* API Endpoints */}
            <div className="p-4 rounded-xl border border-slate-200 bg-slate-50/60 space-y-2">
              <div className="flex items-center gap-2 text-slate-700 font-semibold">
                <Network className="h-4 w-4" />
                <span>Network & Routing</span>
              </div>
              <p className="text-slate-600 leading-relaxed text-[11px]">
                Frontend communicates solely with Express REST API. FastAPI agent is shielded behind the Express gateway.
              </p>
              <div className="pt-2 text-[10px] font-mono text-slate-500 space-y-1">
                <div>Express API: <span className="text-slate-800 font-semibold">http://localhost:5000/api</span></div>
                <div>AI Microservice: <span className="text-slate-800 font-semibold">http://localhost:8000</span></div>
              </div>
            </div>
          </div>
        </CardBody>
      </Card>

      {/* Session Token Inspector */}
      <Card>
        <CardHeader
          title="Active Session Token"
          subtitle="Signed JWT for API authentication"
        />
        <CardBody className="p-6">
          <div className="space-y-2">
            <div className="bg-slate-900 text-slate-300 font-mono text-[11px] p-3 rounded-lg break-all border border-slate-800 max-h-24 overflow-y-auto">
              {token}
            </div>
            <div className="flex justify-end">
              <Button
                size="sm"
                variant="secondary"
                onClick={handleCopyToken}
                icon={copiedToken ? Check : Copy}
              >
                {copiedToken ? 'Token Copied' : 'Copy JWT'}
              </Button>
            </div>
          </div>
        </CardBody>
      </Card>
    </div>
  );
};

export default SettingsPage;
