import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

export interface User {
  id: string; username: string; picture: string | null; bio: string; country: string; player_id: string;
  created_at: string | null; email: string; is_admin: boolean;
}
export interface AuthInfo { google: boolean; dev: boolean }

/** Sesión del usuario (cuenta de Google). `user` es null si no ha iniciado sesión. */
export function useAuth() {
  const [user, setUser] = useState<User | null>(null);
  const [auth, setAuth] = useState<AuthInfo>({ google: false, dev: false });
  const [ready, setReady] = useState(false);
  const reload = useCallback(() => api<{ user: User | null; auth: AuthInfo }>("/api/me")
    .then((r) => { setUser(r.user); setAuth(r.auth); }).catch(() => undefined).finally(() => setReady(true)), []);
  useEffect(() => { void reload(); }, [reload]);

  /** Va a Google y vuelve a la página desde la que se pidió entrar. */
  const login = useCallback((next?: string) => {
    location.href = `/auth/google/login?next=${encodeURIComponent(next ?? returnTo())}`;
  }, []);
  const devLogin = useCallback(async (email: string, name: string) => {
    await api("/auth/dev", "POST", { email, name });
    await reload();
  }, [reload]);
  /** Cierra la sesión y lleva a la pantalla de login (al volver a entrar se va al inicio). */
  const logout = useCallback(async () => {
    await api("/auth/logout", "POST");
    setUser(null);
    sessionStorage.setItem("returnTo", "/");
    location.hash = "#/login";
  }, []);
  return { user, auth, ready, reload, login, devLogin, logout, setUser };
}

/** Dirección a la que volver después de iniciar sesión (la página desde la que se pulsó «Iniciar sesión»). */
export function returnTo(): string {
  const r = sessionStorage.getItem("returnTo") || "";
  return r.startsWith("/") && !r.startsWith("//") && !r.includes("#/login") ? r : "/";
}

/** Va a la pantalla de login recordando de dónde venía. */
export function goLogin() {
  if (!location.hash.startsWith("#/login")) sessionStorage.setItem("returnTo", location.pathname + location.hash);
  location.hash = "#/login";
}

export type Auth = ReturnType<typeof useAuth>;
