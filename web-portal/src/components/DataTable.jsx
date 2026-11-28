import { flexRender, getCoreRowModel, useReactTable } from "@tanstack/react-table";

export default function DataTable({ columns, data }) {
  const table = useReactTable({ data: data || [], columns, getCoreRowModel: getCoreRowModel() });
  return (
    <div className="overflow-auto rounded border border-stone-800">
      <table className="min-w-full text-left text-sm">
        <thead className="bg-stone-900 text-stone-400">
          {table.getHeaderGroups().map((group) => (
            <tr key={group.id}>
              {group.headers.map((header) => (
                <th key={header.id} className="px-3 py-2 font-medium">
                  {flexRender(header.column.columnDef.header, header.getContext())}
                </th>
              ))}
            </tr>
          ))}
        </thead>
        <tbody>
          {table.getRowModel().rows.map((row) => (
            <tr key={row.id} className="border-t border-stone-800">
              {row.getVisibleCells().map((cell) => (
                <td key={cell.id} className="px-3 py-2 align-top">
                  {flexRender(cell.column.columnDef.cell, cell.getContext())}
                </td>
              ))}
            </tr>
          ))}
          {table.getRowModel().rows.length === 0 && (
            <tr>
              <td className="px-3 py-6 text-stone-500" colSpan={columns.length}>
                Sin registros
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
