export interface ApiEnvelope<T> {
  success: boolean;
  data: T;
  meta: {
    page?: number;
    per_page?: number;
    total?: number;
  } | null;
  error: {
    code?: string;
    detail?: string;
  } | null;
}

export interface SetupLicenseSummary {
  client_name: string;
  max_users: number;
  active_users: number;
  bound_host: string | null;
  expires_at: string;
  status: string;
}

export interface SetupStatusResponse {
  is_initialized: boolean;
  app_name: string;
  configured_host: string;
  company_name: string | null;
  cycle_type: string | null;
  license: SetupLicenseSummary | null;
}

export interface SetupAdminInput {
  employee_code: string;
  full_name: string;
  email: string;
  password: string;
}

export interface SetupInitializePayload {
  license_key: string;
  super_admin: SetupAdminInput;
  client_admin?: SetupAdminInput;
  settings: {
    company_name?: string;
    cycle_type: "WEEKLY" | "FORTNIGHT";
    daily_max_hours: number;
    weekly_target_hours: number;
    overtime_allowed: boolean;
    max_daily_hard_cap: number;
    submission_deadline_day: string;
  };
}

export interface SetupInitializeResponse {
  initialized: boolean;
  company_name: string;
  cycle_type: string;
  super_admin_id: string;
  super_admin_email: string;
  client_admin_id?: string | null;
  client_admin_email?: string | null;
  seeded_roles: string[];
  license: SetupLicenseSummary;
}

export interface AuthenticatedUserProfile {
  id: string;
  employee_code: string;
  full_name: string;
  email: string;
  role_id: string;
  role_name: string;
  manager_id: string | null;
  is_super_admin: boolean;
  is_active: boolean;
  permissions: string[];
}

export interface AuthTokenData {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: AuthenticatedUserProfile;
  permissions: string[];
}

export interface RoleItem {
  id: string;
  name: string;
  description: string | null;
  permissions: string[];
  is_system_role: boolean;
}

export interface UserItem {
  id: string;
  employee_code: string;
  full_name: string;
  email: string;
  role_id: string;
  role_name: string;
  manager_id: string | null;
  is_super_admin: boolean;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface SystemSettingsItem {
  id: number;
  company_name: string;
  cycle_type: "WEEKLY" | "FORTNIGHT";
  daily_max_hours: string;
  weekly_target_hours: string;
  overtime_allowed: boolean;
  max_daily_hard_cap: string;
  submission_deadline_day:
    | "MONDAY"
    | "TUESDAY"
    | "WEDNESDAY"
    | "THURSDAY"
    | "FRIDAY"
    | "SATURDAY"
    | "SUNDAY";
}

export interface ProjectItem {
  id: string;
  code: string;
  name: string;
  client_name: string | null;
  is_billable: boolean;
  status: "ACTIVE" | "ARCHIVED";
}

export interface ProjectAssignmentItem {
  project_id: string;
  assigned_user_ids: string[];
}

export interface TimesheetProjectRow {
  project_id: string;
  project_code: string;
  project_name: string;
  is_billable: boolean;
  daily_hours: Record<string, string>;
  daily_notes: Record<string, string | null>;
  row_total: string;
}

export interface FortnightProgressSummary {
  cycle_type: string;
  period_code: string;
  week1_hours: string;
  week2_hours: string;
  combined_hours: string;
  target_hours: string;
  progress_pct: string;
}

export interface TimesheetGridData {
  id: string;
  user_id: string;
  employee_name: string;
  employee_code: string;
  period_code: string;
  week_start_date: string;
  week_end_date: string;
  status: "DRAFT" | "PENDING" | "APPROVED" | "ADJUSTMENT_REQUESTED";
  notes: string | null;
  adjustment_comment: string | null;
  submitted_at: string | null;
  approved_by: string | null;
  approved_at: string | null;
  rows: TimesheetProjectRow[];
  daily_totals: Record<string, string>;
  total_hours: string;
  approved_leave_dates: string[];
  holidays: string[];
  fortnight_progress: FortnightProgressSummary;
}

export interface PendingApprovalItem {
  id: string;
  user_id: string;
  employee_code: string;
  employee_name: string;
  employee_email: string;
  period_code: string;
  week_start_date: string;
  week_end_date: string;
  total_hours: string;
  status: string;
  notes: string | null;
  submitted_at: string | null;
}

export interface LeaveBalanceItem {
  id: string;
  user_id: string;
  year: number;
  annual_days: string;
  casual_days: string;
  sick_days: string;
  total_days: string;
}

export interface LeaveRequestItem {
  id: string;
  user_id: string;
  employee_name: string | null;
  leave_type: "ANNUAL" | "CASUAL" | "SICK";
  start_date: string;
  end_date: string;
  total_days: string;
  reason: string;
  status: "PENDING" | "APPROVED" | "REJECTED" | "CANCELLED";
  reviewed_by: string | null;
}

export interface HolidayItem {
  id: string;
  holiday_date: string;
  name: string;
  is_optional: boolean;
}

export interface DailyHoursBarPoint {
  work_date: string;
  day_label: string;
  logged_hours: string;
  target_hours: string;
}

export interface RecentTimesheetItem {
  id: string;
  period_code: string;
  week_start_date: string;
  week_end_date: string;
  total_hours: string;
  status: string;
  submitted_at: string | null;
  approved_at: string | null;
}

export interface DashboardSummaryData {
  period: string;
  cycle_type: string;
  period_code: string;
  hours_logged: string;
  target_hours: string;
  pending_approvals: number;
  leave_balance: string;
  leave_balance_breakdown: {
    annual_days: string;
    casual_days: string;
    sick_days: string;
    total_days: string;
  };
  utilization_pct: string;
  daily_bar_chart: DailyHoursBarPoint[];
  upcoming_holidays: HolidayItem[];
  recent_timesheets: RecentTimesheetItem[];
}
