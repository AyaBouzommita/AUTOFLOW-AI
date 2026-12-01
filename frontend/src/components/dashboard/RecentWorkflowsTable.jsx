import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, FileText, ChevronRight } from 'lucide-react';
import { Card, CardHeader, CardBody } from '../common/Card';
import { Badge } from '../common/Badge';
import { EmptyState } from '../common/EmptyState';

export const RecentWorkflowsTable = ({ workflows = [] }) => {
  if (!workflows || workflows.length === 0) {
    return (
      <Card>
        <CardHeader
          title="Recent Workflows"
          subtitle="Your most recently configured automations"
        />
        <CardBody className="p-0">
          <EmptyState
            title="No workflows created yet"
            description="Start by creating your first workflow and uploading a CSV dataset."
            className="border-none py-8"
          />
        </CardBody>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader
        title="Recent Workflows"
        subtitle="Latest automated workflows across your pipeline"
        action={
          <Link
            to="/workflows"
            className="text-xs font-semibold text-brand-primary hover:text-brand-primaryHover flex items-center gap-1 transition-colors"
          >
            <span>View All</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        }
      />
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50/80 border-b border-brand-border text-slate-500 uppercase tracking-wider font-semibold">
            <tr>
              <th className="py-3 px-5">Workflow Name</th>
              <th className="py-3 px-4">Dataset</th>
              <th className="py-3 px-4">Plan Ver.</th>
              <th className="py-3 px-4">Status</th>
              <th className="py-3 px-4">Created</th>
              <th className="py-3 px-5 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {workflows.slice(0, 5).map((wf) => (
              <tr key={wf._id} className="hover:bg-slate-50/50 transition-colors">
                <td className="py-3.5 px-5 font-semibold text-slate-800">
                  <Link
                    to={`/workflows/${wf._id}`}
                    className="hover:text-brand-primary transition-colors flex items-center gap-2"
                  >
                    <span>{wf.name}</span>
                  </Link>
                </td>
                <td className="py-3.5 px-4 text-slate-600">
                  {(wf.uploadedFile?.originalName || wf.dataset?.originalName) ? (
                    <span className="flex items-center gap-1.5 font-mono text-[11px]">
                      <FileText className="h-3.5 w-3.5 text-slate-400" />
                      {wf.uploadedFile?.originalName || wf.dataset?.originalName}
                    </span>
                  ) : (
                    <span className="text-slate-400 italic">No dataset</span>
                  )}
                </td>
                <td className="py-3.5 px-4 font-mono font-medium text-slate-600">
                  {(wf.currentPlan?.version ?? wf.currentPlan?.planVersion) ? `v${wf.currentPlan?.version ?? wf.currentPlan?.planVersion}` : '—'}
                </td>
                <td className="py-3.5 px-4">
                  <Badge status={wf.status} />
                </td>
                <td className="py-3.5 px-4 text-slate-500">
                  {new Date(wf.createdAt).toLocaleDateString()}
                </td>
                <td className="py-3.5 px-5 text-right">
                  <Link
                    to={`/workflows/${wf._id}`}
                    className="inline-flex items-center gap-1 text-slate-400 hover:text-brand-primary transition-colors font-medium"
                  >
                    <span>Inspect</span>
                    <ChevronRight className="h-3.5 w-3.5" />
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
};

export default RecentWorkflowsTable;
