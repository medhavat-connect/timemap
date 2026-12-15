import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  Lock,
  Save,
  Send,
} from "lucide-react";
import { extractApiErrorMessage } from "../api/client";
import { settingsApi, timesheetsApi } from "../api/endpoints";
import type { SystemSettingsItem, TimesheetGridData } from "../api/types";
import { NeuButton, NeuCard, NeuTextarea, StatusBadge } from "../components";
import { quarterHourSchema } from "../validation";

function shiftIsoDate(isoDate: string, deltaDays: number): string {
  const [y, m, d] = isoDate.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + deltaDays));
  return dt.toISOString().slice(0, 10);
}

const DAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function TimesheetPage() {
  const [weekStart, setWeekStart] = useState<string | undefined>(undefined);
  const [grid, setGrid] = useState<TimesheetGridData | null>(null);
  const [settings, setSettings] = useState<SystemSettingsItem | null>(null);
  // Local mutable matrix: `${project_id}::${isoDate}` -> string value
  const [cellValues, setCellValues] = useState<Record<string, string>>({});
  const [notes, setNotes] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const loadTimesheet = useCallback(async (targetWeekStart?: string) => {
    setLoading(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const [tsData, sysSettings] = await Promise.all([
        timesheetsApi.getWeek(targetWeekStart),
        settingsApi.get(),
      ]);
      setGrid(tsData);
      setSettings(sysSettings);
      setNotes(tsData.notes ?? "");

      const nextCells: Record<string, string> = {};
      for (const row of tsData.rows) {
        for (const [d, val] of Object.entries(row.daily_hours)) {
          nextCells[`${row.project_id}::${d}`] = Number(val) === 0 ? "" : val;
        }
      }
      setCellValues(nextCells);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadTimesheet(weekStart);
  }, [weekStart, loadTimesheet]);

  const weekDates = useMemo(() => {
    if (!grid) return [];
    return Object.keys(grid.daily_totals).sort();
  }, [grid]);

  const approvedLeaveSet = useMemo(
    () => new Set(grid?.approved_leave_dates ?? []),
    [grid]
  );
  const holidaySet = useMemo(() => new Set(grid?.holidays ?? []), [grid]);

  const isLocked = grid?.status === "PENDING" || grid?.status === "APPROVED";
  const maxDailyHardCap = Number(settings?.max_daily_hard_cap ?? 16);

  // Live auto-calculated Row Totals, Daily Totals, and Grand Weekly Total
  const { rowTotals, dailyTotals, grandTotal, dailyCapViolations } = useMemo(() => {
    const rTotals: Record<string, number> = {};
    const dTotals: Record<string, number> = {};
    for (const d of weekDates) dTotals[d] = 0;

    if (grid) {
      for (const row of grid.rows) {
        let sum = 0;
        for (const d of weekDates) {
          const raw = cellValues[`${row.project_id}::${d}`] ?? "";
          const num = raw.trim() === "" ? 0 : Number(raw);
          const safe = Number.isFinite(num) && num >= 0 ? num : 0;
          sum += safe;
          dTotals[d] = (dTotals[d] ?? 0) + safe;
        }
        rTotals[row.project_id] = sum;
      }
    }

    const total = Object.values(dTotals).reduce((acc, v) => acc + v, 0);
    const violations = new Set<string>();
    for (const [d, sum] of Object.entries(dTotals)) {
      if (sum > maxDailyHardCap) violations.add(d);
    }
    return {
      rowTotals: rTotals,
      dailyTotals: dTotals,
      grandTotal: total,
      dailyCapViolations: violations,
    };
  }, [grid, weekDates, cellValues, maxDailyHardCap]);

  function buildValidatedEntries() {
    if (!grid) return null;
    const entries: Array<{
      project_id: string;
      work_date: string;
      hours: string;
    }> = [];

    for (const row of grid.rows) {
      for (const d of weekDates) {
        const raw = (cellValues[`${row.project_id}::${d}`] ?? "").trim();
        if (raw === "") continue;
        const parsed = quarterHourSchema.safeParse(raw);
        if (!parsed.success) {
          setError(
            `${row.project_code} on ${d}: ${parsed.error.issues[0]?.message ?? "Invalid hours."}`
          );
          return null;
        }
        if (parsed.data > 0 && approvedLeaveSet.has(d)) {
          setError(`Cannot log hours on approved leave date ${d}.`);
          return null;
        }
        entries.push({
          project_id: row.project_id,
          work_date: d,
          hours: parsed.data.toFixed(2),
        });
      }
    }

    if (dailyCapViolations.size > 0) {
      const badDate = Array.from(dailyCapViolations)[0];
      setError(
        `Daily total on ${badDate} exceeds hard cap of ${maxDailyHardCap.toFixed(2)} hours.`
      );
      return null;
    }

    return entries;
  }

  async function handleSaveDraft() {
    if (!grid || isLocked) return;
    setError(null);
    setSuccessMsg(null);
    const entries = buildValidatedEntries();
    if (!entries) return;

    setSaving(true);
    try {
      const updated = await timesheetsApi.saveDraft(grid.id, {
        entries,
        notes: notes.trim() || null,
      });
      setGrid(updated);
      setSuccessMsg("Draft saved successfully.");
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function handleSubmit() {
    if (!grid || isLocked) return;
    setError(null);
    setSuccessMsg(null);
    const entries = buildValidatedEntries();
    if (!entries) return;

    setSubmitting(true);
    try {
      await timesheetsApi.saveDraft(grid.id, {
        entries,
        notes: notes.trim() || null,
      });
      const submitted = await timesheetsApi.submit(grid.id);
      setGrid(submitted);
      setSuccessMsg("Timesheet submitted for approval and locked.");
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  if (loading || !grid) {
    return (
      <NeuCard className="h-64 animate-pulse">
        <p className="text-sm text-[#0B132B]/55">Loading timesheet grid...</p>
      </NeuCard>
    );
  }

  const fp = grid.fortnight_progress;
  const progressPct = Math.min(100, Math.max(0, Number(fp.progress_pct)));

  return (
    <div className="space-y-6">
      {/* Header & Period Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <h1>Weekly Timesheet Grid</h1>
            <StatusBadge status={grid.status} />
          </div>
          <p className="mt-0.5 text-xs text-[#0B132B]/60">
            Period <span className="font-semibold text-[#1B3863]">{grid.period_code}</span> ·{" "}
            0.25h increments · Max daily hard cap: {maxDailyHardCap.toFixed(2)}h
          </p>
        </div>

        <div className="flex items-center gap-2">
          <NeuButton
            size="sm"
            onClick={() => setWeekStart(shiftIsoDate(grid.week_start_date, -7))}
            aria-label="Previous week"
          >
            <ChevronLeft className="h-4 w-4" />
          </NeuButton>
          <div className="neu-card px-4 py-2 text-xs font-bold text-[#1B3863] tabular-nums-metric">
            {grid.week_start_date} – {grid.week_end_date}
          </div>
          <NeuButton
            size="sm"
            onClick={() => setWeekStart(shiftIsoDate(grid.week_start_date, 7))}
            aria-label="Next week"
          >
            <ChevronRight className="h-4 w-4" />
          </NeuButton>
        </div>
      </div>

      {/* Fortnight Progress Bar */}
      <NeuCard padding="sm">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-semibold">
          <span className="text-[#0B132B]/70">
            {fp.cycle_type === "FORTNIGHT" ? "Fortnight Progress" : "Weekly Progress"} ({fp.period_code})
          </span>
          <span className="text-[#1B3863] tabular-nums-metric">
            {fp.combined_hours} / {fp.target_hours} Hours ({fp.progress_pct}%)
          </span>
        </div>
        <div className="neu-progress-track mt-2.5 h-3 w-full overflow-hidden">
          <div
            className="h-full rounded-full bg-gradient-to-r from-[#1B3863] via-[#4A3AFF] to-[#00D2FF] transition-all duration-300"
            style={{ width: `${progressPct}%` }}
          />
        </div>
      </NeuCard>

      {/* Adjustment Comment Banner */}
      {grid.status === "ADJUSTMENT_REQUESTED" && grid.adjustment_comment && (
        <div className="flex items-start gap-3 rounded-[14px] border border-[#4A3AFF]/30 bg-[#EDE9FE] px-4 py-3.5 text-[#4A3AFF]">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            <p className="text-xs font-bold uppercase tracking-wide">
              Manager Requested Adjustments
            </p>
            <p className="mt-0.5 text-sm font-medium text-[#0B132B]">
              {grid.adjustment_comment}
            </p>
          </div>
        </div>
      )}

      {isLocked && (
        <div className="flex items-center gap-2.5 rounded-[12px] border border-[#1B3863]/15 bg-[#EEF1F7] px-4 py-2.5 text-xs font-semibold text-[#1B3863]">
          <Lock className="h-4 w-4" />
          Timesheet is locked ({grid.status}) and read-only.
        </div>
      )}

      {error && (
        <div className="rounded-[12px] border border-[#FCA5A5] bg-[#FEE2E2] px-4 py-3 text-xs font-semibold text-[#991B1B]">
          {error}
        </div>
      )}
      {successMsg && (
        <div className="rounded-[12px] border border-[#86EFAC] bg-[#DCFCE7] px-4 py-3 text-xs font-semibold text-[#166534]">
          {successMsg}
        </div>
      )}

      {/* Interactive Time Matrix */}
      <NeuCard padding="none" className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[780px] text-left text-sm">
            <thead>
              <tr className="border-b border-[#1B3863]/10 bg-[#EEF1F7]/65 text-xs font-semibold text-[#0B132B]/70">
                <th className="px-5 py-3.5">Project / Activity</th>
                {weekDates.map((d, idx) => (
                  <th key={d} className="px-2 py-3.5 text-center">
                    <div>{DAY_SHORT[idx] ?? d}</div>
                    <div className="text-[11px] font-normal text-[#0B132B]/50 tabular-nums-metric">
                      {d.slice(5)}
                    </div>
                    {approvedLeaveSet.has(d) && (
                      <span className="mt-0.5 inline-block rounded bg-[#DCFCE7] px-1.5 text-[10px] font-bold text-[#166534]">
                        Leave
                      </span>
                    )}
                    {holidaySet.has(d) && (
                      <span className="mt-0.5 inline-block rounded bg-[#4A3AFF]/15 px-1.5 text-[10px] font-bold text-[#4A3AFF]">
                        Holiday
                      </span>
                    )}
                  </th>
                ))}
                <th className="px-4 py-3.5 text-right">Row Total</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1B3863]/8">
              {grid.rows.length === 0 ? (
                <tr>
                  <td
                    colSpan={weekDates.length + 2}
                    className="px-5 py-10 text-center text-xs text-[#0B132B]/55"
                  >
                    No projects assigned to your account yet. Ask your Client Admin to assign a project.
                  </td>
                </tr>
              ) : (
                grid.rows.map((row) => (
                  <tr key={row.project_id} className="hover:bg-white/45">
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-2">
                        <span className="rounded bg-[#1B3863]/10 px-2 py-0.5 text-[11px] font-bold text-[#1B3863]">
                          {row.project_code}
                        </span>
                        <span className="font-semibold text-[#0B132B]">{row.project_name}</span>
                      </div>
                    </td>
                    {weekDates.map((d) => {
                      const key = `${row.project_id}::${d}`;
                      const cellLocked = isLocked || approvedLeaveSet.has(d);
                      return (
                        <td key={d} className="px-1.5 py-2.5 text-center">
                          <input
                            type="number"
                            step="0.25"
                            min="0"
                            max="24"
                            disabled={cellLocked}
                            value={cellValues[key] ?? ""}
                            onChange={(e) =>
                              setCellValues((prev) => ({
                                ...prev,
                                [key]: e.target.value,
                              }))
                            }
                            placeholder={approvedLeaveSet.has(d) ? "LV" : "0.00"}
                            className={`neu-inset w-16 px-2 py-1.5 text-center text-xs font-semibold tabular-nums-metric ${
                              cellLocked ? "opacity-55 cursor-not-allowed" : ""
                            }`}
                          />
                        </td>
                      );
                    })}
                    <td className="px-4 py-3 text-right font-bold text-[#1B3863] tabular-nums-metric">
                      {(rowTotals[row.project_id] ?? 0).toFixed(2)}h
                    </td>
                  </tr>
                ))
              )}
            </tbody>
            <tfoot>
              <tr className="border-t-2 border-[#1B3863]/15 bg-[#EEF1F7]/80 font-bold">
                <td className="px-5 py-3 text-xs uppercase tracking-wide text-[#0B132B]/70">
                  Daily Totals
                </td>
                {weekDates.map((d) => {
                  const val = dailyTotals[d] ?? 0;
                  const exceeded = dailyCapViolations.has(d);
                  return (
                    <td
                      key={d}
                      className={`px-2 py-3 text-center text-xs tabular-nums-metric ${
                        exceeded ? "text-[#991B1B]" : "text-[#0B132B]"
                      }`}
                    >
                      {val.toFixed(2)}h
                    </td>
                  );
                })}
                <td className="px-4 py-3 text-right text-sm font-extrabold text-[#1B3863] tabular-nums-metric">
                  {grandTotal.toFixed(2)}h
                </td>
              </tr>
            </tfoot>
          </table>
        </div>
      </NeuCard>

      {/* Notes & Actions */}
      <NeuCard>
        <div className="space-y-4">
          <NeuTextarea
            label="Timesheet Notes (Optional)"
            rows={3}
            disabled={isLocked}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Summarize key deliverables, blockers, or overtime justification..."
          />
          <div className="flex flex-wrap items-center justify-end gap-3">
            <NeuButton
              onClick={handleSaveDraft}
              disabled={isLocked || grid.rows.length === 0}
              loading={saving}
            >
              <Save className="h-4 w-4" />
              Save Draft
            </NeuButton>
            <NeuButton
              variant="primary"
              onClick={handleSubmit}
              disabled={isLocked || grid.rows.length === 0}
              loading={submitting}
            >
              <Send className="h-4 w-4" />
              Submit for Approval
            </NeuButton>
          </div>
        </div>
      </NeuCard>
    </div>
  );
}
