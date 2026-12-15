import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { LockKeyhole } from "lucide-react";
import { extractApiErrorMessage } from "../api/client";
import { NeuButton, NeuCard, NeuInput } from "../components";
import { useAuth } from "../context/AuthContext";
import { useLicense } from "../context/LicenseContext";
import { loginSchema } from "../validation";

export function LoginPage() {
  const { login } = useAuth();
  const { setupStatus } = useLicense();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<{ email?: string; password?: string }>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setFormError(null);
    setFieldErrors({});

    const parsed = loginSchema.safeParse({ email, password });
    if (!parsed.success) {
      const nextErrors: { email?: string; password?: string } = {};
      for (const issue of parsed.error.issues) {
        if (issue.path[0] === "email") nextErrors.email = issue.message;
        if (issue.path[0] === "password") nextErrors.password = issue.message;
      }
      setFieldErrors(nextErrors);
      return;
    }

    setSubmitting(true);
    try {
      await login(parsed.data.email, parsed.data.password);
      navigate("/", { replace: true });
    } catch (err) {
      setFormError(extractApiErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#F4F6FA] px-4 py-12">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-[14px] bg-[#1B3863] text-xl font-bold text-white shadow-[0_8px_18px_rgba(27,56,99,0.28)]">
            M
          </div>
          <h1>Sign in to Timemap</h1>
          <p className="mt-1 text-sm text-[#0B132B]/60">
            {setupStatus?.company_name ?? "Medhavat Technologies"} Timesheet Portal
          </p>
        </div>

        <NeuCard padding="lg">
          <form onSubmit={handleSubmit} className="space-y-5">
            {formError && (
              <div className="rounded-[12px] border border-[#FCA5A5] bg-[#FEE2E2] px-4 py-3 text-xs font-semibold text-[#991B1B]">
                {formError}
              </div>
            )}

            <NeuInput
              label="Work Email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              error={fieldErrors.email}
              placeholder="name@company.com"
              required
            />

            <NeuInput
              label="Password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              error={fieldErrors.password}
              placeholder="Enter your password"
              required
            />

            <NeuButton
              type="submit"
              variant="primary"
              size="lg"
              loading={submitting}
              className="w-full"
            >
              <LockKeyhole className="h-4 w-4" />
              Sign In
            </NeuButton>
          </form>
        </NeuCard>

        <p className="text-center text-xs text-[#0B132B]/50">
          Powered by <span className="font-semibold text-[#1B3863]">Medhavat Technologies</span>
        </p>
      </div>
    </div>
  );
}
