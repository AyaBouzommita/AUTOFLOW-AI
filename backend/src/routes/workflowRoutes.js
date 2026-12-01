import express from 'express';
import {
  getWorkflows,
  createWorkflow,
  getWorkflowById,
  getWorkflowDataset,
  updateWorkflow,
  deleteWorkflow
} from '../controllers/workflowController.js';
import {
  generatePlan,
  approvePlan,
  executeWorkflow
} from '../controllers/executionController.js';
import { authenticateToken } from '../middleware/authMiddleware.js';
import { uploadSingleCsv, validateCsvFileContent } from '../middleware/uploadMiddleware.js';
import {
  createWorkflowSchema,
  updateWorkflowSchema,
  approvePlanSchema,
  validateRequest
} from '../validators/workflowValidator.js';

const router = express.Router();

// All workflow routes require valid authentication
router.use(authenticateToken);

// Workflow CRUD
router.get('/', getWorkflows);
router.post(
  '/',
  uploadSingleCsv,
  validateCsvFileContent,
  validateRequest(createWorkflowSchema),
  createWorkflow
);
router.get('/:id', getWorkflowById);
router.get('/:id/dataset', getWorkflowDataset);
router.put(
  '/:id',
  uploadSingleCsv,
  validateCsvFileContent,
  validateRequest(updateWorkflowSchema),
  updateWorkflow
);
router.delete('/:id', deleteWorkflow);

// Planning and Execution
router.post('/:id/plan', generatePlan);
router.post('/:id/approve', validateRequest(approvePlanSchema), approvePlan);
router.post('/:id/execute', executeWorkflow);

export default router;
