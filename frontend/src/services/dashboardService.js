import apiClient from './apiClient';

export const dashboardService = {
  getStats: async () => {
    const response = await apiClient.get('/dashboard/stats');
    return response.data.data;
  },

  getRecentActivity: async () => {
    const response = await apiClient.get('/dashboard/recent-activity');
    return response.data.data;
  }
};

export default dashboardService;
