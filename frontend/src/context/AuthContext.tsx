import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { registerApiHooks, setAccessToken } from "../api/client";
import { authApi } from "../api/endpoints";
import type { AuthenticatedUserProfile } from "../api/types";
import { useLicense } from "./LicenseContext";

interface AuthContextValue {
  user: AuthenticatedUserProfile | null;
  permissions: string[];
  loading: boolean;
  login: (email: string, password: string) => Promise<AuthenticatedUserProfile>;
  logout: () => Promise<void>;
  hasPermission: (permission: string) => boolean;
  hasAnyPermission: (...perms: string[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthenticatedUserProfile | null>(null);
  const [permissions, setPermissions] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const { setLicenseRenewalRequired } = useLicense();

  useEffect(() => {
    registerApiHooks({
      onLicenseRenewalRequired: () => setLicenseRenewalRequired(true),
      onSessionExpired: () => {
        setAccessToken(null);
        setUser(null);
        setPermissions([]);
      },
    });
  }, [setLicenseRenewalRequired]);

  useEffect(() => {
    let active = true;
    authApi
      .refresh()
      .then((tokenData) => {
        if (!active) return;
        setAccessToken(tokenData.access_token);
        setUser(tokenData.user);
        setPermissions(tokenData.permissions);
      })
      .catch(() => {
        if (!active) return;
        setAccessToken(null);
        setUser(null);
        setPermissions([]);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const tokenData = await authApi.login(email, password);
    setAccessToken(tokenData.access_token);
    setUser(tokenData.user);
    setPermissions(tokenData.permissions);
    return tokenData.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } finally {
      setAccessToken(null);
      setUser(null);
      setPermissions([]);
    }
  }, []);

  const hasPermission = useCallback(
    (permission: string) => {
      if (!user) return false;
      if (user.is_super_admin || permissions.includes("*")) return true;
      return permissions.includes(permission);
    },
    [user, permissions]
  );

  const hasAnyPermission = useCallback(
    (...perms: string[]) => perms.some((p) => hasPermission(p)),
    [hasPermission]
  );

  return (
    <AuthContext.Provider
      value={{
        user,
        permissions,
        loading,
        login,
        logout,
        hasPermission,
        hasAnyPermission,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
