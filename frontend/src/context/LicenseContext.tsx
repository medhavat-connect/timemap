import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { setupApi } from "../api/endpoints";
import type { SetupStatusResponse } from "../api/types";

interface LicenseContextValue {
  setupStatus: SetupStatusResponse | null;
  loading: boolean;
  licenseRenewalRequired: boolean;
  setLicenseRenewalRequired: (flag: boolean) => void;
  refreshSetupStatus: () => Promise<SetupStatusResponse | null>;
}

const LicenseContext = createContext<LicenseContextValue | undefined>(undefined);

export function LicenseProvider({ children }: { children: ReactNode }) {
  const [setupStatus, setSetupStatus] = useState<SetupStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [licenseRenewalRequired, setLicenseRenewalRequired] = useState(false);

  const refreshSetupStatus = useCallback(async () => {
    try {
      const status = await setupApi.getStatus();
      setSetupStatus(status);
      setLicenseRenewalRequired(status.license?.status === "EXPIRED");
      return status;
    } catch {
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshSetupStatus();
  }, [refreshSetupStatus]);

  return (
    <LicenseContext.Provider
      value={{
        setupStatus,
        loading,
        licenseRenewalRequired,
        setLicenseRenewalRequired,
        refreshSetupStatus,
      }}
    >
      {children}
    </LicenseContext.Provider>
  );
}

export function useLicense(): LicenseContextValue {
  const ctx = useContext(LicenseContext);
  if (!ctx) throw new Error("useLicense must be used within LicenseProvider");
  return ctx;
}
