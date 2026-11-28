import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { api, errorMessage, login } from "../api";
import { useAuth } from "../auth";

export default function Login() {
  const { user, setUser, ready } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("director@laredo.local");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  if (ready && user) return <Navigate to="/" replace />;

  async function submit(event) {
    event.preventDefault();
    setPending(true);
    setError("");
    try {
      await login(email, password);
      setUser(await api("/api/v1/auth/me"));
      navigate("/");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="grid min-h-screen place-items-center bg-stone-950 text-stone-100">
      <form onSubmit={submit} className="w-full max-w-sm rounded border border-stone-800 bg-stone-900 p-6">
        <p className="text-xs uppercase tracking-widest text-amber-400">WMS Laredo</p>
        <h1 className="mb-4 mt-1 text-2xl">Entrar al patio</h1>
        <label className="mb-3 block text-sm">
          Correo
          <input className="mt-1 w-full rounded border border-stone-700 bg-stone-950 px-3 py-2" value={email} onChange={(event) => setEmail(event.target.value)} />
        </label>
        <label className="mb-4 block text-sm">
          Contraseña
          <input type="password" className="mt-1 w-full rounded border border-stone-700 bg-stone-950 px-3 py-2" value={password} onChange={(event) => setPassword(event.target.value)} />
        </label>
        {error && <p className="mb-3 text-sm text-rose-400">{error}</p>}
        <button disabled={pending} className="w-full rounded bg-amber-500 px-3 py-2 font-medium text-stone-950 disabled:opacity-60" type="submit">
          {pending ? "Entrando…" : "Entrar"}
        </button>
      </form>
    </main>
  );
}
