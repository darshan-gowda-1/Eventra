import {
  useRef,
  useState,
  useEffect,
  useCallback,
  type ReactNode,
} from "react";
import { apiFetch, setAccessToken, type AuthUser } from "./api";

import { AuthContext } from "./session";
export function AuthProvider({ children }: { children: ReactNode }) {
  const sessionVersion = useRef(0);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [isLoading, setIsLoading] = useState(
    import.meta.env.MODE !== "offline",
  );

  useEffect(() => {
    if (import.meta.env.MODE === "offline") return;
    const version = sessionVersion.current;
    let active = true;
    (async () => {
      try {
        // Avoid rotating the cookie twice during the StrictMode effect replay.
        await Promise.resolve();
        if (!active) return;
        const data = await apiFetch<{ access_token: string; user: AuthUser }>(
          "/auth/refresh",
          { signal: AbortSignal.timeout(12000), method: "POST" },
        );
        if (!active || sessionVersion.current !== version) return;
        setAccessToken(data.access_token);
        setUser(data.user);
      } catch {
        if (!active || sessionVersion.current !== version) return;
        setAccessToken(null);
        setUser(null);
      } finally {
        if (active) setIsLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const data = await apiFetch<{ access_token: string; user: AuthUser }>(
      "/auth/login",
      {
        method: "POST",
        body: JSON.stringify({ email, password }),
      },
    );
    sessionVersion.current++;
    setIsLoading(false);
    setAccessToken(data.access_token);
    setUser(data.user);
  }, []);

  const register = useCallback(
    async (fullName: string, email: string, password: string) => {
      await apiFetch<AuthUser>("/auth/register", {
        method: "POST",
        body: JSON.stringify({ full_name: fullName, email, password }),
      });
      await login(email, password);
    },
    [login],
  );

  const logout = useCallback(async () => {
    try {
      await apiFetch<void>("/auth/logout", { method: "POST" });
    } finally {
      setAccessToken(null);
      setUser(null);
    }
  }, []);

  return (
    <AuthContext.Provider value={{ user, isLoading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}
