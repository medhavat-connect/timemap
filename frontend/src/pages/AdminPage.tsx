import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Briefcase, Plus, Shield, Sliders, Users } from "lucide-react";
import { extractApiErrorMessage } from "../api/client";
import {
  projectsApi,
  rolesApi,
  settingsApi,
  usersApi,
} from "../api/endpoints";
import type {
  ProjectItem,
  RoleItem,
  SystemSettingsItem,
  UserItem,
} from "../api/types";
import {
  NeuButton,
  NeuCard,
  NeuInput,
  NeuModal,
  NeuSelect,
  StatusBadge,
} from "../components";
import { useAuth } from "../context/AuthContext";
import { useLicense } from "../context/LicenseContext";
import {
  projectCreateSchema,
  roleCreateSchema,
  settingsUpdateSchema,
  userCreateSchema,
} from "../validation";

type AdminTab = "roles" | "users" | "projects" | "thresholds";

export function AdminPage() {
  const { hasPermission } = useAuth();
  const { setupStatus, refreshSetupStatus } = useLicense();

  const canManageRoles = hasPermission("roles:manage");
  const canManageUsers = hasPermission("users:manage");
  const canManageProjects = hasPermission("projects:manage");
  const canManageSettings = hasPermission("settings:manage");

  const [tab, setTab] = useState<AdminTab>("users");
  const [roles, setRoles] = useState<RoleItem[]>([]);
  const [permCatalog, setPermCatalog] = useState<string[]>([]);
  const [users, setUsers] = useState<UserItem[]>([]);
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [settings, setSettings] = useState<SystemSettingsItem | null>(null);

  const [roleModalOpen, setRoleModalOpen] = useState(false);
  const [newRoleName, setNewRoleName] = useState("");
  const [newRoleDesc, setNewRoleDesc] = useState("");
  const [newRolePerms, setNewRolePerms] = useState<string[]>([
    "dashboard:read",
    "timesheet:read",
    "timesheet:create",
  ]);

  const [userModalOpen, setUserModalOpen] = useState(false);
  const [uCode, setUCode] = useState("");
  const [uName, setUName] = useState("");
  const [uEmail, setUEmail] = useState("");
  const [uPassword, setUPassword] = useState("");
  const [uRoleId, setURoleId] = useState("");
  const [uManagerId, setUManagerId] = useState("");

  const [projModalOpen, setProjModalOpen] = useState(false);
  const [pCode, setPCode] = useState("");
  const [pName, setPName] = useState("");
  const [pClient, setPClient] = useState("");
  const [pBillable, setPBillable] = useState(true);

  const [assignProjId, setAssignProjId] = useState<string>("");
  const [assignUserId, setAssignUserId] = useState<string>("");

  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const loadAll = useCallback(async () => {
    setError(null);
    try {
      const [rolesData, catalogData, usersRes, projData, settingsData] =
        await Promise.all([
          rolesApi.list().catch(() => [] as RoleItem[]),
          rolesApi.getPermissionCatalog().catch(() => [] as string[]),
          usersApi.list({ per_page: 100 }).catch(() => ({ items: [] as UserItem[], meta: null })),
          projectsApi.list().catch(() => [] as ProjectItem[]),
          settingsApi.get().catch(() => null),
        ]);
      setRoles(rolesData);
      setPermCatalog(catalogData);
      setUsers(usersRes.items);
      setProjects(projData);
      setSettings(settingsData);
      if (rolesData.length > 0 && !uRoleId) {
        const emp = rolesData.find((r) => r.name === "Employee") ?? rolesData[0];
        setURoleId(emp.id);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  }, [uRoleId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleCreateRole(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const parsed = roleCreateSchema.safeParse({
      name: newRoleName,
      description: newRoleDesc || null,
      permissions: newRolePerms,
    });
    if (!parsed.success) {
      setError(parsed.error.issues[0]?.message ?? "Invalid role details.");
      return;
    }
    setSaving(true);
    try {
      await rolesApi.create(parsed.data);
      setRoleModalOpen(false);
      setNewRoleName("");
      setNewRoleDesc("");
      setInfo("Custom role created.");
      await loadAll();
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function handleToggleRolePermission(role: RoleItem, perm: string) {
    if (!canManageRoles || role.name === "Super Admin") return;
    setError(null);
    const exists = role.permissions.includes(perm);
    const updatedPerms = exists
      ? role.permissions.filter((p) => p !== perm)
      : [...role.permissions, perm];
    try {
      await rolesApi.update(role.id, { permissions: updatedPerms });
      await loadAll();
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  }

  async function handleCreateUser(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const parsed = userCreateSchema.safeParse({
      employee_code: uCode,
      full_name: uName,
      email: uEmail,
      password: uPassword,
      role_id: uRoleId,
      manager_id: uManagerId || null,
    });
    if (!parsed.success) {
      setError(parsed.error.issues[0]?.message ?? "Invalid user details.");
      return;
    }
    setSaving(true);
    try {
      await usersApi.create({
        employee_code: parsed.data.employee_code,
        full_name: parsed.data.full_name,
        email: parsed.data.email,
        password: parsed.data.password,
        role_id: parsed.data.role_id,
        manager_id: parsed.data.manager_id || null,
        annual_leave_days: parsed.data.annual_leave_days,
        casual_leave_days: parsed.data.casual_leave_days,
        sick_leave_days: parsed.data.sick_leave_days,
      });
      setUserModalOpen(false);
      setUCode("");
      setUName("");
      setUEmail("");
      setUPassword("");
      setInfo("User created.");
      await Promise.all([loadAll(), refreshSetupStatus()]);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function handleToggleUserActive(u: UserItem) {
    setError(null);
    try {
      await usersApi.update(u.id, { is_active: !u.is_active });
      setInfo(`User ${u.full_name} ${u.is_active ? "deactivated" : "reactivated"}.`);
      await Promise.all([loadAll(), refreshSetupStatus()]);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  }

  async function handleCreateProject(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const parsed = projectCreateSchema.safeParse({
      code: pCode,
      name: pName,
      client_name: pClient || null,
      is_billable: pBillable,
    });
    if (!parsed.success) {
      setError(parsed.error.issues[0]?.message ?? "Invalid project details.");
      return;
    }
    setSaving(true);
    try {
      await projectsApi.create(parsed.data);
      setProjModalOpen(false);
      setPCode("");
      setPName("");
      setPClient("");
      setInfo("Project created.");
      await loadAll();
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function handleAssignUserToProject(e: FormEvent) {
    e.preventDefault();
    if (!assignProjId || !assignUserId) return;
    setError(null);
    try {
      await projectsApi.assignUsers(assignProjId, [assignUserId]);
      setInfo("User assigned to project.");
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  }

  async function handleSaveSettings(e: FormEvent) {
    e.preventDefault();
    if (!settings) return;
    setError(null);
    setInfo(null);
    const parsed = settingsUpdateSchema.safeParse({
      company_name: settings.company_name,
      cycle_type: settings.cycle_type,
      daily_max_hours: Number(settings.daily_max_hours),
      weekly_target_hours: Number(settings.weekly_target_hours),
      overtime_allowed: settings.overtime_allowed,
      max_daily_hard_cap: Number(settings.max_daily_hard_cap),
      submission_deadline_day: settings.submission_deadline_day,
    });
    if (!parsed.success) {
      setError(parsed.error.issues[0]?.message ?? "Invalid threshold configuration.");
      return;
    }
    setSaving(true);
    try {
      const updated = await settingsApi.update({
        company_name: parsed.data.company_name,
        cycle_type: parsed.data.cycle_type,
        daily_max_hours: parsed.data.daily_max_hours.toFixed(2),
        weekly_target_hours: parsed.data.weekly_target_hours.toFixed(2),
        overtime_allowed: parsed.data.overtime_allowed,
        max_daily_hard_cap: parsed.data.max_daily_hard_cap.toFixed(2),
        submission_deadline_day: parsed.data.submission_deadline_day,
      });
      setSettings(updated);
      setInfo("Configurable thresholds saved successfully.");
      await refreshSetupStatus();
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1>Administration &amp; Thresholds</h1>
          <p className="mt-0.5 text-xs text-[#0B132B]/60">
            Manage dynamic RBAC roles, licensed user seats, client projects, and timesheet policy rules.
          </p>
        </div>
        {setupStatus?.license && (
          <div className="neu-card flex items-center gap-3 px-4 py-2 text-xs font-semibold">
            <span className="text-[#0B132B]/60">Licensed Seats:</span>
            <span className="font-bold text-[#1B3863] tabular-nums-metric">
              {setupStatus.license.active_users} / {setupStatus.license.max_users}
            </span>
            <StatusBadge status={setupStatus.license.status} />
          </div>
        )}
      </div>

      {/* Section Tabs */}
      <div className="flex flex-wrap gap-2.5">
        {[
          { key: "users" as const, label: "Users Directory", icon: Users },
          { key: "roles" as const, label: "Roles & Permissions", icon: Shield },
          { key: "projects" as const, label: "Projects", icon: Briefcase },
          { key: "thresholds" as const, label: "Thresholds & Cycle", icon: Sliders },
        ].map(({ key, label, icon: Icon }) => (
          <NeuButton
            key={key}
            variant={tab === key ? "primary" : "default"}
            onClick={() => setTab(key)}
          >
            <Icon className="h-4 w-4" />
            {label}
          </NeuButton>
        ))}
      </div>

      {error && (
        <div className="rounded-[12px] border border-[#FCA5A5] bg-[#FEE2E2] px-4 py-3 text-xs font-semibold text-[#991B1B]">
          {error}
        </div>
      )}
      {info && (
        <div className="rounded-[12px] border border-[#86EFAC] bg-[#DCFCE7] px-4 py-3 text-xs font-semibold text-[#166534]">
          {info}
        </div>
      )}

      {/* TAB 1: USERS */}
      {tab === "users" && (
        <NeuCard>
          <div className="mb-4 flex items-center justify-between">
            <h2>Organization Users</h2>
            {canManageUsers && (
              <NeuButton variant="primary" size="sm" onClick={() => setUserModalOpen(true)}>
                <Plus className="h-4 w-4" /> Add User
              </NeuButton>
            )}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-[#1B3863]/10 text-xs font-semibold text-[#0B132B]/60">
                  <th className="py-2 pr-3">Code</th>
                  <th className="py-2 pr-3">Full Name</th>
                  <th className="py-2 pr-3">Email</th>
                  <th className="py-2 pr-3">Role</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1B3863]/8">
                {users.map((u) => (
                  <tr key={u.id} className="hover:bg-white/45">
                    <td className="py-3 pr-3 font-semibold text-[#1B3863]">
                      {u.employee_code}
                    </td>
                    <td className="py-3 pr-3 font-semibold">{u.full_name}</td>
                    <td className="py-3 pr-3 text-xs text-[#0B132B]/70">{u.email}</td>
                    <td className="py-3 pr-3">
                      <span className="rounded-full bg-[#4A3AFF]/12 px-2.5 py-0.5 text-xs font-semibold text-[#4A3AFF]">
                        {u.role_name}
                      </span>
                    </td>
                    <td className="py-3 pr-3">
                      <StatusBadge status={u.is_active ? "ACTIVE" : "ARCHIVED"} />
                    </td>
                    <td className="py-3 text-right">
                      {canManageUsers && (
                        <NeuButton
                          size="sm"
                          variant="ghost"
                          onClick={() => handleToggleUserActive(u)}
                        >
                          {u.is_active ? "Deactivate" : "Reactivate"}
                        </NeuButton>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </NeuCard>
      )}

      {/* TAB 2: ROLES & PERMISSION MATRIX */}
      {tab === "roles" && (
        <NeuCard>
          <div className="mb-4 flex items-center justify-between">
            <h2>Dynamic Role-Permission Matrix</h2>
            {canManageRoles && (
              <NeuButton variant="primary" size="sm" onClick={() => setRoleModalOpen(true)}>
                <Plus className="h-4 w-4" /> Create Role
              </NeuButton>
            )}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#1B3863]/10 text-[#0B132B]/65">
                  <th className="py-2 pr-4">Permission</th>
                  {roles.map((r) => (
                    <th key={r.id} className="px-2 py-2 text-center font-bold text-[#1B3863]">
                      {r.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1B3863]/8">
                {permCatalog.map((perm) => (
                  <tr key={perm} className="hover:bg-white/45">
                    <td className="py-2 pr-4 font-mono text-[11px] font-semibold text-[#0B132B]">
                      {perm}
                    </td>
                    {roles.map((role) => {
                      const checked =
                        role.permissions.includes("*") ||
                        role.permissions.includes(perm);
                      const disabled = !canManageRoles || role.name === "Super Admin";
                      return (
                        <td key={role.id} className="px-2 py-2 text-center">
                          <input
                            type="checkbox"
                            checked={checked}
                            disabled={disabled}
                            onChange={() => handleToggleRolePermission(role, perm)}
                            className="h-4 w-4 cursor-pointer accent-[#1B3863] disabled:cursor-not-allowed"
                          />
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </NeuCard>
      )}

      {/* TAB 3: PROJECTS */}
      {tab === "projects" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <NeuCard className="lg:col-span-2">
            <div className="mb-4 flex items-center justify-between">
              <h2>Projects &amp; Client Codes</h2>
              {canManageProjects && (
                <NeuButton variant="primary" size="sm" onClick={() => setProjModalOpen(true)}>
                  <Plus className="h-4 w-4" /> New Project
                </NeuButton>
              )}
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-[#1B3863]/10 text-xs font-semibold text-[#0B132B]/60">
                    <th className="py-2 pr-3">Code</th>
                    <th className="py-2 pr-3">Name</th>
                    <th className="py-2 pr-3">Client</th>
                    <th className="py-2 pr-3">Billable</th>
                    <th className="py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1B3863]/8">
                  {projects.map((p) => (
                    <tr key={p.id}>
                      <td className="py-2.5 pr-3 font-bold text-[#1B3863]">{p.code}</td>
                      <td className="py-2.5 pr-3 font-semibold">{p.name}</td>
                      <td className="py-2.5 pr-3 text-xs text-[#0B132B]/65">
                        {p.client_name ?? "Internal"}
                      </td>
                      <td className="py-2.5 pr-3 text-xs">
                        {p.is_billable ? "Billable" : "Non-Billable"}
                      </td>
                      <td className="py-2.5">
                        <StatusBadge status={p.status} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </NeuCard>

          {canManageProjects && (
            <NeuCard>
              <h2 className="mb-3">Assign User to Project</h2>
              <form onSubmit={handleAssignUserToProject} className="space-y-4">
                <NeuSelect
                  label="Project"
                  value={assignProjId}
                  onChange={(e) => setAssignProjId(e.target.value)}
                  required
                >
                  <option value="">Select project...</option>
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.code} — {p.name}
                    </option>
                  ))}
                </NeuSelect>
                <NeuSelect
                  label="Employee"
                  value={assignUserId}
                  onChange={(e) => setAssignUserId(e.target.value)}
                  required
                >
                  <option value="">Select employee...</option>
                  {users.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.full_name} ({u.employee_code})
                    </option>
                  ))}
                </NeuSelect>
                <NeuButton type="submit" variant="primary" className="w-full">
                  Assign to Project
                </NeuButton>
              </form>
            </NeuCard>
          )}
        </div>
      )}

      {/* TAB 4: CONFIGURABLE THRESHOLDS */}
      {tab === "thresholds" && settings && (
        <NeuCard>
          <h2 className="mb-4">Configurable Work Policy &amp; Thresholds</h2>
          <form onSubmit={handleSaveSettings} className="space-y-5">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <NeuInput
                label="Company Name"
                value={settings.company_name}
                disabled={!canManageSettings}
                onChange={(e) =>
                  setSettings({ ...settings, company_name: e.target.value })
                }
              />
              <NeuSelect
                label="Timesheet Cycle"
                value={settings.cycle_type}
                disabled={!canManageSettings}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    cycle_type: e.target.value as "WEEKLY" | "FORTNIGHT",
                  })
                }
              >
                <option value="FORTNIGHT">FORTNIGHT (2 Weeks)</option>
                <option value="WEEKLY">WEEKLY (1 Week)</option>
              </NeuSelect>
              <NeuSelect
                label="Submission Deadline Day"
                value={settings.submission_deadline_day}
                disabled={!canManageSettings}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    submission_deadline_day: e.target.value as SystemSettingsItem["submission_deadline_day"],
                  })
                }
              >
                {[
                  "MONDAY",
                  "TUESDAY",
                  "WEDNESDAY",
                  "THURSDAY",
                  "FRIDAY",
                  "SATURDAY",
                  "SUNDAY",
                ].map((day) => (
                  <option key={day} value={day}>
                    {day}
                  </option>
                ))}
              </NeuSelect>
              <NeuInput
                label="Daily Target Hours"
                type="number"
                step="0.25"
                disabled={!canManageSettings}
                value={settings.daily_max_hours}
                onChange={(e) =>
                  setSettings({ ...settings, daily_max_hours: e.target.value })
                }
              />
              <NeuInput
                label="Weekly Target Hours"
                type="number"
                step="0.5"
                disabled={!canManageSettings}
                value={settings.weekly_target_hours}
                onChange={(e) =>
                  setSettings({ ...settings, weekly_target_hours: e.target.value })
                }
              />
              <NeuInput
                label="Max Daily Hard Cap"
                type="number"
                step="0.25"
                disabled={!canManageSettings}
                value={settings.max_daily_hard_cap}
                onChange={(e) =>
                  setSettings({ ...settings, max_daily_hard_cap: e.target.value })
                }
              />
            </div>

            <label className="flex cursor-pointer items-center gap-2.5 text-sm font-semibold text-[#0B132B]">
              <input
                type="checkbox"
                disabled={!canManageSettings}
                checked={settings.overtime_allowed}
                onChange={(e) =>
                  setSettings({ ...settings, overtime_allowed: e.target.checked })
                }
                className="h-4 w-4 accent-[#1B3863]"
              />
              Allow Overtime Above Daily / Weekly Target
            </label>

            {canManageSettings && (
              <div className="flex justify-end">
                <NeuButton type="submit" variant="primary" loading={saving}>
                  Save Thresholds
                </NeuButton>
              </div>
            )}
          </form>
        </NeuCard>
      )}

      {/* Create Role Modal */}
      <NeuModal
        open={roleModalOpen}
        onClose={() => setRoleModalOpen(false)}
        title="Create Custom Role"
      >
        <form onSubmit={handleCreateRole} className="space-y-4">
          <NeuInput
            label="Role Name"
            value={newRoleName}
            onChange={(e) => setNewRoleName(e.target.value)}
            placeholder="e.g. Project Lead"
            required
          />
          <NeuInput
            label="Description"
            value={newRoleDesc}
            onChange={(e) => setNewRoleDesc(e.target.value)}
            placeholder="Role summary"
          />
          <div className="max-h-44 space-y-1.5 overflow-y-auto rounded-[12px] bg-[#EEF1F7] p-3">
            {permCatalog.map((perm) => (
              <label key={perm} className="flex cursor-pointer items-center gap-2 text-xs">
                <input
                  type="checkbox"
                  checked={newRolePerms.includes(perm)}
                  onChange={(e) =>
                    setNewRolePerms((prev) =>
                      e.target.checked ? [...prev, perm] : prev.filter((p) => p !== perm)
                    )
                  }
                />
                <span className="font-mono">{perm}</span>
              </label>
            ))}
          </div>
          <div className="flex justify-end gap-2">
            <NeuButton onClick={() => setRoleModalOpen(false)}>Cancel</NeuButton>
            <NeuButton type="submit" variant="primary" loading={saving}>
              Create Role
            </NeuButton>
          </div>
        </form>
      </NeuModal>

      {/* Create User Modal */}
      <NeuModal
        open={userModalOpen}
        onClose={() => setUserModalOpen(false)}
        title="Add Organization User"
        subtitle="Enforces licensed max_users seat cap and 10-character strong password policy."
      >
        <form onSubmit={handleCreateUser} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <NeuInput
              label="Employee Code"
              value={uCode}
              onChange={(e) => setUCode(e.target.value)}
              placeholder="EMP-0010"
              required
            />
            <NeuInput
              label="Full Name"
              value={uName}
              onChange={(e) => setUName(e.target.value)}
              required
            />
          </div>
          <NeuInput
            label="Email"
            type="email"
            value={uEmail}
            onChange={(e) => setUEmail(e.target.value)}
            required
          />
          <NeuInput
            label="Initial Password"
            type="password"
            value={uPassword}
            onChange={(e) => setUPassword(e.target.value)}
            hint="Min 10 chars, 1 uppercase, 1 lowercase, 1 number, 1 special char"
            required
          />
          <div className="grid grid-cols-2 gap-3">
            <NeuSelect
              label="Role"
              value={uRoleId}
              onChange={(e) => setURoleId(e.target.value)}
              required
            >
              {roles.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </NeuSelect>
            <NeuSelect
              label="Reporting Manager (Optional)"
              value={uManagerId}
              onChange={(e) => setUManagerId(e.target.value)}
            >
              <option value="">None</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.full_name}
                </option>
              ))}
            </NeuSelect>
          </div>
          <div className="flex justify-end gap-2">
            <NeuButton onClick={() => setUserModalOpen(false)}>Cancel</NeuButton>
            <NeuButton type="submit" variant="primary" loading={saving}>
              Create User
            </NeuButton>
          </div>
        </form>
      </NeuModal>

      {/* Create Project Modal */}
      <NeuModal
        open={projModalOpen}
        onClose={() => setProjModalOpen(false)}
        title="New Project"
      >
        <form onSubmit={handleCreateProject} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <NeuInput
              label="Project Code"
              value={pCode}
              onChange={(e) => setPCode(e.target.value.toUpperCase())}
              placeholder="ATLAS"
              required
            />
            <NeuInput
              label="Project Name"
              value={pName}
              onChange={(e) => setPName(e.target.value)}
              placeholder="Project Atlas"
              required
            />
          </div>
          <NeuInput
            label="Client Name (Optional)"
            value={pClient}
            onChange={(e) => setPClient(e.target.value)}
          />
          <label className="flex cursor-pointer items-center gap-2 text-xs font-semibold">
            <input
              type="checkbox"
              checked={pBillable}
              onChange={(e) => setPBillable(e.target.checked)}
            />
            Billable Project
          </label>
          <div className="flex justify-end gap-2">
            <NeuButton onClick={() => setProjModalOpen(false)}>Cancel</NeuButton>
            <NeuButton type="submit" variant="primary" loading={saving}>
              Create Project
            </NeuButton>
          </div>
        </form>
      </NeuModal>
    </div>
  );
}
