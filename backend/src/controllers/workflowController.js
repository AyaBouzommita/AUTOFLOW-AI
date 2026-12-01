import { Workflow } from '../models/Workflow.js';
import { WorkflowExecution } from '../models/WorkflowExecution.js';
import { verifyOwnership } from '../middleware/authMiddleware.js';
import {
  deleteTempFile,
  readCsvPreview,
  resolveConfinedUploadPath,
  sanitizeFileName
} from '../services/fileService.js';
import { sendSuccess, sendError } from '../utils/apiResponse.js';

export const getWorkflows = async (req, res, next) => {
  try {
    const page = Math.max(1, parseInt(req.query.page) || 1);
    const limit = Math.min(50, Math.max(1, parseInt(req.query.limit) || 10));
    const skip = (page - 1) * limit;

    const query = { userId: req.user._id };

    if (req.query.status) {
      query.status = req.query.status;
    }

    if (req.query.search) {
      const searchRegex = new RegExp(req.query.search.trim(), 'i');
      query.$or = [{ name: searchRegex }, { originalPrompt: searchRegex }];
    }

    const [workflows, total] = await Promise.all([
      Workflow.find(query).sort({ createdAt: -1 }).skip(skip).limit(limit),
      Workflow.countDocuments(query)
    ]);

    return sendSuccess(res, {
      workflows,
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

export const createWorkflow = async (req, res, next) => {
  try {
    const { name, description, originalPrompt } = req.body;

    const workflowData = {
      userId: req.user._id,
      name,
      description: description || '',
      originalPrompt,
      status: 'Pending'
    };

    if (req.csvMetadata) {
      workflowData.uploadedFile = req.csvMetadata;
    }

    const workflow = new Workflow(workflowData);
    await workflow.save();

    return sendSuccess(res, { workflow }, 201, 'Workflow created successfully');
  } catch (error) {
    if (req.file) {
      await deleteTempFile(req.file.path);
    }
    next(error);
  }
};

export const getWorkflowById = async (req, res, next) => {
  try {
    const workflow = await Workflow.findById(req.params.id);
    if (!workflow) {
      return sendError(res, 'Workflow not found', 404);
    }

    if (!verifyOwnership(workflow, req.user)) {
      return sendError(res, 'Access denied. You do not own this workflow.', 403);
    }

    return sendSuccess(res, { workflow });
  } catch (error) {
    next(error);
  }
};

export const updateWorkflow = async (req, res, next) => {
  try {
    const workflow = await Workflow.findById(req.params.id);
    if (!workflow) {
      if (req.file) await deleteTempFile(req.file.path);
      return sendError(res, 'Workflow not found', 404);
    }

    if (!verifyOwnership(workflow, req.user)) {
      if (req.file) await deleteTempFile(req.file.path);
      return sendError(res, 'Access denied. You do not own this workflow.', 403);
    }

    if (workflow.status === 'Running') {
      if (req.file) await deleteTempFile(req.file.path);
      return sendError(res, 'Cannot modify a workflow while execution is running.', 409);
    }

    if (req.body.name) workflow.name = req.body.name;
    if (req.body.description !== undefined) workflow.description = req.body.description;
    if (req.body.originalPrompt && req.body.originalPrompt !== workflow.originalPrompt) {
      workflow.originalPrompt = req.body.originalPrompt;
      workflow.invalidateApproval('Prompt updated by owner');
      workflow.currentPlan = null;
      workflow.status = 'Pending';
    }

    let previousFilePath = null;
    if (req.csvMetadata) {
      previousFilePath = workflow.uploadedFile?.path || null;
      workflow.uploadedFile = req.csvMetadata;
      workflow.invalidateApproval('Dataset file replaced by owner');
      workflow.currentPlan = null;
      workflow.status = 'Pending';
    }

    await workflow.save();

    if (previousFilePath && previousFilePath !== workflow.uploadedFile?.path) {
      await deleteTempFile(previousFilePath);
    }

    return sendSuccess(res, { workflow }, 200, 'Workflow updated successfully');
  } catch (error) {
    if (req.file) {
      await deleteTempFile(req.file.path);
    }
    next(error);
  }
};

export const deleteWorkflow = async (req, res, next) => {
  try {
    const workflow = await Workflow.findById(req.params.id);
    if (!workflow) {
      return sendError(res, 'Workflow not found', 404);
    }

    if (!verifyOwnership(workflow, req.user)) {
      return sendError(res, 'Access denied. You do not own this workflow.', 403);
    }

    // Clean up temporary CSV file if it exists
    if (workflow.uploadedFile?.path) {
      await deleteTempFile(workflow.uploadedFile.path);
    }

    // Delete associated executions
    await WorkflowExecution.deleteMany({ workflowId: workflow._id });
    await workflow.deleteOne();

    return sendSuccess(res, { id: req.params.id }, 200, 'Workflow and associated records deleted successfully');
  } catch (error) {
    next(error);
  }
};

export const getWorkflowDataset = async (req, res, next) => {
  try {
    const workflow = await Workflow.findById(req.params.id);
    if (!workflow) {
      return sendError(res, 'Workflow not found', 404);
    }

    if (!verifyOwnership(workflow, req.user)) {
      return sendError(res, 'Access denied. You do not own this workflow.', 403);
    }

    if (!workflow.uploadedFile?.path) {
      return sendError(res, 'No CSV dataset attached to this workflow.', 404);
    }

    const safePath = resolveConfinedUploadPath(workflow.uploadedFile.path);

    if (req.query.download === 'true' || req.query.download === '1') {
      const safeName = sanitizeFileName(workflow.uploadedFile.originalName || 'dataset.csv');
      return res.download(safePath, safeName);
    }

    const preview = await readCsvPreview(safePath, 200);
    return sendSuccess(res, {
      originalName: workflow.uploadedFile.originalName,
      size: workflow.uploadedFile.size,
      rowCount: workflow.uploadedFile.rowCount || preview.totalRows,
      columnCount: workflow.uploadedFile.columnCount || preview.columns.length,
      columns: preview.columns,
      rows: preview.rows,
      truncated: preview.truncated,
      rawPreview: preview.rawPreview
    });
  } catch (error) {
    next(error);
  }
};
