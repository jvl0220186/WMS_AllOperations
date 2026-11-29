import { useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { logout } from "../api";
import { canConfigure, useAuth } from "../auth";

const links = [
  ["/", "Torre"],
  ["/patio", "Patio"],
  ["/ordenes", "Órdenes"],
  ["/inventario", "Inventario"],
  ["/documentos", "Documentos"],
  ["/configuracion", "Configuración"],
];

function LinkDot() {
  const [state, setState] = useState("offline");
  useEffect(() => {
    let stop = false;
    async function ping() {
      const start = performance.now();
      try {
        const response = await fetch("/api/v1/health/ping", { cache: "no-store" });
        const elapsed = performance.now() - start;
        if (stop) return;
        if (!response.ok) setState("offline");
        else setState(elapsed < 500 ? "online" : "degraded");
      } catch {
        if (!stop) setState("offline");
      }
    }
    ping();
    const timer = setInterval(ping, 10000);
    return () => {
      stop = true;
      clearInterval(timer);
    };
  }, []);
  const label = { online: "En línea", degraded: "Red degradada", offline: "Sin enlace" }[state];
  const color = { online: "bg-emerald-400", degraded: "bg-amber-400", offline: "bg-rose-500" }[state];
  return (
    <span className="inline-flex items-center gap-2 text-xs text-stone-300">
      <span className={`h-2.5 w-2.5 rounded-full ${color}`} />
      {label}
    </span>
  );
}

export default function Shell() {
  const { user, setUser } = useAuth();
  const navigate = useNavigate();
  const visible = links.filter(([path]) => path !== "/configuracion" || canConfigure(user));

  async function exit() {
    await logout();
    setUser(null);
    navigate("/login");
  }

  return (
    <div className="min-h-screen bg-stone-950 text-stone-100">
      <header className="flex items-center justify-between border-b border-stone-800 px-4 py-3">
        <div>
          <p className="text-xs uppercase tracking-widest text-amber-400">WMS Laredo</p>
          <p className="text-sm text-stone-400">Hora de bodega: America/Chicago</p>
        </div>
        <div className="flex items-center gap-4">
          <LinkDot />
          <div className="text-right text-sm">
            <p>{user.full_name}</p>
            <p className="text-stone-400">{user.role}</p>
          </div>
          <button className="rounded border border-stone-700 px-3 py-1 text-sm" onClick={exit} type="button">
            Salir
          </button>
        </div>
      </header>
      <div className="grid min-h-[calc(100vh-65px)] grid-cols-[200px_1fr]">
        <nav className="border-r border-stone-800 p-3">
          {visible.map(([path, label]) => (
            <NavLink
              key={path}
              to={path}
              end={path === "/"}
              className={({ isActive }) =>
                `mb-1 block rounded px-3 py-2 text-sm ${isActive ? "bg-amber-500 text-stone-950" : "text-stone-300 hover:bg-stone-900"}`
              }
            >
              {label}
            </NavLink>
          ))}
        </nav>
        <main className="p-5">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
