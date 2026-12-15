import { useCallback, useEffect, useState, type FormEvent } from "react";
import { CheckCircle2, Eye, MessageSquareWarning } from "lucide-react";
import { extractApiErrorMessage } from "../api/client";
import { approvalsApi, timesheetsApi } from "../api/endpoints";
import type { PendingApprovalItem, TimesheetGridData } from "../api/types";
import {
  NeuButton,
  NeuCard,
  NeuModal,
  NeuTextarea,
  StatusBadge,
} from "../components";
import { adjustmentCommentSchema } from "../validation";

export function ApprovalsPage() {
  const [queue, setQueue] = useState<PendingApprovalItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<TimesheetGridData | null>(null);

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [comment, setComment] = useState("");
  const [commentError, setCommentError] = useState<string | null>(null);

  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [acting, setActing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  const loadQueue = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const items = await approvalsApi.getPending();
      setQueue(items);
      if (items.length > 0) {
        setSelectedId((prev) =>
          prev && items.some((i) => i.id === prev) ? prev : items[0].id
        );
      } else {
        setSelectedId(null);
        setDetail(null);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    let active = true;
    setDetailLoading(true);
    timesheetsApi
      .getById(selectedId)
      .then((data) => {
        if (active) setDetail(data);
      })
      .catch((err) => {
        if (active) setError(extractApiErrorMessage(err));
      })
      .finally(() => {
        if (active) setDetailLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedId]);

  async function handleApprove(timesheetId: string) {
    setActing(true);
    setError(null);
    setInfo(null);
    try {
      await approvalsApi.approve(timesheetId);
      setInfo("Timesheet approved and permanently locked.");
      await loadQueue();
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setActing(false);
    }
  }

  async function handleRequestAdjustment(e: FormEvent) {
    e.preventDefault();
    if (!selectedId) return;
    setCommentError(null);

    const parsed = adjustmentCommentSchema.safeParse({ comment });
    if (!parsed.success) {
      setCommentError(
        parsed.error.issues[0]?.message ?? "Comment must be at least 10 characters."
      );
      return;
    }

    setActing(true);
    setError(null);
    try {
      await approvalsApi.requestAdjustment(selectedId, parsed.data.comment);
      setDrawerOpen(false);
      setComment("");
      setInfo("Adjustment request sent. Employee grid is now unlocked for re-submission.");
      await loadQueue();
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setActing(false);
    }
  }

  const trimmedLen = comment.trim().length;

  return (
    <div className="space-y-6">
      <div>
        <h1>Approvals &amp; Adjustments</h1>
        <p className="mt-0.5 text-xs text-[#0B132B]/60">
          Review pending employee timesheet submissions, lock approved periods, or request mandatory adjustments.
        </p>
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

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Pending Submissions Queue */}
        <NeuCard className="lg:col-span-5">
          <div className="mb-4 flex items-center justify-between">
            <h2>Pending Submissions</h2>
            <span className="rounded-full bg-[#FEF3C7] px-2.5 py-0.5 text-xs font-bold text-[#92400E] tabular-nums-metric">
              {queue.length}
            </span>
          </div>

          {loading ? (
            <p className="py-8 text-center text-xs text-[#0B132B]/55">Loading queue...</p>
          ) : queue.length === 0 ? (
            <p className="py-10 text-center text-xs text-[#0B132B]/55">
              All caught up — no pending timesheets awaiting review.
            </p>
          ) : (
            <ul className="space-y-3">
              {queue.map((item) => {
                const active = item.id === selectedId;
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => setSelectedId(item.id)}
                      className={`w-full rounded-[14px] p-3.5 text-left transition-all cursor-pointer ${
                        active
                          ? "bg-[#1B3863] text-white shadow-[0_8px_18px_rgba(27,56,99,0.22)]"
                          : "neu-inset hover:bg-white/80"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-bold">{item.employee_name}</span>
                        <span
                          className={`text-xs font-bold tabular-nums-metric ${
                            active ? "text-[#00D2FF]" : "text-[#1B3863]"
                          }`}
                        >
                          {item.total_hours}h
                        </span>
                      </div>
                      <p
                        className={`mt-1 text-xs tabular-nums-metric ${
                          active ? "text-white/75" : "text-[#0B132B]/60"
                        }`}
                      >
                        {item.period_code} · {item.week_start_date} – {item.week_end_date}
                      </p>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </NeuCard>

        {/* Timesheet Detail Inspector */}
        <NeuCard className="lg:col-span-7">
          {!selectedId ? (
            <div className="flex h-64 flex-col items-center justify-center text-center text-xs text-[#0B132B]/55">
              <Eye className="mb-2 h-6 w-6 text-[#1B3863]/40" />
              Select a pending submission from the queue to inspect hours.
            </div>
          ) : detailLoading || !detail ? (
            <p className="py-12 text-center text-xs text-[#0B132B]/55">
              Loading timesheet details...
            </p>
          ) : (
            <div className="space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#1B3863]/10 pb-4">
                <div>
                  <div className="flex items-center gap-2.5">
                    <h2>{detail.employee_name}</h2>
                    <StatusBadge status={detail.status} />
                  </div>
                  <p className="mt-1 text-xs text-[#0B132B]/60 tabular-nums-metric">
                    {detail.employee_code} · {detail.period_code} · {detail.week_start_date} to{" "}
                    {detail.week_end_date}
                  </p>
                </div>
                <div className="text-right">
                  <p className="text-muted-label">Total Logged</p>
                  <p className="text-2xl font-bold text-[#1B3863] tabular-nums-metric">
                    {detail.total_hours}h
                  </p>
                </div>
              </div>

              {/* Project Breakdown Table */}
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#1B3863]/10 text-[#0B132B]/60">
                      <th className="py-2 pr-3">Project</th>
                      {Object.keys(detail.daily_totals)
                        .sort()
                        .map((d) => (
                          <th key={d} className="px-1.5 py-2 text-center tabular-nums-metric">
                            {d.slice(5)}
                          </th>
                        ))}
                      <th className="py-2 pl-2 text-right">Total</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1B3863]/8">
                    {detail.rows.map((row) => (
                      <tr key={row.project_id}>
                        <td className="py-2.5 pr-3 font-semibold text-[#0B132B]">
                          {row.project_code} — {row.project_name}
                        </td>
                        {Object.keys(detail.daily_totals)
                          .sort()
                          .map((d) => (
                            <td
                              key={d}
                              className="px-1.5 py-2.5 text-center tabular-nums-metric"
                            >
                              {row.daily_hours[d] ?? "0.00"}
                            </td>
                          ))}
                        <td className="py-2.5 pl-2 text-right font-bold text-[#1B3863] tabular-nums-metric">
                          {row.row_total}h
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {detail.notes && (
                <div className="neu-inset rounded-[12px] p-3.5">
                  <p className="text-[11px] font-bold uppercase tracking-wide text-[#0B132B]/55">
                    Employee Notes
                  </p>
                  <p className="mt-1 text-xs text-[#0B132B]/85">{detail.notes}</p>
                </div>
              )}

              <div className="flex flex-wrap justify-end gap-3 pt-2">
                <NeuButton
                  variant="danger"
                  disabled={acting}
                  onClick={() => {
                    setCommentError(null);
                    setDrawerOpen(true);
                  }}
                >
                  <MessageSquareWarning className="h-4 w-4" />
                  Request Adjustment
                </NeuButton>
                <NeuButton
                  variant="primary"
                  loading={acting}
                  onClick={() => handleApprove(detail.id)}
                >
                  <CheckCircle2 className="h-4 w-4" />
                  Approve &amp; Lock
                </NeuButton>
              </div>
            </div>
          )}
        </NeuCard>
      </div>

      {/* Mandatory Adjustment Drawer */}
      <NeuModal
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        variant="drawer"
        title="Request Timesheet Adjustment"
        subtitle={
          detail
            ? `${detail.employee_name} · ${detail.period_code} (${detail.total_hours}h)`
            : undefined
        }
      >
        <form onSubmit={handleRequestAdjustment} className="space-y-5">
          <div className="rounded-[12px] border border-[#4A3AFF]/25 bg-[#EDE9FE] p-3.5 text-xs text-[#4A3AFF]">
            A mandatory adjustment comment (minimum 10 characters) is required. Submitting unlocks the employee&apos;s timesheet for correction and re-submission.
          </div>

          <NeuTextarea
            label="Mandatory Adjustment Comment"
            rows={5}
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            error={commentError ?? undefined}
            hint={`${trimmedLen} / 10 minimum characters`}
            placeholder="Explain which project hours or dates need correction..."
            required
          />

          <div className="flex justify-end gap-3">
            <NeuButton onClick={() => setDrawerOpen(false)}>Cancel</NeuButton>
            <NeuButton
              type="submit"
              variant="primary"
              loading={acting}
              disabled={trimmedLen < 10}
            >
              Send for Re-approval
            </NeuButton>
          </div>
        </form>
      </NeuModal>
    </div>
  );
}
