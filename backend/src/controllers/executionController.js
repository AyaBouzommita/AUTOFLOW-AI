import { Workflow } from '../models/Workflow.js';
import { WorkflowExecution } from '../models/WorkflowExecution.js';
import { verifyOwnership } from '../middleware/authMiddleware.js';
import { aiService } from '../services/aiService.js';
import { sendSuccess, sendError } from '../utils/apiResponse.js';

// Trigger Planner Agent (Agent 1)
export const generatePlan = async (req, res, next) => {
  try {
    const workflow = await Workflow.findById(req.params.id);
    if (!workflow) {
      return sendError(res, 'Workflow not found', 404);
    }

    if (!verifyOwnership(workflow, req.user)) {
      return sendError(res, 'Access denied. You do not own this workflow.', 403);
    }

    // Optimization: avoid redundant Gemini plan calls when an up-to-date plan already exists
    const forceRegenerate = Boolean(req.body?.force);
    if (
      !forceRegenerate &&
      workflow.currentPlan?.tasks?.length > 0 &&
      ['Awaiting Approval', 'Approved'].includes(workflow.status)
    ) {
      return sendSuccess(
        res,
        {
          workflowId: workflow._id,
          status: workflow.status,
          currentPlan: workflow.currentPlan,
          reusedExistingPlan: true
        },
        200,
        'Existing plan reused without unnecessary Gemini call.'
      );
    }

    // Update status to Planning
    workflow.status = 'Planning';
    await workflow.save();

    try {
      const planResponse = await aiService.generatePlan({
        workflowId: workflow._id,
        userId: req.user._id,
        originalRequest: workflow.originalPrompt,
        fileMetadata: workflow.uploadedFile || null
      });

      const tasks = planResponse.tasks || [];
      const planHash = Workflow.computePlanHash(tasks);
      const nextVersion = (workflow.currentPlan?.version || 0) + 1;

      workflow.currentPlan = {
        version: nextVersion,
        hash: planHash,
        workflow_name: planResponse.workflow_name || workflow.name,
        objective: planResponse.objective || workflow.originalPrompt,
        tasks,
        generatedAt: new Date()
      };

      // Reset any previous approval since plan changed
      workflow.approvedPlan = null;
      workflow.status = 'Awaiting Approval';
      await workflow.save();

      return sendSuccess(
        res,
        {
          workflowId: workflow._id,
          status: workflow.status,
          currentPlan: workflow.currentPlan
        },
        200,
        'Plan generated successfully. Awaiting human approval.'
      );
    } catch (aiError) {
      workflow.status = 'Failed';
      await workflow.save();
      throw aiError;
    }
  } catch (error) {
    next(error);
  }
};

// Explicit Human Approval Barrier
export const approvePlan = async (req, res, next) => {
  try {
    const { planVersion, planHash } = req.body;

    const workflow = await Workflow.findById(req.params.id);
    if (!workflow) {
      return sendError(res, 'Workflow not found', 404);
    }

    if (!verifyOwnership(workflow, req.user)) {
      return sendError(res, 'Access denied. You do not own this workflow.', 403);
    }

    if (!workflow.currentPlan) {
      return sendError(res, 'No plan has been generated for this workflow yet.', 400);
    }

    if (workflow.currentPlan.version !== planVersion || workflow.currentPlan.hash !== planHash) {
      return sendError(
        res,
        'Plan approval mismatch: The approved version or hash does not match the current plan.',
        400
      );
    }

    workflow.approvedPlan = {
      version: planVersion,
      hash: planHash,
      approvedAt: new Date(),
      approvedBy: req.user._id
    };
    workflow.status = 'Approved';
    await workflow.save();

    return sendSuccess(
      res,
      {
        workflowId: workflow._id,
        status: workflow.status,
        approvedPlan: workflow.approvedPlan
      },
      200,
      'Plan approved successfully. Ready for execution.'
    );
  } catch (error) {
    next(error);
  }
};

// Execute Approved Plan via Execution and Validation Agent (Agent 2)
export const executeWorkflow = async (req, res, next) => {
  try {
    const workflowId = req.params.id;

    // Atomic transition to prevent duplicate concurrent executions
    const workflow = await Workflow.findOneAndUpdate(
      {
        _id: workflowId,
        userId: req.user._id,
        status: 'Approved' // Strictly require Approved status
      },
      {
        $set: {
          status: 'Running',
          executionStartedAt: new Date()
        }
      },
      { new: true }
    );

    if (!workflow) {
      // Find why it failed
      const existing = await Workflow.findById(workflowId);
      if (!existing) {
        return sendError(res, 'Workflow not found', 404);
      }
      if (!verifyOwnership(existing, req.user)) {
        return sendError(res, 'Access denied.', 403);
      }
      if (existing.status === 'Running') {
        return sendError(res, 'Workflow execution is already in progress.', 409);
      }
      return sendError(
        res,
        `Workflow cannot be executed in status '${existing.status}'. Explicit human approval is required.`,
        400
      );
    }

    // Verify hash integrity between approvedPlan and currentPlan
    if (workflow.approvedPlan?.hash !== workflow.currentPlan?.hash) {
      workflow.status = 'Awaiting Approval';
      await workflow.save();
      return sendError(res, 'Approved plan hash mismatch. Re-approval required.', 400);
    }

    // Create execution record
    const execution = new WorkflowExecution({
      workflowId: workflow._id,
      userId: req.user._id,
      planVersion: workflow.approvedPlan.version,
      planHash: workflow.approvedPlan.hash,
      plannerOutput: workflow.currentPlan,
      approvedPlan: workflow.currentPlan,
      executionStatus: 'Running',
      startedAt: new Date()
    });
    await execution.save();

    workflow.latestExecutionId = execution._id;
    await workflow.save();

    // Invoke Python AI Execution Service
    try {
      const executionResult = await aiService.executeWorkflow({
        workflowId: workflow._id,
        userId: req.user._id,
        originalRequest: workflow.originalPrompt,
        approvedPlan: workflow.currentPlan,
        filePath: workflow.uploadedFile?.path || null
      });

      const completedAt = new Date();
      const durationMs = completedAt - execution.startedAt;

      execution.executionStatus = executionResult.execution_status || 'Completed';
      execution.taskResults = executionResult.task_results || [];
      execution.validationResults = executionResult.validation_results || null;
      execution.finalReport = executionResult.final_report || null;
      execution.errorDetails = executionResult.error_details || null;
      execution.completedAt = completedAt;
      execution.durationMs = durationMs;
      await execution.save();

      workflow.status = execution.executionStatus === 'Completed' ? 'Completed' : 'Failed';
      await workflow.save();

      return sendSuccess(
        res,
        {
          workflowId: workflow._id,
          executionId: execution._id,
          status: workflow.status,
          execution
        },
        200,
        'Workflow execution finished'
      );
    } catch (execError) {
      execution.executionStatus = 'Failed';
      execution.completedAt = new Date();
      execution.durationMs = execution.completedAt - execution.startedAt;
      execution.errorDetails = {
        code: 'EXECUTION_AGENT_ERROR',
        message: execError.message
      };
      await execution.save();

      workflow.status = 'Failed';
      await workflow.save();

      throw execError;
    }
  } catch (error) {
    next(error);
  }
};

// Get User's Execution History
export const getExecutions = async (req, res, next) => {
  try {
    const page = Math.max(1, parseInt(req.query.page) || 1);
    const limit = Math.min(50, Math.max(1, parseInt(req.query.limit) || 10));
    const skip = (page - 1) * limit;

    const query = { userId: req.user._id };

    if (req.query.workflowId) {
      query.workflowId = req.query.workflowId;
    }

    const [executions, total] = await Promise.all([
      WorkflowExecution.find(query)
        .populate('workflowId', 'name status originalPrompt')
        .sort({ createdAt: -1 })
        .skip(skip)
        .limit(limit),
      WorkflowExecution.countDocuments(query)
    ]);

    return sendSuccess(res, {
      executions,
      pagination: {
        page,
        limit,
        total,
        totalPages: Math.ceil(total / limit)
      }
    });
  } catch (error) {
    next(error);
  }
};

export const getExecutionById = async (req, res, next) => {
  try {
    const execution = await WorkflowExecution.findById(req.params.id).populate(
      'workflowId',
      'name status uploadedFile'
    );

    if (!execution) {
      return sendError(res, 'Execution record not found', 404);
    }

    if (!verifyOwnership(execution, req.user)) {
      return sendError(res, 'Access denied. You do not own this execution.', 403);
    }

    return sendSuccess(res, { execution });
  } catch (error) {
    next(error);
  }
};

export const deleteExecution = async (req, res, next) => {
  try {
    const execution = await WorkflowExecution.findById(req.params.id);
    if (!execution) {
      return sendError(res, 'Execution record not found', 404);
    }

    if (!verifyOwnership(execution, req.user)) {
      return sendError(res, 'Access denied.', 403);
    }

    await execution.deleteOne();
    return sendSuccess(res, { id: req.params.id }, 200, 'Execution trace deleted');
  } catch (error) {
    next(error);
  }
};
