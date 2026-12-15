import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  CalendarPlus,
  ChevronLeft,
  ChevronRight,
  Plus,
  Trash2,
} from "lucide-react";
import { extractApiErrorMessage } from "../api/client";
import { holidaysApi, leavesApi } from "../api/endpoints";
import type {
  HolidayItem,
  LeaveBalanceItem,
  LeaveRequestItem,
} from "../api/types";
import {
  NeuButton,
  NeuCard,
  NeuInput,
  NeuModal,
  NeuSelect,
  NeuTextarea,
  StatusBadge,
} from "../components";
import { useAuth } from "../context/AuthContext";
import { holidayCreateSchema, leaveRequestSchema } from "../validation";

export function LeaveHolidaysPage() {
  const { hasPermission } = useAuth();
  const canApproveLeave = hasPermission("leave:approve");
  const canManageHolidays = hasPermission("holidays:manage");

  const [balance, setBalance] = useState<LeaveBalanceItem | null>(null);
  const [myRequests, setMyRequests] = useState<LeaveRequestItem[]>([]);
  const [teamRequests, setTeamRequests] = useState<LeaveRequestItem[]>([]);
  const [holidays, setHolidays] = useState<HolidayItem[]>([]);
  const [activeTab, setActiveTab] = useState<"mine" | "team">("mine");

  const now = new Date();
  const [calYear, setCalYear] = useState(now.getFullYear());
  const [calMonth, setCalMonth] = useState(now.getMonth()); // 0..11

  const [applyOpen, setApplyOpen] = useState(false);
  const [leaveType, setLeaveType] = useState<"ANNUAL" | "CASUAL" | "SICK">("ANNUAL");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [reason, setReason] = useState("");

  const [holDate, setHolDate] = useState("");
  const [holName, setHolName] = useState("");
  const [holOptional, setHolOptional] = useState(false);

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [bal, mine, hols] = await Promise.all([
        leavesApi.getBalances(),
        leavesApi.getRequests({ scope: "mine" }),
        holidaysApi.list(),
      ]);
      setBalance(bal);
      setMyRequests(mine);
      setHolidays(hols);

      if (canApproveLeave) {
        const team = await leavesApi.getRequests({ scope: "team" });
        setTeamRequests(team);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [canApproveLeave]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  async function handleApplyLeave(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setInfo(null);
    const parsed = leaveRequestSchema.safeParse({
      leave_type: leaveType,
      start_date: startDate,
      end_date: endDate,
      reason,
    });
    if (!parsed.success) {
      setError(parsed.error.issues[0]?.message ?? "Invalid leave request.");
      return;
    }

    setSubmitting(true);
    try {
      await leavesApi.createRequest(parsed.data);
      setApplyOpen(false);
      setStartDate("");
      setEndDate("");
      setReason("");
      setInfo("Leave request submitted for approval.");
      await loadData();
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCancelLeave(id: string) {
    setError(null);
    try {
      await leavesApi.cancelRequest(id);
      setInfo("Leave request cancelled.");
      await loadData();
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  }

  async function handleReviewLeave(id: string, decision: "APPROVED" | "REJECTED") {
    setError(null);
    try {
      await leavesApi.reviewRequest(id, decision);
      setInfo(`Leave request ${decision.toLowerCase()}.`);
      await loadData();
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  }

  async function handleAddHoliday(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const parsed = holidayCreateSchema.safeParse({
      holiday_date: holDate,
      name: holName,
      is_optional: holOptional,
    });
    if (!parsed.success) {
      setError(parsed.error.issues[0]?.message ?? "Invalid holiday details.");
      return;
    }
    setSubmitting(true);
    try {
      await holidaysApi.create(parsed.data);
      setHolDate("");
      setHolName("");
      setHolOptional(false);
      setInfo("Holiday added to company calendar.");
      await loadData();
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDeleteHoliday(id: string) {
    setError(null);
    try {
      await holidaysApi.remove(id);
      setInfo("Holiday removed.");
      await loadData();
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  }

  // Monthly calendar cells
  const calendarDays = useMemo(() => {
    const firstOfMonth = new Date(Date.UTC(calYear, calMonth, 1));
    const startWeekday = (firstOfMonth.getUTCDay() + 6) % 7; // Mon=0..Sun=6
    const daysInMonth = new Date(Date.UTC(calYear, calMonth + 1, 0)).getUTCDate();

    const holMap = new Map<string, HolidayItem>();
    for (const h of holidays) holMap.set(h.holiday_date, h);

    const leaveDateStatus = new Map<string, string>();
    for (const r of myRequests) {
      if (r.status === "APPROVED" || r.status === "PENDING") {
        const [sy, sm, sd] = r.start_date.split("-").map(Number);
        const [ey, em, ed] = r.end_date.split("-").map(Number);
        const cur = new Date(Date.UTC(sy, sm - 1, sd));
        const end = new Date(Date.UTC(ey, em - 1, ed));
        while (cur <= end) {
          const iso = cur.toISOString().slice(0, 10);
          if (!leaveDateStatus.has(iso) || r.status === "APPROVED") {
            leaveDateStatus.set(iso, r.status);
          }
          cur.setUTCDate(cur.getUTCDate() + 1);
        }
      }
    }

    const cells: Array<{
      iso: string | null;
      day: number | null;
      holiday?: HolidayItem;
      leaveStatus?: string;
    }> = [];

    for (let i = 0; i < startWeekday; i++) {
      cells.push({ iso: null, day: null });
    }
    for (let d = 1; d <= daysInMonth; d++) {
      const iso = `${calYear}-${String(calMonth + 1).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
      cells.push({
        iso,
        day: d,
        holiday: holMap.get(iso),
        leaveStatus: leaveDateStatus.get(iso),
      });
    }
    return cells;
  }, [calYear, calMonth, holidays, myRequests]);

  const monthTitle = new Date(Date.UTC(calYear, calMonth, 1)).toLocaleString("en-US", {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });

  const displayedRequests = activeTab === "team" ? teamRequests : myRequests;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1>Leave &amp; Holidays</h1>
          <p className="mt-0.5 text-xs text-[#0B132B]/60">
            Weekends and company holidays are automatically excluded from leave calculations.
          </p>
        </div>
        <NeuButton variant="primary" onClick={() => setApplyOpen(true)}>
          <CalendarPlus className="h-4 w-4" />
          Apply Leave
        </NeuButton>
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

      {/* Leave Balance Cards */}
      <div className="grid grid-cols-1 gap-5 sm:grid-cols-3">
        {[
          {
            label: "Annual Leave",
            value: balance?.annual_days ?? "0.0",
            accent: "bg-[#1B3863]",
          },
          {
            label: "Casual Leave",
            value: balance?.casual_days ?? "0.0",
            accent: "bg-[#4A3AFF]",
          },
          {
            label: "Sick Leave",
            value: balance?.sick_days ?? "0.0",
            accent: "bg-[#00D2FF]",
          },
        ].map((card) => (
          <NeuCard key={card.label}>
            <div className="flex items-center justify-between">
              <span className="text-muted-label">{card.label}</span>
              <span className={`h-2.5 w-2.5 rounded-full ${card.accent}`} />
            </div>
            <p className="mt-3 text-[28px] font-bold text-[#0B132B] tabular-nums-metric">
              {loading ? "—" : card.value}
              <span className="ml-1.5 text-sm font-semibold text-[#0B132B]/50">days</span>
            </p>
          </NeuCard>
        ))}
      </div>

      {/* Main Split: Leave Requests Table + Interactive Monthly Calendar */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">
        <NeuCard className="xl:col-span-3">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h2>Leave Requests</h2>
            {canApproveLeave && (
              <div className="flex gap-2">
                <NeuButton
                  size="sm"
                  variant={activeTab === "mine" ? "primary" : "default"}
                  onClick={() => setActiveTab("mine")}
                >
                  My Requests ({myRequests.length})
                </NeuButton>
                <NeuButton
                  size="sm"
                  variant={activeTab === "team" ? "primary" : "default"}
                  onClick={() => setActiveTab("team")}
                >
                  Team Review ({teamRequests.filter((r) => r.status === "PENDING").length})
                </NeuButton>
              </div>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-[#1B3863]/10 text-xs font-semibold text-[#0B132B]/60">
                  {activeTab === "team" && <th className="py-2 pr-3">Employee</th>}
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">From – To</th>
                  <th className="py-2 pr-3">Days</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1B3863]/8">
                {displayedRequests.length === 0 ? (
                  <tr>
                    <td
                      colSpan={activeTab === "team" ? 6 : 5}
                      className="py-8 text-center text-xs text-[#0B132B]/50"
                    >
                      No leave requests found.
                    </td>
                  </tr>
                ) : (
                  displayedRequests.map((req) => (
                    <tr key={req.id} className="hover:bg-white/45">
                      {activeTab === "team" && (
                        <td className="py-3 pr-3 font-semibold">{req.employee_name ?? "—"}</td>
                      )}
                      <td className="py-3 pr-3 font-semibold text-[#1B3863]">
                        {req.leave_type}
                      </td>
                      <td className="py-3 pr-3 text-xs tabular-nums-metric">
                        {req.start_date} → {req.end_date}
                      </td>
                      <td className="py-3 pr-3 font-semibold tabular-nums-metric">
                        {req.total_days}
                      </td>
                      <td className="py-3 pr-3">
                        <StatusBadge status={req.status} />
                      </td>
                      <td className="py-3 text-right">
                        {activeTab === "team" && req.status === "PENDING" ? (
                          <div className="inline-flex gap-1.5">
                            <NeuButton
                              size="sm"
                              variant="primary"
                              onClick={() => handleReviewLeave(req.id, "APPROVED")}
                            >
                              Approve
                            </NeuButton>
                            <NeuButton
                              size="sm"
                              variant="danger"
                              onClick={() => handleReviewLeave(req.id, "REJECTED")}
                            >
                              Reject
                            </NeuButton>
                          </div>
                        ) : req.status === "PENDING" || req.status === "APPROVED" ? (
                          <NeuButton
                            size="sm"
                            variant="ghost"
                            onClick={() => handleCancelLeave(req.id)}
                          >
                            Cancel
                          </NeuButton>
                        ) : (
                          <span className="text-xs text-[#0B132B]/40">—</span>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </NeuCard>

        {/* Interactive Monthly Calendar + Holidays */}
        <div className="space-y-6 xl:col-span-2">
          <NeuCard>
            <div className="mb-4 flex items-center justify-between">
              <h2>{monthTitle}</h2>
              <div className="flex gap-1.5">
                <NeuButton
                  size="sm"
                  onClick={() => {
                    if (calMonth === 0) {
                      setCalMonth(11);
                      setCalYear((y) => y - 1);
                    } else {
                      setCalMonth((m) => m - 1);
                    }
                  }}
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                </NeuButton>
                <NeuButton
                  size="sm"
                  onClick={() => {
                    if (calMonth === 11) {
                      setCalMonth(0);
                      setCalYear((y) => y + 1);
                    } else {
                      setCalMonth((m) => m + 1);
                    }
                  }}
                >
                  <ChevronRight className="h-3.5 w-3.5" />
                </NeuButton>
              </div>
            </div>

            <div className="grid grid-cols-7 gap-1 text-center text-[11px] font-semibold text-[#0B132B]/55">
              {["M", "T", "W", "T", "F", "S", "S"].map((d, i) => (
                <div key={i} className="py-1">
                  {d}
                </div>
              ))}
            </div>
            <div className="mt-1 grid grid-cols-7 gap-1.5">
              {calendarDays.map((cell, idx) => {
                if (!cell.day) return <div key={idx} className="h-9" />;
                let cellStyle = "bg-[#EEF1F7] text-[#0B132B]";
                if (cell.holiday) {
                  cellStyle = "bg-[#EDE9FE] text-[#4A3AFF] font-bold border border-[#4A3AFF]/30";
                } else if (cell.leaveStatus === "APPROVED") {
                  cellStyle = "bg-[#DCFCE7] text-[#166534] font-bold border border-[#86EFAC]";
                } else if (cell.leaveStatus === "PENDING") {
                  cellStyle = "bg-[#FEF3C7] text-[#92400E] font-bold border border-[#FCD34D]";
                }
                return (
                  <div
                    key={cell.iso}
                    title={
                      cell.holiday
                        ? `Holiday: ${cell.holiday.name}`
                        : cell.leaveStatus
                        ? `Leave: ${cell.leaveStatus}`
                        : cell.iso ?? ""
                    }
                    className={`flex h-9 items-center justify-center rounded-[8px] text-xs tabular-nums-metric ${cellStyle}`}
                  >
                    {cell.day}
                  </div>
                );
              })}
            </div>

            <div className="mt-4 flex flex-wrap gap-3 text-[11px] font-medium text-[#0B132B]/65">
              <span className="flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded bg-[#4A3AFF]" /> Holiday
              </span>
              <span className="flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded bg-[#166534]" /> Approved Leave
              </span>
              <span className="flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded bg-[#92400E]" /> Pending Leave
              </span>
            </div>
          </NeuCard>

          <NeuCard>
            <h2 className="mb-3">Company Holidays</h2>
            <ul className="mb-4 max-h-48 space-y-2 overflow-y-auto">
              {holidays.map((h) => (
                <li
                  key={h.id}
                  className="neu-inset flex items-center justify-between rounded-[10px] px-3 py-2 text-xs"
                >
                  <div>
                    <p className="font-semibold text-[#0B132B]">{h.name}</p>
                    <p className="text-[#0B132B]/55 tabular-nums-metric">{h.holiday_date}</p>
                  </div>
                  {canManageHolidays && (
                    <button
                      type="button"
                      onClick={() => handleDeleteHoliday(h.id)}
                      className="rounded p-1 text-[#991B1B] hover:bg-[#FEE2E2] cursor-pointer"
                      aria-label={`Delete ${h.name}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </li>
              ))}
            </ul>

            {canManageHolidays && (
              <form
                onSubmit={handleAddHoliday}
                className="space-y-3 border-t border-[#1B3863]/10 pt-3"
              >
                <p className="text-xs font-bold text-[#1B3863]">Add Holiday</p>
                <div className="grid grid-cols-2 gap-2">
                  <NeuInput
                    type="date"
                    value={holDate}
                    onChange={(e) => setHolDate(e.target.value)}
                    required
                  />
                  <NeuInput
                    placeholder="Holiday name"
                    value={holName}
                    onChange={(e) => setHolName(e.target.value)}
                    required
                  />
                </div>
                <div className="flex items-center justify-between">
                  <label className="flex cursor-pointer items-center gap-2 text-xs">
                    <input
                      type="checkbox"
                      checked={holOptional}
                      onChange={(e) => setHolOptional(e.target.checked)}
                    />
                    Optional Holiday
                  </label>
                  <NeuButton type="submit" size="sm" variant="primary" loading={submitting}>
                    <Plus className="h-3.5 w-3.5" /> Add
                  </NeuButton>
                </div>
              </form>
            )}
          </NeuCard>
        </div>
      </div>

      {/* Apply Leave Modal */}
      <NeuModal
        open={applyOpen}
        onClose={() => setApplyOpen(false)}
        title="Apply for Leave"
        subtitle="Weekends and scheduled company holidays are automatically excluded."
      >
        <form onSubmit={handleApplyLeave} className="space-y-4">
          <NeuSelect
            label="Leave Type"
            value={leaveType}
            onChange={(e) =>
              setLeaveType(e.target.value as "ANNUAL" | "CASUAL" | "SICK")
            }
          >
            <option value="ANNUAL">Annual ({balance?.annual_days ?? "0.0"}d available)</option>
            <option value="CASUAL">Casual ({balance?.casual_days ?? "0.0"}d available)</option>
            <option value="SICK">Sick ({balance?.sick_days ?? "0.0"}d available)</option>
          </NeuSelect>
          <div className="grid grid-cols-2 gap-3">
            <NeuInput
              label="Start Date"
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              required
            />
            <NeuInput
              label="End Date"
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              required
            />
          </div>
          <NeuTextarea
            label="Reason"
            rows={3}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Brief note for your manager..."
            required
          />
          <div className="flex justify-end gap-2 pt-2">
            <NeuButton onClick={() => setApplyOpen(false)}>Cancel</NeuButton>
            <NeuButton type="submit" variant="primary" loading={submitting}>
              Submit Leave Request
            </NeuButton>
          </div>
        </form>
      </NeuModal>
    </div>
  );
}
