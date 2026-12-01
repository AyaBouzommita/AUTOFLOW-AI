import React from 'react';
import { useLocation, Link } from 'react-router-dom';
import { Plus, Database, Cpu, CheckCircle2 } from 'lucide-react';
import { Button } from '../common/Button';

export const Navbar = () => {
  const location = useLocation();

  // Determine page title based on pathname
  const getPageTitle = (pathname) => {
    if (pathname === '/') return 'Dashboard';
    if (pathname === '/workflows') return 'Workflows';
    if (pathname === '/workflows/new') return 'New Workflow';
    if (pathname.startsWith('/workflows/')) return 'Workflow Details';
    if (pathname === '/history') return 'Executions History';
    if (pathname === '/settings') return 'Settings';
    return 'AutoFlow AI';
  };

  return (
    <header className="h-16 bg-white border-b border-brand-border px-8 flex items-center justify-between sticky top-0 z-30 shadow-xs">
      {/* Title & Breadcrumbs */}
      <div>
        <h1 className="text-lg font-bold text-brand-text tracking-tight">
          {getPageTitle(location.pathname)}
        </h1>
        <div className="flex items-center gap-1.5 text-xs text-brand-textMuted">
          <Link to="/" className="hover:text-brand-primary transition-colors">
            App
          </Link>
          <span>/</span>
          <span className="text-slate-800 font-medium">
            {getPageTitle(location.pathname)}
          </span>
        </div>
      </div>

      {/* Right Actions & Status Pills */}
      <div className="flex items-center gap-4">
        {/* System Health Indicators */}
        <div className="hidden lg:flex items-center gap-2">
          <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-emerald-50 border border-emerald-200 text-[11px] text-emerald-700 font-medium">
            <Database className="h-3 w-3 text-emerald-600" />
            <span>Atlas Cloud</span>
          </div>
          <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-indigo-50 border border-indigo-200 text-[11px] text-indigo-700 font-medium">
            <Cpu className="h-3 w-3 text-indigo-600" />
            <span>Gemini 2.5 Flash</span>
          </div>
          <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-slate-100 border border-slate-200 text-[11px] text-slate-700 font-medium">
            <CheckCircle2 className="h-3 w-3 text-slate-500" />
            <span>HITL Enforced</span>
          </div>
        </div>

        {/* Quick Action Button */}
        {location.pathname !== '/workflows/new' && (
          <Link to="/workflows/new">
            <Button size="sm" icon={Plus}>
              New Workflow
            </Button>
          </Link>
        )}
      </div>
    </header>
  );
};

export default Navbar;
