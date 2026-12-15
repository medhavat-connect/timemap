import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  CalendarDays,
  CheckCircle2,
  Clock,
  TrendingUp,
} from "lucide-react";
import { extractApiErrorMessage } from "../api/client";
import { dashboardApi } from "../api/endpoints";
import type { DashboardSummaryData } from "../api/types";
import { NeuButton, NeuCard, StatusBadge } from "../components";
import { useAuth } from "../context/AuthContext";

export function DashboardPage() {
  const { user, hasAnyPermission } = useAuth();
  const [summary, setSummary] = useState<DashboardSummaryData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const isApprover = hasAnyPermission("timesheet:approve", "leave:approve");

  useEffect(() => {
    let active = true;
    dashboardApi
      .getSummary({ period: "current" })
      .then((data) => {
        if (active) setSummary(data);
      })
      .catch((err) => {
        if (active) setError(extractApiErrorMessage(err));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 xl:grid-cols-4">
        {[1, 2, 3, 4].map((n) => (
          <NeuCard key={n} className="h-32 animate-pulse">
            <div className="h-3 w-24 rounded bg-[#1B3863]/10" />
            <div className="mt-4 h-7 w-32 rounded bg-[#1B3863]/15" />
          </NeuCard>
        ))}
      </div>
    );
  }

  if (error || !summary) {
    return (
      <NeuCard className="border-[#FCA5A5] bg-[#FEE2E2]/60">
        <p className="text-sm font-semibold text-[#991B1B]">
          {error ?? "Unable to load dashboard summary."}
        </p>
      </NeuCard>
    );
  }

  const utilNum = Math.min(100, Math.max(0, Number(summary.utilization_pct)));
  const maxBarHours = Math.max(
    10,
    ...summary.daily_bar_chart.map((d) =>
      Math.max(Number(d.logged_hours), Number(d.target_hours))
    )
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1>Welcome back, {user?.full_name.split(" ")[0]}</h1>
          <p className="mt-0.5 text-sm text-[#0B132B]/60">
            Active Cycle: <span className="font-semibold text-[#1B3863]">{summary.period_code}</span> ({summary.cycle_type})
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Link to="/timesheets">
            <NeuButton variant="primary">
              Open Timesheet Grid
              <ArrowRight className="h-4 w-4" />
            </NeuButton>
          </Link>
        </div>
      </div>

      {/* 4-Card KPI Row */}
      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-4">
        <NeuCard>
          <div className="flex items-center justify-between">
            <span className="text-muted-label">Hours Logged</span>
            <div className="flex h-9 w-9 items-center justify-center rounded-[10px] bg-[#1B3863]/10 text-[#1B3863]">
              <Clock className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-[28px] font-bold leading-tight text-[#0B132B] tabular-nums-metric">
            {summary.hours_logged}
            <span className="ml-1.5 text-sm font-semibold text-[#0B132B]/50">
              / {summary.target_hours}h
            </span>
          </p>
          <p className="mt-1 text-xs text-[#0B132B]/55">{summary.cycle_type} cycle progress</p>
        </NeuCard>

        <NeuCard>
          <div className="flex items-center justify-between">
            <span className="text-muted-label">
              {isApprover ? "Pending Approvals" : "My Pending Items"}
            </span>
            <div className="flex h-9 w-9 items-center justify-center rounded-[10px] bg-[#4A3AFF]/12 text-[#4A3AFF]">
              <CheckCircle2 className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-[28px] font-bold leading-tight text-[#0B132B] tabular-nums-metric">
            {summary.pending_approvals}
          </p>
          <p className="mt-1 text-xs text-[#0B132B]/55">
            {isApprover ? (
              <Link to="/approvals" className="font-semibold text-[#4A3AFF] hover:underline">
                Review submissions queue →
              </Link>
            ) : (
              "Timesheets & leaves awaiting review"
            )}
          </p>
        </NeuCard>

        <NeuCard>
          <div className="flex items-center justify-between">
            <span className="text-muted-label">Leave Balance</span>
            <div className="flex h-9 w-9 items-center justify-center rounded-[10px] bg-[#00D2FF]/18 text-[#1B3863]">
              <CalendarDays className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-[28px] font-bold leading-tight text-[#0B132B] tabular-nums-metric">
            {summary.leave_balance}
            <span className="ml-1.5 text-sm font-semibold text-[#0B132B]/50">days</span>
          </p>
          <p className="mt-1 text-xs text-[#0B132B]/55 tabular-nums-metric">
            A: {summary.leave_balance_breakdown.annual_days} · C:{" "}
            {summary.leave_balance_breakdown.casual_days} · S:{" "}
            {summary.leave_balance_breakdown.sick_days}
          </p>
        </NeuCard>

        <NeuCard>
          <div className="flex items-center justify-between">
            <span className="text-muted-label">Utilization</span>
            <div className="flex h-9 w-9 items-center justify-center rounded-[10px] bg-[#DCFCE7] text-[#166534]">
              <TrendingUp className="h-4 w-4" />
            </div>
          </div>
          <p className="mt-3 text-[28px] font-bold leading-tight text-[#0B132B] tabular-nums-metric">
            {summary.utilization_pct}%
          </p>
          <div className="neu-progress-track mt-2.5 h-2 w-full overflow-hidden">
            <div
              className="h-full rounded-full bg-gradient-to-r from-[#4A3AFF] to-[#00D2FF] transition-all"
              style={{ width: `${utilNum}%` }}
            />
          </div>
        </NeuCard>
      </div>

      {/* Middle Row: Daily Hours Bar Chart + Upcoming Holidays */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <NeuCard className="lg:col-span-2">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2>Daily Logged vs. Target Hours</h2>
              <p className="text-xs text-[#0B132B]/55">Current week Mon–Sun breakdown</p>
            </div>
            <div className="flex items-center gap-4 text-xs font-medium text-[#0B132B]/70">
              <span className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#1B3863]" /> Logged
              </span>
              <span className="flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-sm bg-[#00D2FF]/50" /> Target
              </span>
            </div>
          </div>

          <div className="grid h-56 grid-cols-7 items-end gap-3 pt-4">
            {summary.daily_bar_chart.map((point) => {
              const logged = Number(point.logged_hours);
              const target = Number(point.target_hours);
              const loggedPct = Math.round((logged / maxBarHours) * 100);
              const targetPct = Math.round((target / maxBarHours) * 100);

              return (
                <div key={point.work_date} className="flex h-full flex-col items-center justify-end gap-2">
                  <span className="text-[11px] font-semibold text-[#0B132B]/75 tabular-nums-metric">
                    {logged.toFixed(1)}h
                  </span>
                  <div className="flex h-40 w-full items-end justify-center gap-1.5">
                    <div
                      title={`Logged: ${point.logged_hours}h`}
                      className="w-4 rounded-t-[6px] bg-gradient-to-t from-[#1B3863] to-[#4A3AFF] transition-all"
                      style={{ height: `${Math.max(4, loggedPct)}%` }}
                    />
                    <div
                      title={`Target: ${point.target_hours}h`}
                      className="w-3 rounded-t-[6px] bg-[#00D2FF]/45 transition-all"
                      style={{ height: `${target > 0 ? Math.max(4, targetPct) : 0}%` }}
                    />
                  </div>
                  <span className="text-xs font-semibold text-[#0B132B]/70">
                    {point.day_label}
                  </span>
                </div>
              );
            })}
          </div>
        </NeuCard>

        <NeuCard>
          <div className="mb-4 flex items-center justify-between">
            <h2>Upcoming Holidays</h2>
            <Link to="/leaves" className="text-xs font-semibold text-[#4A3AFF] hover:underline">
              Full Calendar
            </Link>
          </div>
          {summary.upcoming_holidays.length === 0 ? (
            <p className="py-8 text-center text-xs text-[#0B132B]/50">
              No upcoming holidays scheduled.
            </p>
          ) : (
            <ul className="space-y-3">
              {summary.upcoming_holidays.map((hol) => (
                <li
                  key={hol.id}
                  className="neu-inset flex items-center justify-between rounded-[12px] px-3.5 py-2.5"
                >
                  <div>
                    <p className="text-sm font-semibold text-[#0B132B]">{hol.name}</p>
                    <p className="text-xs text-[#0B132B]/55 tabular-nums-metric">
                      {hol.holiday_date}
                    </p>
                  </div>
                  {hol.is_optional && (
                    <span className="rounded-full bg-[#4A3AFF]/12 px-2 py-0.5 text-[11px] font-semibold text-[#4A3AFF]">
                      Optional
                    </span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </NeuCard>
      </div>

      {/* Recent Timesheets Table */}
      <NeuCard>
        <div className="mb-4 flex items-center justify-between">
          <h2>Recent Timesheets</h2>
          <Link to="/timesheets" className="text-xs font-semibold text-[#1B3863] hover:underline">
            View Grid →
          </Link>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-[#1B3863]/10 text-xs font-semibold text-[#0B132B]/60">
                <th className="py-2.5 pr-4">Period ID</th>
                <th className="py-2.5 pr-4">Date Range</th>
                <th className="py-2.5 pr-4">Total Hours</th>
                <th className="py-2.5 pr-4">Status</th>
                <th className="py-2.5 text-right">Submitted</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1B3863]/8">
              {summary.recent_timesheets.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-xs text-[#0B132B]/50">
                    No timesheets logged yet. Open the Timesheet Grid to get started.
                  </td>
                </tr>
              ) : (
                summary.recent_timesheets.map((ts) => (
                  <tr key={ts.id} className="hover:bg-white/50">
                    <td className="py-3 pr-4 font-semibold text-[#1B3863]">
                      {ts.period_code}
                    </td>
                    <td className="py-3 pr-4 tabular-nums-metric text-[#0B132B]/80">
                      {ts.week_start_date} – {ts.week_end_date}
                    </td>
                    <td className="py-3 pr-4 font-semibold tabular-nums-metric">
                      {ts.total_hours}h
                    </td>
                    <td className="py-3 pr-4">
                      <StatusBadge status={ts.status} />
                    </td>
                    <td className="py-3 text-right text-xs text-[#0B132B]/60 tabular-nums-metric">
                      {ts.submitted_at ? ts.submitted_at.slice(0, 10) : "—"}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </NeuCard>
    </div>
  );
}
