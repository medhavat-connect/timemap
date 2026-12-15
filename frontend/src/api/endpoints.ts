import { apiClient } from "./client";
import type {
  ApiEnvelope,
  AuthenticatedUserProfile,
  AuthTokenData,
  DashboardSummaryData,
  HolidayItem,
  LeaveBalanceItem,
  LeaveRequestItem,
  PendingApprovalItem,
  ProjectAssignmentItem,
  ProjectItem,
  RoleItem,
  SetupInitializePayload,
  SetupInitializeResponse,
  SetupStatusResponse,
  SystemSettingsItem,
  TimesheetGridData,
  UserItem,
} from "./types";

// 1. Setup & Licensing
export const setupApi = {
  getStatus: () =>
    apiClient.get<SetupStatusResponse>("/setup/status").then((r) => r.data),
  initialize: (payload: SetupInitializePayload) =>
    apiClient
      .post<SetupInitializeResponse>("/setup/initialize", payload)
      .then((r) => r.data),
};

// 2. Authentication
export const authApi = {
  login: (email: string, password: string) =>
    apiClient
      .post<ApiEnvelope<AuthTokenData>>("/auth/login", { email, password })
      .then((r) => r.data.data),
  refresh: () =>
    apiClient
      .post<ApiEnvelope<AuthTokenData>>("/auth/refresh", {})
      .then((r) => r.data.data),
  logout: () =>
    apiClient
      .post<ApiEnvelope<{ logged_out: boolean }>>("/auth/logout", {})
      .then((r) => r.data.data),
  me: () =>
    apiClient
      .get<ApiEnvelope<AuthenticatedUserProfile>>("/auth/me")
      .then((r) => r.data.data),
};

// 3. Dashboard
export const dashboardApi = {
  getSummary: (params?: { period?: string; week_start?: string }) =>
    apiClient
      .get<ApiEnvelope<DashboardSummaryData>>("/dashboard/summary", { params })
      .then((r) => r.data.data),
};

// 4. Weekly / Fortnightly Timesheets
export const timesheetsApi = {
  getWeek: (week_start?: string) =>
    apiClient
      .get<ApiEnvelope<TimesheetGridData>>("/timesheets", {
        params: week_start ? { week_start } : undefined,
      })
      .then((r) => r.data.data),
  getById: (timesheetId: string) =>
    apiClient
      .get<ApiEnvelope<TimesheetGridData>>(`/timesheets/${timesheetId}`)
      .then((r) => r.data.data),
  saveDraft: (
    timesheetId: string,
    payload: {
      entries: Array<{
        project_id: string;
        work_date: string;
        hours: string;
        task_note?: string | null;
      }>;
      notes?: string | null;
    }
  ) =>
    apiClient
      .put<ApiEnvelope<TimesheetGridData>>(
        `/timesheets/${timesheetId}/draft`,
        payload
      )
      .then((r) => r.data.data),
  submit: (timesheetId: string) =>
    apiClient
      .post<ApiEnvelope<TimesheetGridData>>(`/timesheets/${timesheetId}/submit`)
      .then((r) => r.data.data),
};

// 5. Approvals & Adjustments
export const approvalsApi = {
  getPending: () =>
    apiClient
      .get<ApiEnvelope<PendingApprovalItem[]>>("/approvals/pending")
      .then((r) => r.data.data),
  approve: (timesheetId: string) =>
    apiClient
      .post<ApiEnvelope<TimesheetGridData>>(`/approvals/${timesheetId}/approve`)
      .then((r) => r.data.data),
  requestAdjustment: (timesheetId: string, comment: string) =>
    apiClient
      .post<ApiEnvelope<TimesheetGridData>>(
        `/approvals/${timesheetId}/request-adjustment`,
        { comment }
      )
      .then((r) => r.data.data),
};

// 6. Leaves & Holidays
export const leavesApi = {
  getBalances: (params?: { year?: number; user_id?: string }) =>
    apiClient
      .get<ApiEnvelope<LeaveBalanceItem>>("/leaves/balances", { params })
      .then((r) => r.data.data),
  updateBalance: (
    userId: string,
    payload: {
      year: number;
      annual_days?: number;
      casual_days?: number;
      sick_days?: number;
    }
  ) =>
    apiClient
      .patch<ApiEnvelope<LeaveBalanceItem>>(
        `/leaves/balances/${userId}`,
        payload
      )
      .then((r) => r.data.data),
  getRequests: (params?: { scope?: "mine" | "team"; status?: string }) =>
    apiClient
      .get<ApiEnvelope<LeaveRequestItem[]>>("/leaves/requests", { params })
      .then((r) => r.data.data),
  createRequest: (payload: {
    leave_type: "ANNUAL" | "CASUAL" | "SICK";
    start_date: string;
    end_date: string;
    reason: string;
  }) =>
    apiClient
      .post<ApiEnvelope<LeaveRequestItem>>("/leaves/requests", payload)
      .then((r) => r.data.data),
  reviewRequest: (requestId: string, status: "APPROVED" | "REJECTED") =>
    apiClient
      .patch<ApiEnvelope<LeaveRequestItem>>(
        `/leaves/requests/${requestId}/review`,
        { status }
      )
      .then((r) => r.data.data),
  cancelRequest: (requestId: string) =>
    apiClient
      .post<ApiEnvelope<LeaveRequestItem>>(
        `/leaves/requests/${requestId}/cancel`
      )
      .then((r) => r.data.data),
};

export const holidaysApi = {
  list: (year?: number) =>
    apiClient
      .get<ApiEnvelope<HolidayItem[]>>("/holidays", {
        params: year ? { year } : undefined,
      })
      .then((r) => r.data.data),
  create: (payload: {
    holiday_date: string;
    name: string;
    is_optional: boolean;
  }) =>
    apiClient
      .post<ApiEnvelope<HolidayItem>>("/holidays", payload)
      .then((r) => r.data.data),
  remove: (holidayId: string) =>
    apiClient
      .delete<ApiEnvelope<{ deleted: boolean; id: string }>>(
        `/holidays/${holidayId}`
      )
      .then((r) => r.data.data),
};

// 7. Admin: Roles, Users, Projects & Configurable Settings
export const rolesApi = {
  list: () =>
    apiClient
      .get<ApiEnvelope<RoleItem[]>>("/roles")
      .then((r) => r.data.data),
  getPermissionCatalog: () =>
    apiClient
      .get<ApiEnvelope<{ permissions: string[] }>>("/roles/permissions")
      .then((r) => r.data.data.permissions),
  create: (payload: {
    name: string;
    description?: string | null;
    permissions: string[];
  }) =>
    apiClient
      .post<ApiEnvelope<RoleItem>>("/roles", payload)
      .then((r) => r.data.data),
  update: (
    roleId: string,
    payload: {
      name?: string;
      description?: string | null;
      permissions?: string[];
    }
  ) =>
    apiClient
      .patch<ApiEnvelope<RoleItem>>(`/roles/${roleId}`, payload)
      .then((r) => r.data.data),
};

export const usersApi = {
  list: (params?: {
    page?: number;
    per_page?: number;
    is_active?: boolean;
    search?: string;
  }) =>
    apiClient
      .get<ApiEnvelope<UserItem[]>>("/users", { params })
      .then((r) => ({ items: r.data.data, meta: r.data.meta })),
  create: (payload: {
    employee_code: string;
    full_name: string;
    email: string;
    password: string;
    role_id: string;
    manager_id?: string | null;
    annual_leave_days?: number;
    casual_leave_days?: number;
    sick_leave_days?: number;
  }) =>
    apiClient
      .post<ApiEnvelope<UserItem>>("/users", payload)
      .then((r) => r.data.data),
  update: (
    userId: string,
    payload: {
      full_name?: string;
      email?: string;
      role_id?: string;
      manager_id?: string | null;
      is_active?: boolean;
      password?: string;
    }
  ) =>
    apiClient
      .patch<ApiEnvelope<UserItem>>(`/users/${userId}`, payload)
      .then((r) => r.data.data),
};

export const projectsApi = {
  list: (params?: { assigned_only?: boolean; status?: string }) =>
    apiClient
      .get<ApiEnvelope<ProjectItem[]>>("/projects", { params })
      .then((r) => r.data.data),
  create: (payload: {
    code: string;
    name: string;
    client_name?: string | null;
    is_billable: boolean;
    status?: "ACTIVE" | "ARCHIVED";
  }) =>
    apiClient
      .post<ApiEnvelope<ProjectItem>>("/projects", payload)
      .then((r) => r.data.data),
  update: (
    projectId: string,
    payload: Partial<{
      code: string;
      name: string;
      client_name: string | null;
      is_billable: boolean;
      status: "ACTIVE" | "ARCHIVED";
    }>
  ) =>
    apiClient
      .patch<ApiEnvelope<ProjectItem>>(`/projects/${projectId}`, payload)
      .then((r) => r.data.data),
  getAssignments: (projectId: string) =>
    apiClient
      .get<ApiEnvelope<ProjectAssignmentItem>>(
        `/projects/${projectId}/assignments`
      )
      .then((r) => r.data.data),
  assignUsers: (projectId: string, user_ids: string[]) =>
    apiClient
      .post<ApiEnvelope<ProjectAssignmentItem>>(
        `/projects/${projectId}/assignments`,
        { user_ids }
      )
      .then((r) => r.data.data),
  unassignUser: (projectId: string, userId: string) =>
    apiClient
      .delete<ApiEnvelope<ProjectAssignmentItem>>(
        `/projects/${projectId}/assignments/${userId}`
      )
      .then((r) => r.data.data),
};

export const settingsApi = {
  get: () =>
    apiClient
      .get<ApiEnvelope<SystemSettingsItem>>("/settings")
      .then((r) => r.data.data),
  update: (payload: Partial<Omit<SystemSettingsItem, "id">>) =>
    apiClient
      .patch<ApiEnvelope<SystemSettingsItem>>("/settings", payload)
      .then((r) => r.data.data),
};
