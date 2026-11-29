import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, errorMessage, newKey, uploadEvidence } from "../api";
import { canGuard, useAuth } from "../auth";
import DataTable from "../components/DataTable";

const empty = {
  client_id: "",
  operation_type: "IMPORT",
  transport_mode: "FTL",
  tractor_plate: "",
  trailer_number: "",
  seal_number_in: "",
};

export default function Patio() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const clients = useQuery({ queryKey: ["clients"], queryFn: () => api("/api/v1/clients") });
  const entries = useQuery({ queryKey: ["entries"], queryFn: () => api("/api/v1/yard/entries") });
  const [form, setForm] = useState(empty);
  const [files, setFiles] = useState([]);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [dock, setDock] = useState({});
  const [sealOut, setSealOut] = useState({});

  const checkIn = useMutation({
    mutationFn: async () => {
      if (files.length < 3) throw new Error("Se requieren tres fotos: tractor, caja y sello");
      const evidence = [];
      const kinds = ["tractor", "trailer", "seal"];
      for (let index = 0; index < 3; index += 1) {
        const uploaded = await uploadEvidence(files[index]);
        evidence.push({ object_key: uploaded.object_key, sha256: uploaded.sha256, kind: kinds[index] });
      }
      return api("/api/v1/yard/entries", {
        method: "POST",
        idempotencyKey: newKey(),
        body: {
          ...form,
          client_id: form.client_id || user.client_id,
          tractor_plate: form.tractor_plate || null,
          seal_number_in: form.seal_number_in || null,
          evidence,
        },
      });
    },
    onSuccess: async (result) => {
      setError("");
      setMessage(result.blocked ? `Ingreso bloqueado por cupo. Alerta a ${result.alert_role}. No se envió WhatsApp ni voz.` : result.warning || "Unidad en patio");
      setForm(empty);
      setFiles([]);
      await queryClient.invalidateQueries({ queryKey: ["entries"] });
      await queryClient.invalidateQueries({ queryKey: ["orders"] });
    },
    onError: (err) => setError(errorMessage(err)),
  });

  async function act(path, body) {
    setError("");
    try {
      await api(path, { method: "POST", idempotencyKey: newKey(), body });
      await queryClient.invalidateQueries({ queryKey: ["entries"] });
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <section className="space-y-5">
      <h1 className="text-xl">Patio</h1>
      {canGuard(user) && (
        <form
          className="grid gap-3 rounded border border-stone-800 bg-stone-900 p-4 md:grid-cols-3"
          onSubmit={(event) => {
            event.preventDefault();
            checkIn.mutate();
          }}
        >
          {user.role !== "CLIENT" && (
            <select className="rounded border border-stone-700 bg-stone-950 px-3 py-2" value={form.client_id} onChange={(event) => setForm({ ...form, client_id: event.target.value })} required>
              <option value="">Cliente</option>
              {(clients.data || []).map((client) => (
                <option key={client.id} value={client.id}>{client.code} · {client.name}</option>
              ))}
            </select>
          )}
          <select className="rounded border border-stone-700 bg-stone-950 px-3 py-2" value={form.operation_type} onChange={(event) => setForm({ ...form, operation_type: event.target.value })}>
            <option value="IMPORT">Importación</option>
            <option value="EXPORT">Exportación</option>
            <option value="DISTRIBUTION_USA">Distribución USA</option>
          </select>
          <select className="rounded border border-stone-700 bg-stone-950 px-3 py-2" value={form.transport_mode} onChange={(event) => setForm({ ...form, transport_mode: event.target.value })}>
            <option>FTL</option>
            <option>LTL</option>
            <option>PARCEL</option>
          </select>
          <input className="rounded border border-stone-700 bg-stone-950 px-3 py-2" placeholder="Placa" value={form.tractor_plate} onChange={(event) => setForm({ ...form, tractor_plate: event.target.value })} />
          <input className="rounded border border-stone-700 bg-stone-950 px-3 py-2" placeholder="Caja" required value={form.trailer_number} onChange={(event) => setForm({ ...form, trailer_number: event.target.value })} />
          <input className="rounded border border-stone-700 bg-stone-950 px-3 py-2" placeholder="Sello de entrada" value={form.seal_number_in} onChange={(event) => setForm({ ...form, seal_number_in: event.target.value })} />
          <label className="text-sm text-stone-400 md:col-span-2">
            Tres fotos (tractor, caja, sello)
            <input className="mt-1 block w-full" type="file" accept="image/jpeg,image/png,image/webp" multiple onChange={(event) => setFiles([...event.target.files].slice(0, 3))} />
          </label>
          <button className="rounded bg-amber-500 px-3 py-2 font-medium text-stone-950" type="submit" disabled={checkIn.isPending}>
            Registrar ingreso
          </button>
        </form>
      )}
      {message && <p className="text-sm text-amber-300">{message}</p>}
      {error && <p className="text-sm text-rose-400">{error}</p>}
      <DataTable
        data={entries.data}
        columns={[
          { header: "Caja", accessorKey: "trailer_number" },
          { header: "Tipo", accessorKey: "operation_type" },
          { header: "Modo", accessorKey: "transport_mode" },
          { header: "Estatus", accessorKey: "status" },
          { header: "Andén", accessorKey: "dock_door" },
          {
            header: "Acciones",
            cell: ({ row }) =>
              canGuard(user) ? (
                <div className="flex flex-col gap-1">
                  <div className="flex gap-1">
                    <input className="w-20 rounded border border-stone-700 bg-stone-950 px-2 py-1" placeholder="Andén" value={dock[row.original.id] || ""} onChange={(event) => setDock({ ...dock, [row.original.id]: event.target.value })} />
                    <button type="button" className="rounded border border-stone-700 px-2 py-1" onClick={() => act(`/api/v1/yard/entries/${row.original.id}/dock`, { dock_door: dock[row.original.id] })}>Asignar</button>
                  </div>
                  <div className="flex gap-1">
                    <input className="w-24 rounded border border-stone-700 bg-stone-950 px-2 py-1" placeholder="Sello salida" value={sealOut[row.original.id] || ""} onChange={(event) => setSealOut({ ...sealOut, [row.original.id]: event.target.value })} />
                    <button type="button" className="rounded border border-stone-700 px-2 py-1" onClick={() => act(`/api/v1/yard/entries/${row.original.id}/checkout`, { seal_number_out: sealOut[row.original.id] })}>Salida</button>
                  </div>
                </div>
              ) : null,
          },
        ]}
      />
    </section>
  );
}
