import React from 'react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid
} from 'recharts';
import { Card, CardHeader, CardBody } from '../common/Card';

const CustomTooltip = ({ active, payload, label }) => {
  if (active && payload && payload.length) {
    return (
      <div className="bg-slate-900 text-white p-3 rounded-lg shadow-xl text-xs font-sans border border-slate-800">
        <p className="font-semibold text-slate-300">{label}</p>
        <p className="text-indigo-400 font-bold mt-1">
          {payload[0].value} {payload[0].value === 1 ? 'Workflow' : 'Workflows'}
        </p>
      </div>
    );
  }
  return null;
};

export const ActivityChart = ({ stats }) => {
  const chartData = [
    { name: 'Pending', count: stats?.pendingWorkflows || 0, fill: '#94A3B8' },
    { name: 'Awaiting Approval', count: stats?.awaitingApprovalWorkflows || 0, fill: '#F59E0B' },
    { name: 'Approved', count: stats?.approvedWorkflows || 0, fill: '#6366F1' },
    { name: 'Running', count: stats?.runningWorkflows || 0, fill: '#A855F7' },
    { name: 'Completed', count: stats?.completedWorkflows || 0, fill: '#10B981' },
    { name: 'Failed', count: stats?.failedWorkflows || 0, fill: '#EF4444' }
  ];

  return (
    <Card>
      <CardHeader
        title="Workflow Pipeline Distribution"
        subtitle="Current status breakdown across all user workflows"
      />
      <CardBody className="p-4 pt-6">
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#F1F5F9" />
              <XAxis
                dataKey="name"
                axisLine={false}
                tickLine={false}
                tick={{ fontSize: 11, fill: '#64748B' }}
              />
              <YAxis
                axisLine={false}
                tickLine={false}
                tick={{ fontSize: 11, fill: '#64748B' }}
                allowDecimals={false}
              />
              <Tooltip content={<CustomTooltip />} />
              <Bar dataKey="count" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </CardBody>
    </Card>
  );
};

export default ActivityChart;
