import axios from 'axios';
import { env } from '../config/env.js';

const client = axios.create({
  baseURL: env.AI_SERVICE_URL,
  timeout: 60000, // 60 seconds timeout for AI agent execution
  headers: {
    'Content-Type': 'application/json'
  }
});

const buildAiError = (prefix, error) => {
  const errorDetail = error.response?.data?.detail || error.message;
  const err = new Error(`${prefix}: ${errorDetail}`);
  if (error.response?.status) {
    err.statusCode = error.response.status;
  } else if (error.code === 'ECONNABORTED') {
    err.statusCode = 504;
  } else {
    err.statusCode = 503;
  }
  return err;
};

export const aiService = {
  // Check health and readiness of FastAPI AI service
  checkHealth: async () => {
    try {
      const response = await client.get('/ai/health');
      return response.data;
    } catch (error) {
      console.warn(`[AIService] Health check failed: ${error.message}`);
      return { status: 'down', error: error.message };
    }
  },

  // Invoke Planner Agent (Agent 1) to generate structured plan
  generatePlan: async ({ workflowId, userId, originalRequest, fileMetadata }) => {
    try {
      const payload = {
        workflow_id: String(workflowId),
        user_id: String(userId),
        original_request: originalRequest,
        file_metadata: fileMetadata || null
      };

      const response = await client.post('/ai/plan', payload);
      return response.data;
    } catch (error) {
      throw buildAiError('AI Planner Agent execution failed', error);
    }
  },

  // Invoke Execution and Validation Agent (Agent 2) with approved plan
  executeWorkflow: async ({ workflowId, userId, originalRequest, approvedPlan, filePath }) => {
    try {
      const payload = {
        workflow_id: String(workflowId),
        user_id: String(userId),
        original_request: originalRequest,
        approved_plan: approvedPlan,
        file_path: filePath || null
      };

      const response = await client.post('/ai/execute', payload);
      return response.data;
    } catch (error) {
      throw buildAiError('AI Execution Agent failed', error);
    }
  }
};

export default aiService;
