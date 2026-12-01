import express from 'express';
import { getStats, getRecentActivity } from '../controllers/dashboardController.js';
import { authenticateToken } from '../middleware/authMiddleware.js';

const router = express.Router();

router.use(authenticateToken);

router.get('/stats', getStats);
router.get('/recent-activity', getRecentActivity);

export default router;
