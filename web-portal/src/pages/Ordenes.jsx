import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, formatWhen, newKey } from "../api";
import { canApprove, canConfigure, useAuth } from "../auth";
import DataTable from "../components/DataTable";

export default function Ordenes() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const orders = useQuery({ queryKey: ["orders"], queryFn: () => api("/api/v1/service-orders") });
  const action = useMutation({
    mutationFn: (path) => api(path, { method: "POST", idempotencyKey: newKey() }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["orders"] });
      queryClient.invalidateQueries({ queryKey: ["entries"] });
    },
  });

  return (
    <section>
      <h1 className="mb-4 text-xl">Órdenes de servicio</h1>
      {action.error && <p className="mb-3 text-sm text-rose-400">{action.error.message}</p>}
      <DataTable
        data={orders.data}
        columns={[
          { header: "OS", accessorKey: "os_number" },
          { header: "Cargo", accessorKey: "charge_type" },
          { header: "Monto", cell: ({ row }) => `${row.original.amount} ${row.original.currency}` },
          { header: "Estatus", accessorKey: "status" },
          { header: "Alta", cell: ({ row }) => formatWhen(row.original.created_at) },
          { header: "Notas", accessorKey: "notes" },
          {
            header: "",
            cell: ({ row }) => (
              <div className="flex gap-2">
                {canApprove(user) && row.original.status === "PENDING_APPROVAL" && (
                  <button type="button" className="rounded bg-amber-500 px-2 py-1 text-stone-950" onClick={() => action.mutate(`/api/v1/service-orders/${row.original.id}/approve`)}>
                    Aprobar
                  </button>
                )}
                {canConfigure(user) && row.original.status === "APPROVED" && (
                  <button type="button" className="rounded border border-stone-700 px-2 py-1" onClick={() => action.mutate(`/api/v1/service-orders/${row.original.id}/bill`)}>
                    Facturar
                  </button>
                )}
              </div>
            ),
          },
        ]}
      />
    </section>
  );
}
