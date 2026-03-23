/**
 * Gateway API client for OpenHive Dashboard.
 *
 * Provides type-safe access to all backend endpoints with automatic
 * error handling and authentication.
 */

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8080';

class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
    this.name = 'ApiError';
  }
}

async function fetchApi<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${endpoint}`;

  const response = await fetch(url, {
    ...options,
    credentials: 'include', // Send cookies for auth
    headers: {
      'Content-Type': 'application/json',
      ...options?.headers,
    },
  });

  if (!response.ok) {
    const error = await response.text();
    throw new ApiError(response.status, error || response.statusText);
  }

  return response.json();
}

// Projects API
export const projectsApi = {
  list: () => fetchApi('/api/projects'),
  get: (id: string) => fetchApi(`/api/projects/${id}`),
  getMetrics: (id: string, metricName: string, days: number) =>
    fetchApi(`/api/projects/${id}/metrics?metric_name=${metricName}&days=${days}`),
  getChanges: (id: string, limit = 50, offset = 0) =>
    fetchApi(`/api/projects/${id}/changes?limit=${limit}&offset=${offset}`),
  getFeedback: (id: string, status?: string, limit = 50) =>
    fetchApi(`/api/projects/${id}/feedback?${status ? `status=${status}&` : ''}limit=${limit}`),
};

// Admin API
export const adminApi = {
  listUsers: () => fetchApi('/api/admin/users'),
  addUser: (data: { feishu_user_id: string; role: 'pm' | 'admin' }) =>
    fetchApi('/api/admin/users', {
      method: 'POST',
      body: JSON.stringify(data),
    }),
  listInviteCodes: () => fetchApi('/api/admin/invite-codes'),
  createInviteCode: (expiresInHours = 72) =>
    fetchApi('/api/admin/invite-codes', {
      method: 'POST',
      body: JSON.stringify({ expires_in_hours: expiresInHours }),
    }),
};

// Auth API
export const authApi = {
  me: () => fetchApi('/api/auth/me'),
  logout: () =>
    fetchApi('/api/auth/logout', {
      method: 'POST',
    }),
};
