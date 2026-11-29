import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import Login from "./pages/Login";
import Shell from "./components/Shell";

const Torre = lazy(() => import("./pages/Torre"));
const Patio = lazy(() => import("./pages/Patio"));
const Ordenes = lazy(() => import("./pages/Ordenes"));
const Inventario = lazy(() => import("./pages/Inventario"));
const Documentos = lazy(() => import("./pages/Documentos"));
const Configuracion = lazy(() => import("./pages/Configuracion"));

function Gate({ children }) {
  const { user, ready } = useAuth();
  if (!ready) return <p className="p-8 text-stone-300">Cargando sesión…</p>;
  if (!user) return <Navigate to="/login" replace />;
  return children;
}

export default function App() {
  return (
    <Suspense fallback={<p className="p-8 text-stone-300">Cargando módulo…</p>}>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route
          element={
            <Gate>
              <Shell />
            </Gate>
          }
        >
          <Route index element={<Torre />} />
          <Route path="patio" element={<Patio />} />
          <Route path="ordenes" element={<Ordenes />} />
          <Route path="inventario" element={<Inventario />} />
          <Route path="documentos" element={<Documentos />} />
          <Route path="configuracion" element={<Configuracion />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
