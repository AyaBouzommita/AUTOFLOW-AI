import express from 'express';
import {
  getExecutions,
  getExecutionById,
  deleteExecution
} from '../controllers/executionController.js';
import { authenticateToken } from '../middleware/authMiddleware.js';

const router = express.Router();

router.use(authenticateToken);

router.get('/', getExecutions);
router.get('/:id', getExecutionById);
router.delete('/:id', deleteExecution);

export default router;
