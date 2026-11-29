import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, errorMessage, formatWhen, newKey, sha256Hex } from "../api";
import { canWarehouse, useAuth } from "../auth";
import DataTable from "../components/DataTable";

export default function Documentos() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const operations = useQuery({ queryKey: ["operations"], queryFn: () => api("/api/v1/operations") });
  const [operationId, setOperationId] = useState("");
  const [docType, setDocType] = useState("PACKING_LIST");
  const [error, setError] = useState("");
  const documents = useQuery({
    queryKey: ["documents", operationId],
    queryFn: () => api(`/api/v1/operations/${operationId}/documents`),
    enabled: Boolean(operationId),
  });

  async function upload(event) {
    event.preventDefault();
    const file = event.target.file.files[0];
    if (!file) return;
    setError("");
    try {
      const body = new FormData();
      body.append("file", file);
      body.append("doc_type", docType);
      await api(`/api/v1/operations/${operationId}/documents`, {
        method: "POST",
        body,
        idempotencyKey: newKey(),
        headers: { "X-File-SHA256": await sha256Hex(file) },
      });
      event.target.reset();
      await queryClient.invalidateQueries({ queryKey: ["documents", operationId] });
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function openFile(id) {
    const signed = await api(`/api/v1/documents/${id}/url`);
    window.open(signed.url, "_blank", "noopener");
  }

  return (
    <section className="space-y-4">
      <h1 className="text-xl">Documentos</h1>
      <p className="text-sm text-stone-400">La extracción con Vertex queda pendiente hasta que exista un proyecto de Google Cloud. El archivo se guarda en MinIO y la URL firmada dura 15 minutos.</p>
      <select className="rounded border border-stone-700 bg-stone-950 px-3 py-2" value={operationId} onChange={(event) => setOperationId(event.target.value)}>
        <option value="">Operación</option>
        {(operations.data || []).map((operation) => (
          <option key={operation.id} value={operation.id}>{operation.folio}</option>
        ))}
      </select>
      {operationId && canWarehouse(user) && (
        <form className="flex flex-wrap items-end gap-2" onSubmit={upload}>
          <select className="rounded border border-stone-700 bg-stone-950 px-3 py-2" value={docType} onChange={(event) => setDocType(event.target.value)}>
            <option value="PACKING_LIST">Packing list</option>
            <option value="COMMERCIAL_INVOICE">Factura</option>
            <option value="BOL">BOL</option>
            <option value="PEDIMENTO_LAYOUT">Layout de pedimento</option>
            <option value="PEDIMENTO_RESPONSE">Respuesta de pedimento</option>
          </select>
          <input name="file" type="file" accept="image/jpeg,image/png,image/webp,application/pdf" required />
          <button className="rounded bg-amber-500 px-3 py-2 text-stone-950" type="submit">Subir</button>
        </form>
      )}
      {error && <p className="text-sm text-rose-400">{error}</p>}
      <DataTable
        data={documents.data}
        columns={[
          { header: "Tipo", accessorKey: "doc_type" },
          { header: "Archivo", accessorKey: "original_filename" },
          { header: "Extracción", accessorKey: "extraction_status" },
          { header: "Alta", cell: ({ row }) => formatWhen(row.original.created_at) },
          { header: "", cell: ({ row }) => <button type="button" className="underline" onClick={() => openFile(row.original.id)}>Abrir</button> },
        ]}
      />
    </section>
  );
}
