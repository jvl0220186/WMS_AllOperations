import { useQuery } from "@tanstack/react-query";
import { api, formatWhen } from "../api";
import DataTable from "../components/DataTable";

export default function Torre() {
  const occupancy = useQuery({ queryKey: ["occupancy"], queryFn: () => api("/api/v1/yard/occupancy"), refetchInterval: 15000 });
  const entries = useQuery({ queryKey: ["entries"], queryFn: () => api("/api/v1/yard/entries"), refetchInterval: 15000 });
  const orders = useQuery({ queryKey: ["orders", "PENDING_APPROVAL"], queryFn: () => api("/api/v1/service-orders?status=PENDING_APPROVAL"), refetchInterval: 15000 });
  const incidents = useQuery({ queryKey: ["incidents", "OPEN"], queryFn: () => api("/api/v1/incidents?status=OPEN"), refetchInterval: 15000 });

  const occupying = (occupancy.data || []).reduce((sum, row) => sum + row.occupying, 0);
  const cards = [
    ["Unidades en patio", occupying],
    ["OS pendientes", orders.data?.length ?? "—"],
    ["Incidencias abiertas", incidents.data?.length ?? "—"],
  ];

  return (
    <section>
      <h1 className="mb-4 text-xl">Torre de control</h1>
      <div className="mb-5 grid gap-3 sm:grid-cols-3">
        {cards.map(([label, value]) => (
          <article key={label} className="rounded border border-stone-800 bg-stone-900 p-4">
            <p className="text-sm text-stone-400">{label}</p>
            <p className="text-3xl tabular-nums">{value}</p>
          </article>
        ))}
      </div>
      <h2 className="mb-2 text-sm uppercase tracking-wide text-stone-400">Cupo por cliente</h2>
      <DataTable
        data={occupancy.data}
        columns={[
          { header: "Cliente", accessorKey: "client_code" },
          { header: "En patio", accessorKey: "occupying" },
          { header: "Cupo", accessorKey: "max_trailers_allowed" },
          { header: "Bloqueadas", accessorKey: "blocked" },
        ]}
      />
      <h2 className="mb-2 mt-6 text-sm uppercase tracking-wide text-stone-400">Visitas</h2>
      <DataTable
        data={entries.data}
        columns={[
          { header: "Caja", accessorKey: "trailer_number" },
          { header: "Estatus", accessorKey: "status" },
          { header: "Andén", accessorKey: "dock_door" },
          { header: "Ingreso", cell: ({ row }) => formatWhen(row.original.check_in_at) },
          { header: "Libre hasta", cell: ({ row }) => formatWhen(row.original.free_stay_expires_at) },
        ]}
      />
    </section>
  );
}
