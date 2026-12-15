import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircle2, KeyRound, ShieldCheck, Sliders } from "lucide-react";
import { extractApiErrorMessage } from "../api/client";
import { setupApi } from "../api/endpoints";
import { NeuButton, NeuCard, NeuInput, NeuSelect, NeuTextarea } from "../components";
import { useLicense } from "../context/LicenseContext";
import { setupInitializeSchema } from "../validation";

export function SetupWizardPage() {
  const navigate = useNavigate();
  const { setupStatus, refreshSetupStatus } = useLicense();

  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [licenseKey, setLicenseKey] = useState("");
  const [saCode, setSaCode] = useState("MDV-0001");
  const [saName, setSaName] = useState("Medhavat Super Admin");
  const [saEmail, setSaEmail] = useState("");
  const [saPassword, setSaPassword] = useState("");

  const [includeClientAdmin, setIncludeClientAdmin] = useState(true);
  const [caCode, setCaCode] = useState("EMP-0001");
  const [caName, setCaName] = useState("");
  const [caEmail, setCaEmail] = useState("");
  const [caPassword, setCaPassword] = useState("");

  const [companyName, setCompanyName] = useState("");
  const [cycleType, setCycleType] = useState<"WEEKLY" | "FORTNIGHT">("FORTNIGHT");
  const [dailyMaxHours, setDailyMaxHours] = useState("8.00");
  const [weeklyTargetHours, setWeeklyTargetHours] = useState("40.00");
  const [maxDailyHardCap, setMaxDailyHardCap] = useState("16.00");
  const [overtimeAllowed, setOvertimeAllowed] = useState(true);
  const [deadlineDay, setDeadlineDay] = useState("FRIDAY");

  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);

    const parsed = setupInitializeSchema.safeParse({
      license_key: licenseKey,
      super_admin: {
        employee_code: saCode,
        full_name: saName,
        email: saEmail,
        password: saPassword,
      },
      include_client_admin: includeClientAdmin,
      client_admin: includeClientAdmin
        ? {
            employee_code: caCode,
            full_name: caName,
            email: caEmail,
            password: caPassword,
          }
        : undefined,
      settings: {
        company_name: companyName.trim() || undefined,
        cycle_type: cycleType,
        daily_max_hours: Number(dailyMaxHours),
        weekly_target_hours: Number(weeklyTargetHours),
        overtime_allowed: overtimeAllowed,
        max_daily_hard_cap: Number(maxDailyHardCap),
        submission_deadline_day: deadlineDay,
      },
    });

    if (!parsed.success) {
      setError(parsed.error.issues[0]?.message ?? "Please review setup inputs.");
      return;
    }

    setSubmitting(true);
    try {
      await setupApi.initialize({
        license_key: parsed.data.license_key,
        super_admin: parsed.data.super_admin,
        client_admin: parsed.data.include_client_admin
          ? parsed.data.client_admin
          : undefined,
        settings: parsed.data.settings,
      });
      await refreshSetupStatus();
      navigate("/login", { replace: true });
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F4F6FA] px-4 py-10">
      <div className="w-full max-w-2xl space-y-6">
        <div className="text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-[14px] bg-[#1B3863] text-xl font-bold text-white shadow-[0_8px_18px_rgba(27,56,99,0.25)]">
            M
          </div>
          <h1>Timemap First-Run Setup Wizard</h1>
          <p className="mt-1 text-sm text-[#0B132B]/65">
            Activate your Medhavat Technologies subscription key and configure your workspace
            {setupStatus?.configured_host ? ` (${setupStatus.configured_host})` : ""}.
          </p>
        </div>

        {/* Step Indicator */}
        <div className="grid grid-cols-3 gap-3">
          {[
            { num: 1 as const, label: "1. License Key", icon: KeyRound },
            { num: 2 as const, label: "2. Admin Accounts", icon: ShieldCheck },
            { num: 3 as const, label: "3. Work Policy", icon: Sliders },
          ].map(({ num, label, icon: Icon }) => (
            <button
              key={num}
              type="button"
              onClick={() => setStep(num)}
              className={`flex items-center justify-center gap-2 rounded-[12px] px-3 py-2.5 text-xs font-semibold transition-all cursor-pointer ${
                step === num
                  ? "neu-pill-active"
                  : step > num
                  ? "neu-card text-[#166534]"
                  : "neu-btn text-[#0B132B]/70"
              }`}
            >
              {step > num ? (
                <CheckCircle2 className="h-4 w-4 text-[#166534]" />
              ) : (
                <Icon className="h-4 w-4" />
              )}
              <span>{label}</span>
            </button>
          ))}
        </div>

        <NeuCard padding="lg">
          <form onSubmit={handleSubmit} className="space-y-6">
            {error && (
              <div className="rounded-[12px] border border-[#FCA5A5] bg-[#FEE2E2] px-4 py-3 text-xs font-semibold text-[#991B1B]">
                {error}
              </div>
            )}

            {step === 1 && (
              <div className="space-y-4">
                <div>
                  <h2>Medhavat Subscription License</h2>
                  <p className="mt-1 text-xs text-[#0B132B]/60">
                    Paste your Ed25519 cryptographically signed subscription token (`MLK-...` or signed JWT).
                  </p>
                </div>
                <NeuTextarea
                  label="Subscription License Key"
                  rows={5}
                  value={licenseKey}
                  onChange={(e) => setLicenseKey(e.target.value)}
                  placeholder="MLK-XXXX-XXXX-XXXX:eyJhbGciOiJFZERTQSIs..."
                  required
                />
                <div className="flex justify-end">
                  <NeuButton
                    variant="primary"
                    onClick={() => {
                      if (licenseKey.trim().length < 10) {
                        setError("Please paste a valid Medhavat subscription key first.");
                        return;
                      }
                      setError(null);
                      setStep(2);
                    }}
                  >
                    Continue to Admin Accounts
                  </NeuButton>
                </div>
              </div>
            )}

            {step === 2 && (
              <div className="space-y-5">
                <div>
                  <h2>Super Admin (Medhavat Technologies)</h2>
                  <p className="mt-1 text-xs text-[#0B132B]/60">
                    Platform authority account (hidden from regular client employee directories).
                  </p>
                </div>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <NeuInput
                    label="Employee Code"
                    value={saCode}
                    onChange={(e) => setSaCode(e.target.value)}
                    required
                  />
                  <NeuInput
                    label="Full Name"
                    value={saName}
                    onChange={(e) => setSaName(e.target.value)}
                    required
                  />
                  <NeuInput
                    label="Email"
                    type="email"
                    value={saEmail}
                    onChange={(e) => setSaEmail(e.target.value)}
                    placeholder="root@medhavat.com"
                    required
                  />
                  <NeuInput
                    label="Password"
                    type="password"
                    value={saPassword}
                    onChange={(e) => setSaPassword(e.target.value)}
                    placeholder="Min 8 chars, upper, lower, digit"
                    required
                  />
                </div>

                <div className="border-t border-[#1B3863]/10 pt-4">
                  <label className="flex cursor-pointer items-center gap-2.5 text-sm font-semibold text-[#1B3863]">
                    <input
                      type="checkbox"
                      checked={includeClientAdmin}
                      onChange={(e) => setIncludeClientAdmin(e.target.checked)}
                      className="h-4 w-4 accent-[#1B3863]"
                    />
                    Also create initial Client Admin account (requires max_users &gt;= 2)
                  </label>
                </div>

                {includeClientAdmin && (
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <NeuInput
                      label="Client Admin Code"
                      value={caCode}
                      onChange={(e) => setCaCode(e.target.value)}
                      required
                    />
                    <NeuInput
                      label="Client Admin Full Name"
                      value={caName}
                      onChange={(e) => setCaName(e.target.value)}
                      placeholder="Organization Admin"
                      required
                    />
                    <NeuInput
                      label="Client Admin Email"
                      type="email"
                      value={caEmail}
                      onChange={(e) => setCaEmail(e.target.value)}
                      placeholder="admin@clientdomain.com"
                      required
                    />
                    <NeuInput
                      label="Client Admin Password"
                      type="password"
                      value={caPassword}
                      onChange={(e) => setCaPassword(e.target.value)}
                      placeholder="Min 8 chars, upper, lower, digit"
                      required
                    />
                  </div>
                )}

                <div className="flex justify-between">
                  <NeuButton onClick={() => setStep(1)}>Back</NeuButton>
                  <NeuButton variant="primary" onClick={() => setStep(3)}>
                    Continue to Work Policy
                  </NeuButton>
                </div>
              </div>
            )}

            {step === 3 && (
              <div className="space-y-5">
                <div>
                  <h2>Organization Timesheet Policy</h2>
                  <p className="mt-1 text-xs text-[#0B132B]/60">
                    Client Admins can adjust these thresholds anytime from Admin &amp; Settings.
                  </p>
                </div>

                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <NeuInput
                    label="Company Display Name"
                    value={companyName}
                    onChange={(e) => setCompanyName(e.target.value)}
                    placeholder="Defaults to Licensed Organization Name"
                  />
                  <NeuSelect
                    label="Timesheet Cycle"
                    value={cycleType}
                    onChange={(e) =>
                      setCycleType(e.target.value as "WEEKLY" | "FORTNIGHT")
                    }
                  >
                    <option value="FORTNIGHT">Fortnightly (2 Weeks)</option>
                    <option value="WEEKLY">Weekly (1 Week)</option>
                  </NeuSelect>
                  <NeuInput
                    label="Daily Target Hours"
                    type="number"
                    step="0.25"
                    value={dailyMaxHours}
                    onChange={(e) => setDailyMaxHours(e.target.value)}
                  />
                  <NeuInput
                    label="Weekly Target Hours"
                    type="number"
                    step="0.5"
                    value={weeklyTargetHours}
                    onChange={(e) => setWeeklyTargetHours(e.target.value)}
                  />
                  <NeuInput
                    label="Max Daily Hard Cap"
                    type="number"
                    step="0.25"
                    value={maxDailyHardCap}
                    onChange={(e) => setMaxDailyHardCap(e.target.value)}
                  />
                  <NeuSelect
                    label="Submission Deadline Day"
                    value={deadlineDay}
                    onChange={(e) => setDeadlineDay(e.target.value)}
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
                </div>

                <label className="flex cursor-pointer items-center gap-2.5 text-sm font-medium text-[#0B132B]">
                  <input
                    type="checkbox"
                    checked={overtimeAllowed}
                    onChange={(e) => setOvertimeAllowed(e.target.checked)}
                    className="h-4 w-4 accent-[#1B3863]"
                  />
                  Allow logging overtime hours above daily/weekly target
                </label>

                <div className="flex justify-between pt-2">
                  <NeuButton onClick={() => setStep(2)}>Back</NeuButton>
                  <NeuButton type="submit" variant="primary" loading={submitting}>
                    Activate License &amp; Initialize Timemap
                  </NeuButton>
                </div>
              </div>
            )}
          </form>
        </NeuCard>
      </div>
    </div>
  );
}
