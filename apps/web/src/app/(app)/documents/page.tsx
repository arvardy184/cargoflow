'use client';
import Link from 'next/link';
import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { PageHeader } from '@/components/app-shell';
import { Button } from '@/components/ui/button';
import { Alert, EmptyState, Panel } from '@/components/ui/feedback';
import { Pagination } from '@/components/ui/pagination';
import { apiRequest } from '@/lib/api/client';
import { DocumentRow, stateLabel } from '@/lib/api/documents';
import type { Paginated } from '@/lib/api/types';

export default function DocumentsPage() {
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: ['documents', page],
    queryFn: ({ signal }) =>
      apiRequest<Paginated<DocumentRow>>('/documents', { query: { page }, signal }),
  });
  return (
    <>
      <PageHeader
        title="Documents"
        description="Review bills of lading and prepare shipment drafts."
        actions={
          <Button asChild>
            <Link href="/documents/upload">Upload document</Link>
          </Button>
        }
      />
      <Panel title="Inbox">
        {query.isPending ? (
          <p>Loading documents…</p>
        ) : query.isError ? (
          <Alert>{query.error.message}</Alert>
        ) : (
          <>
            {!query.data.data.length ? (
              <EmptyState title="No documents yet">Upload a bill of lading to begin.</EmptyState>
            ) : (
              <ul className="divide-y divide-line">
                {query.data.data.map((d) => (
                  <li key={d.id} className="flex justify-between gap-3 py-3">
                    <Link
                      className="break-all text-harbor hover:underline"
                      href={'/documents/' + d.id}
                    >
                      {d.filename}
                    </Link>
                    <span className="text-sm text-muted">{stateLabel[d.status]}</span>
                  </li>
                ))}
              </ul>
            )}
            <Pagination meta={query.data.meta} onPageChange={setPage} noun="documents" />
          </>
        )}
      </Panel>
    </>
  );
}
