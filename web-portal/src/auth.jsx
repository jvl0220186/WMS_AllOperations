import { createContext, useContext, useEffect, useState } from "react";
import { restoreSession } from "./api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    restoreSession()
      .then((me) => setUser(me))
      .finally(() => setReady(true));
  }, []);

  return <AuthContext.Provider value={{ user, setUser, ready }}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}

export function canApprove(user) {
  return ["SUPERVISOR", "MANAGER", "DIRECTOR"].includes(user?.role);
}

export function canConfigure(user) {
  return ["MANAGER", "DIRECTOR"].includes(user?.role);
}

export function canGuard(user) {
  return user?.permissions?.includes("GUARD") || ["TEAM_LEADER", "SUPERVISOR", "MANAGER", "DIRECTOR"].includes(user?.role);
}

export function canWarehouse(user) {
  return (
    user?.permissions?.includes("WAREHOUSE") ||
    user?.permissions?.includes("RECEIPT") ||
    ["TEAM_LEADER", "SUPERVISOR", "MANAGER", "DIRECTOR"].includes(user?.role)
  );
}
