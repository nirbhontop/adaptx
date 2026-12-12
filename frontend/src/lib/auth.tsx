import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { api } from "./api";
import type { AuthMeResponse, AuthUser } from "./types";

interface AuthContextValue {
  loading: boolean;
  enabled: boolean;
  user: AuthUser | null;
  permissions: AuthMeResponse["permissions"];
  apply: (response: AuthMeResponse) => void;
  refresh: () => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [loading, setLoading] = useState(true);
  const [enabled, setEnabled] = useState(false);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [permissions, setPermissions] = useState<AuthMeResponse["permissions"]>({});

  const apply = useCallback((response: AuthMeResponse) => {
    setEnabled(response.auth_enabled);
    setUser(response.user);
    setPermissions(response.permissions ?? {});
  }, []);

  const refresh = useCallback(async () => {
    try {
      const response = await api.authMe();
      apply(response);
    } finally {
      setLoading(false);
    }
  }, [apply]);

  const logout = useCallback(async () => {
    try {
      const response = await api.logout();
      apply(response);
    } catch {
      setUser(null);
    }
  }, [apply]);

  useEffect(() => {
    try {
      document.documentElement.classList.toggle(
        "dark",
        localStorage.getItem("adaptx-theme") === "dark",
      );
    } catch {
      /* storage unavailable */
    }
    void refresh();
  }, [refresh]);

  useEffect(() => {
    const onUnauthorized = () => setUser(null);
    window.addEventListener("adaptx-unauthorized", onUnauthorized);
    return () => window.removeEventListener("adaptx-unauthorized", onUnauthorized);
  }, []);

  const value = useMemo(
    () => ({ loading, enabled, user, permissions, apply, refresh, logout }),
    [loading, enabled, user, permissions, apply, refresh, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used inside AuthProvider.");
  }
  return context;
}
