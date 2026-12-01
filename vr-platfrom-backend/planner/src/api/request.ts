import axios, { AxiosError } from 'axios';

const request = axios.create({
  baseURL: '/',
  timeout: 90000,
});

request.interceptors.request.use((config) => {
  const token = localStorage.getItem('app_token');
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

request.interceptors.response.use(
  (response) => response.data,
  (error: AxiosError<{ detail?: string }>) => {
    const detail = error.response?.data?.detail;
    if (error.response?.status === 401) {
      localStorage.removeItem('app_token');
      localStorage.removeItem('app_user');
      window.dispatchEvent(new Event('planner-auth-expired'));
    }
    return Promise.reject(new Error(detail || error.message || '请求失败'));
  },
);

export default request;
