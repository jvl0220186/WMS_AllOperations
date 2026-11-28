import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, errorMessage } from "../api";
import DataTable from "../components/DataTable";

function Field({ label, children }) {
  return (
    <label className="block text-sm">
      <span className="text-stone-400">{label}</span>
      {children}
    </label>
  );
}

const input = "mt-1 w-full rounded border border-stone-700 bg-stone-950 px-3 py-2";

export default function Configuracion() {
  const queryClient = useQueryClient();
  const clients = useQuery({ queryKey: ["clients"], queryFn: () => api("/api/v1/clients") });
  const zones = useQuery({ queryKey: ["zones"], queryFn: () => api("/api/v1/zones") });
  const locations = useQuery({ queryKey: ["locations"], queryFn: () => api("/api/v1/locations") });
  const rules = useQuery({ queryKey: ["rules"], queryFn: () => api("/api/v1/notification-rules") });
  const [error, setError] = useState("");
  const [clientForm, setClientForm] = useState({ code: "", name: "", tax_id: "" });
  const [ruleClient, setRuleClient] = useState("");
  const yardRule = useQuery({
    queryKey: ["yard-rule", ruleClient],
    queryFn: () => api(`/api/v1/clients/${ruleClient}/yard-rules`),
    enabled: Boolean(ruleClient),
  });
  const [zoneForm, setZoneForm] = useState({ code: "", name: "", zone_type: "GENERAL" });
  const [locationForm, setLocationForm] = useState({ zone_id: "", barcode: "", aisle: "A01", rack: "R01", level: "N1", pick_sequence: 10, max_pallets: 1 });
  const [skuForm, setSkuForm] = useState({ client_id: "", part_number: "", description_en: "", default_uom: "PCS" });

  const save = useMutation({
    mutationFn: ({ path, method, body }) => api(path, { method, body }),
    onSuccess: () => {
      setError("");
      queryClient.invalidateQueries();
    },
    onError: (err) => setError(errorMessage(err)),
  });

  return (
    <section className="space-y-8">
      <h1 className="text-xl">Configuración</h1>
      {error && <p className="text-sm text-rose-400">{error}</p>}
      <form
        className="grid gap-3 rounded border border-stone-800 bg-stone-900 p-4 md:grid-cols-4"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate({ path: "/api/v1/clients", method: "POST", body: { ...clientForm, tax_id: clientForm.tax_id || null } });
        }}
      >
        <h2 className="md:col-span-4 font-medium">Cliente</h2>
        <Field label="Código"><input className={input} value={clientForm.code} onChange={(event) => setClientForm({ ...clientForm, code: event.target.value })} required /></Field>
        <Field label="Nombre"><input className={input} value={clientForm.name} onChange={(event) => setClientForm({ ...clientForm, name: event.target.value })} required /></Field>
        <Field label="Tax ID"><input className={input} value={clientForm.tax_id} onChange={(event) => setClientForm({ ...clientForm, tax_id: event.target.value })} /></Field>
        <button className="self-end rounded bg-amber-500 px-3 py-2 text-stone-950" type="submit">Crear</button>
      </form>
      <DataTable data={clients.data} columns={[{ header: "Código", accessorKey: "code" }, { header: "Nombre", accessorKey: "name" }, { header: "Activo", cell: ({ row }) => (row.original.is_active ? "Sí" : "No") }]} />

      <form
        className="grid gap-3 rounded border border-stone-800 bg-stone-900 p-4 md:grid-cols-3"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate({
            path: `/api/v1/clients/${ruleClient}/yard-rules`,
            method: "PUT",
            body: {
              ...yardRule.data,
              daily_demurrage_rate: yardRule.data.daily_demurrage_rate,
            },
          });
        }}
      >
        <h2 className="md:col-span-3 font-medium">Regla de patio</h2>
        <select className={input} value={ruleClient} onChange={(event) => setRuleClient(event.target.value)}>
          <option value="">Cliente</option>
          {(clients.data || []).map((client) => <option key={client.id} value={client.id}>{client.code}</option>)}
        </select>
        {yardRule.data && (
          <>
            <Field label="Cupo"><input className={input} type="number" value={yardRule.data.max_trailers_allowed} onChange={(event) => queryClient.setQueryData(["yard-rule", ruleClient], { ...yardRule.data, max_trailers_allowed: Number(event.target.value) })} /></Field>
            <Field label="Alerta %"><input className={input} type="number" value={yardRule.data.warning_threshold_pct} onChange={(event) => queryClient.setQueryData(["yard-rule", ruleClient], { ...yardRule.data, warning_threshold_pct: Number(event.target.value) })} /></Field>
            <Field label="Horas libres"><input className={input} type="number" value={yardRule.data.free_stay_hours} onChange={(event) => queryClient.setQueryData(["yard-rule", ruleClient], { ...yardRule.data, free_stay_hours: Number(event.target.value) })} /></Field>
            <Field label="Tarifa diaria USD"><input className={input} value={yardRule.data.daily_demurrage_rate} onChange={(event) => queryClient.setQueryData(["yard-rule", ruleClient], { ...yardRule.data, daily_demurrage_rate: event.target.value })} /></Field>
            <button className="self-end rounded bg-amber-500 px-3 py-2 text-stone-950" type="submit">Guardar regla</button>
          </>
        )}
      </form>

      <form className="grid gap-3 rounded border border-stone-800 bg-stone-900 p-4 md:grid-cols-4" onSubmit={(event) => { event.preventDefault(); save.mutate({ path: "/api/v1/zones", method: "POST", body: zoneForm }); }}>
        <h2 className="md:col-span-4 font-medium">Zona</h2>
        <input className={input} placeholder="Código" value={zoneForm.code} onChange={(event) => setZoneForm({ ...zoneForm, code: event.target.value })} required />
        <input className={input} placeholder="Nombre" value={zoneForm.name} onChange={(event) => setZoneForm({ ...zoneForm, name: event.target.value })} required />
        <select className={input} value={zoneForm.zone_type} onChange={(event) => setZoneForm({ ...zoneForm, zone_type: event.target.value })}>
          {["GENERAL", "HAZMAT", "INBOND", "QUARANTINE", "DAMAGED", "CLIENT_DEDICATED"].map((type) => <option key={type}>{type}</option>)}
        </select>
        <button className="rounded bg-amber-500 px-3 py-2 text-stone-950" type="submit">Crear zona</button>
      </form>
      <DataTable data={zones.data} columns={[{ header: "Código", accessorKey: "code" }, { header: "Nombre", accessorKey: "name" }, { header: "Tipo", accessorKey: "zone_type" }]} />

      <form className="grid gap-3 rounded border border-stone-800 bg-stone-900 p-4 md:grid-cols-4" onSubmit={(event) => { event.preventDefault(); save.mutate({ path: "/api/v1/locations", method: "POST", body: { ...locationForm, pick_sequence: Number(locationForm.pick_sequence), max_pallets: Number(locationForm.max_pallets) } }); }}>
        <h2 className="md:col-span-4 font-medium">Ubicación</h2>
        <select className={input} value={locationForm.zone_id} onChange={(event) => setLocationForm({ ...locationForm, zone_id: event.target.value })} required>
          <option value="">Zona</option>
          {(zones.data || []).map((zone) => <option key={zone.id} value={zone.id}>{zone.code}</option>)}
        </select>
        <input className={input} placeholder="Código de barras" value={locationForm.barcode} onChange={(event) => setLocationForm({ ...locationForm, barcode: event.target.value })} required />
        <input className={input} placeholder="Secuencia de picking" type="number" value={locationForm.pick_sequence} onChange={(event) => setLocationForm({ ...locationForm, pick_sequence: event.target.value })} />
        <button className="rounded bg-amber-500 px-3 py-2 text-stone-950" type="submit">Crear ubicación</button>
      </form>
      <DataTable data={locations.data} columns={[{ header: "Código", accessorKey: "barcode" }, { header: "Zona", accessorKey: "zone_code" }, { header: "Secuencia", accessorKey: "pick_sequence" }, { header: "Ocupación", cell: ({ row }) => `${row.original.current_pallets}/${row.original.max_pallets}` }]} />

      <form className="grid gap-3 rounded border border-stone-800 bg-stone-900 p-4 md:grid-cols-4" onSubmit={(event) => { event.preventDefault(); save.mutate({ path: "/api/v1/skus", method: "POST", body: skuForm }); }}>
        <h2 className="md:col-span-4 font-medium">SKU</h2>
        <select className={input} value={skuForm.client_id} onChange={(event) => setSkuForm({ ...skuForm, client_id: event.target.value })} required>
          <option value="">Cliente</option>
          {(clients.data || []).map((client) => <option key={client.id} value={client.id}>{client.code}</option>)}
        </select>
        <input className={input} placeholder="Número de parte" value={skuForm.part_number} onChange={(event) => setSkuForm({ ...skuForm, part_number: event.target.value })} required />
        <input className={input} placeholder="Descripción EN" value={skuForm.description_en} onChange={(event) => setSkuForm({ ...skuForm, description_en: event.target.value })} required />
        <button className="rounded bg-amber-500 px-3 py-2 text-stone-950" type="submit">Crear SKU</button>
      </form>

      <div>
        <h2 className="mb-2 font-medium">Matriz de alertas</h2>
        <p className="mb-2 text-sm text-stone-400">El SLA escala en la bitácora. WhatsApp, voz y push no tienen proveedor en este corte.</p>
        <DataTable
          data={rules.data}
          columns={[
            { header: "Evento", accessorKey: "event_code" },
            { header: "Severidad", accessorKey: "severity" },
            { header: "Rol", accessorKey: "target_role" },
            { header: "SLA min", accessorKey: "sla_minutes" },
            { header: "Activa", cell: ({ row }) => (row.original.is_active ? "Sí" : "No") },
          ]}
        />
      </div>
    </section>
  );
}
