import { Workflow } from '../models/Workflow.js';
import { WorkflowExecution } from '../models/WorkflowExecution.js';
import { sendSuccess } from '../utils/apiResponse.js';

export const getStats = async (req, res, next) => {
  try {
    const userId = req.user._id;

    const [totalWorkflows, completedCount, failedCount, pendingCount, runningCount] = await Promise.all([
      Workflow.countDocuments({ userId }),
      WorkflowExecution.countDocuments({ userId, executionStatus: 'Completed' }),
      WorkflowExecution.countDocuments({ userId, executionStatus: 'Failed' }),
      Workflow.countDocuments({ userId, status: { $in: ['Pending', 'Planning', 'Awaiting Approval', 'Approved'] } }),
      WorkflowExecution.countDocuments({ userId, executionStatus: 'Running' })
    ]);

    const totalExecutions = completedCount + failedCount;
    const successRate = totalExecutions > 0 ? Math.round((completedCount / totalExecutions) * 100) : 0;

    return sendSuccess(res, {
      totalWorkflows,
      successfulExecutions: completedCount,
      failedExecutions: failedCount,
      pendingExecutions: pendingCount + runningCount,
      successRate
    });
  } catch (error) {
    next(error);
  }
};

export const getRecentActivity = async (req, res, next) => {
  try {
    const userId = req.user._id;

    const [recentWorkflows, recentReports] = await Promise.all([
      Workflow.find({ userId })
        .select('name status createdAt updatedAt originalPrompt')
        .sort({ updatedAt: -1 })
        .limit(5),
      WorkflowExecution.find({
        userId,
        executionStatus: 'Completed',
        'finalReport.summary': { $exists: true }
      })
        .populate('workflowId', 'name')
        .select('workflowId finalReport completedAt durationMs')
        .sort({ completedAt: -1 })
        .limit(5)
    ]);

    return sendSuccess(res, {
      recentWorkflows,
      recentReports
    });
  } catch (error) {
    next(error);
  }
};
