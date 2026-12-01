import apiClient from './apiClient';

export const workflowService = {
  // Get all user workflows with optional filters
  getWorkflows: async ({ page = 1, limit = 10, search = '', status = '' } = {}) => {
    const params = new URLSearchParams();
    if (page) params.append('page', page);
    if (limit) params.append('limit', limit);
    if (search) params.append('search', search);
    if (status) params.append('status', status);

    const response = await apiClient.get(`/workflows?${params.toString()}`);
    return response.data.data;
  },

  // Get workflow details by ID
  getWorkflowById: async (id) => {
    const response = await apiClient.get(`/workflows/${id}`);
    return response.data.data.workflow;
  },

  // Preview uploaded CSV dataset content safely
  getWorkflowDataset: async (id) => {
    const response = await apiClient.get(`/workflows/${id}/dataset`);
    return response.data.data;
  },

  // Download uploaded CSV dataset using authenticated Axios request
  downloadWorkflowDataset: async (id, originalName = 'dataset.csv') => {
    const response = await apiClient.get(`/workflows/${id}/dataset?download=true`, {
      responseType: 'blob'
    });
    const url = window.URL.createObjectURL(new Blob([response.data], { type: 'text/csv;charset=utf-8;' }));
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', originalName);
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.URL.revokeObjectURL(url);
  },

  // Create workflow (with optional CSV file)
  createWorkflow: async (formData) => {
    const response = await apiClient.post('/workflows', formData, {
      headers: {
        'Content-Type': 'multipart/form-data'
      }
    });
    return response.data.data.workflow;
  },

  // Update workflow name, description, prompt, or replacement CSV file
  updateWorkflow: async (id, data) => {
    const isFormData = data instanceof FormData;
    const response = await apiClient.put(
      `/workflows/${id}`,
      data,
      isFormData
        ? { headers: { 'Content-Type': 'multipart/form-data' } }
        : undefined
    );
    return response.data.data.workflow;
  },

  // Delete workflow and associated records
  deleteWorkflow: async (id) => {
    const response = await apiClient.delete(`/workflows/${id}`);
    return response.data.data;
  },

  // Trigger Planner Agent to generate structured plan
  generatePlan: async (id, { force = false } = {}) => {
    const response = await apiClient.post(`/workflows/${id}/plan`, { force });
    return response.data.data;
  },

  // Explicit Human Approval Barrier
  approvePlan: async (id, { planVersion, planHash }) => {
    const response = await apiClient.post(`/workflows/${id}/approve`, {
      planVersion,
      planHash
    });
    return response.data.data;
  },

  // Execute Approved Plan
  executeWorkflow: async (id) => {
    const response = await apiClient.post(`/workflows/${id}/execute`);
    return response.data.data;
  },

  // Executions history
  getExecutions: async ({ page = 1, limit = 10, workflowId = '' } = {}) => {
    const params = new URLSearchParams();
    if (page) params.append('page', page);
    if (limit) params.append('limit', limit);
    if (workflowId) params.append('workflowId', workflowId);

    const response = await apiClient.get(`/executions?${params.toString()}`);
    return response.data.data;
  },

  // Execution trace by ID
  getExecutionById: async (id) => {
    const response = await apiClient.get(`/executions/${id}`);
    return response.data.data.execution;
  }
};

export default workflowService;
