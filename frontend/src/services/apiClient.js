import axios from 'axios';

const baseURL = import.meta.env.VITE_API_URL || 'http://localhost:5000/api';

export const apiClient = axios.create({
  baseURL,
  timeout: 60000,
  headers: {
    'Content-Type': 'application/json'
  }
});

// Interceptor to attach Bearer token
apiClient.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('autoflow_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Interceptor to handle session expiration
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      // Clear token on 401 Unauthorized
      const currentPath = window.location.pathname;
      if (currentPath !== '/login' && currentPath !== '/register') {
        localStorage.removeItem('autoflow_token');
        localStorage.removeItem('autoflow_user');
      }
    }
    return Promise.reject(error);
  }
);

export const extractApiError = (error, fallback = 'An unexpected error occurred.') => {
  const data = error?.response?.data;
  if (data) {
    if (Array.isArray(data.details) && data.details.length > 0) {
      return data.details.map((d) => d.message || d).join(' • ');
    }
    if (typeof data.error === 'string' && data.error) {
      return data.error;
    }
    if (typeof data.message === 'string' && data.message) {
      return data.message;
    }
  }
  return error?.message || fallback;
};

export default apiClient;
