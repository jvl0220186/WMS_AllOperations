import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, errorMessage, formatWhen, newKey } from "../api";
import { canApprove, canWarehouse, useAuth } from "../auth";
import DataTable from "../components/DataTable";

export default function Inventario() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const operations = useQuery({ queryKey: ["operations"], queryFn: () => api("/api/v1/operations") });
  const units = useQuery({ queryKey: ["units"], queryFn: () => api("/api/v1/inventory/units") });
  const entries = useQuery({ queryKey: ["entries"], queryFn: () => api("/api/v1/yard/entries") });
  const [operationId, setOperationId] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [uom, setUom] = useState("PCS");
  const [hazmat, setHazmat] = useState(false);
  const [lpn, setLpn] = useState("");
  const [location, setLocation] = useState("");
  const [selected, setSelected] = useState("");
  const [error, setError] = useState("");
  const ledger = useQuery({
    queryKey: ["ledger", selected],
    queryFn: () => api(`/api/v1/inventory/ledger?unit_id=${selected}`),
    enabled: Boolean(selected),
  });

  async function run(path, body) {
    setError("");
    try {
      const result = await api(path, { method: "POST", idempotencyKey: newKey(), body });
      await queryClient.invalidateQueries({ queryKey: ["units"] });
      await queryClient.invalidateQueries({ queryKey: ["operations"] });
      await queryClient.invalidateQueries({ queryKey: ["ledger"] });
      return result;
    } catch (err) {
      setError(errorMessage(err));
      return null;
    }
  }

  const openReceipt = useMutation({
    mutationFn: (yardEntryId) => api("/api/v1/operations", { method: "POST", idempotencyKey: newKey(), body: { yard_entry_id: yardEntryId, seal_number: null } }),
    onSuccess: (operation) => {
      setOperationId(operation.id);
      queryClient.invalidateQueries({ queryKey: ["operations"] });
    },
    onError: (err) => setError(errorMessage(err)),
  });

  return (
    <section className="space-y-5">
      <h1 className="text-xl">Inventario y kardex</h1>
      {error && <p className="text-sm text-rose-400">{error}</p>}
      {canWarehouse(user) && (
        <div className="grid gap-4 lg:grid-cols-2">
          <form
            className="space-y-2 rounded border border-stone-800 bg-stone-900 p-4"
            onSubmit={async (event) => {
              event.preventDefault();
              const created = await run("/api/v1/inventory/receipts", {
                operation_id: operationId,
                quantity,
                uom,
                is_hazmat: hazmat,
              });
              if (created) setLpn(created.lpn_barcode);
            }}
          >
            <h2 className="font-medium">Recibo</h2>
            <select className="w-full rounded border border-stone-700 bg-stone-950 px-3 py-2" value={operationId} onChange={(event) => setOperationId(event.target.value)} required>
              <option value="">Operación</option>
              {(operations.data || []).map((operation) => (
                <option key={operation.id} value={operation.id}>{operation.folio} · {operation.status}</option>
              ))}
            </select>
            <div className="flex gap-2">
              <input className="w-24 rounded border border-stone-700 bg-stone-950 px-3 py-2" value={quantity} onChange={(event) => setQuantity(event.target.value)} />
              <input className="w-24 rounded border border-stone-700 bg-stone-950 px-3 py-2" value={uom} onChange={(event) => setUom(event.target.value)} />
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={hazmat} onChange={(event) => setHazmat(event.target.checked)} /> Hazmat</label>
            </div>
            <button className="rounded bg-amber-500 px-3 py-2 text-stone-950" type="submit">Crear LPN</button>
            <div className="pt-2 text-sm text-stone-400">
              Abrir recibo desde una visita:
              <div className="mt-1 flex flex-wrap gap-2">
                {(entries.data || []).filter((entry) => ["IN_YARD", "AT_DOCK"].includes(entry.status)).map((entry) => (
                  <button key={entry.id} type="button" className="rounded border border-stone-700 px-2 py-1" onClick={() => openReceipt.mutate(entry.id)}>
                    {entry.trailer_number}
                  </button>
                ))}
              </div>
            </div>
          </form>
          <form
            className="space-y-2 rounded border border-stone-800 bg-stone-900 p-4"
            onSubmit={async (event) => {
              event.preventDefault();
              await run("/api/v1/inventory/putaway", { lpn_barcode: lpn, location_barcode: location });
            }}
          >
            <h2 className="font-medium">Put-away (doble escaneo)</h2>
            <input className="w-full rounded border border-stone-700 bg-stone-950 px-3 py-2" placeholder="LPN" value={lpn} onChange={(event) => setLpn(event.target.value)} />
            <input className="w-full rounded border border-stone-700 bg-stone-950 px-3 py-2" placeholder="Ubicación" value={location} onChange={(event) => setLocation(event.target.value)} />
            <div className="flex gap-2">
              <button className="rounded bg-amber-500 px-3 py-2 text-stone-950" type="submit">Ubicar</button>
              <button type="button" className="rounded border border-stone-700 px-3 py-2" onClick={() => run("/api/v1/inventory/ship", { lpn_barcode: lpn })}>Embarcar</button>
              {canApprove(user) && (
                <button type="button" className="rounded border border-stone-700 px-3 py-2" onClick={() => run("/api/v1/inventory/release", { lpn_barcode: lpn, notes: "Liberación desde portal" })}>Liberar</button>
              )}
            </div>
          </form>
        </div>
      )}
      <DataTable
        data={units.data}
        columns={[
          { header: "LPN", accessorKey: "lpn_barcode" },
          { header: "Cantidad", cell: ({ row }) => `${row.original.quantity} ${row.original.uom}` },
          { header: "Estatus", accessorKey: "status" },
          { header: "Hazmat", cell: ({ row }) => (row.original.is_hazmat ? "Sí" : "No") },
          { header: "Alta", cell: ({ row }) => formatWhen(row.original.created_at) },
          { header: "", cell: ({ row }) => <button type="button" className="underline" onClick={() => setSelected(row.original.id)}>Kardex</button> },
        ]}
      />
      {selected && (
        <div>
          <h2 className="mb-2 text-sm uppercase tracking-wide text-stone-400">Kardex</h2>
          <DataTable
            data={ledger.data?.items}
            columns={[
              { header: "Evento", accessorKey: "event_type" },
              { header: "Delta", accessorKey: "quantity_delta" },
              { header: "Cuando", cell: ({ row }) => formatWhen(row.original.created_at) },
              { header: "Notas", accessorKey: "notes" },
            ]}
          />
        </div>
      )}
    </section>
  );
}
