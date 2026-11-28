'use client';
import { useState } from 'react';
import { useParams } from 'next/navigation';
import Image from 'next/image';
import { ReviewFields } from '@/components/documents/review-fields';
import Link from 'next/link';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { PageHeader } from '@/components/app-shell';
import { Button } from '@/components/ui/button';
import { Alert, Panel } from '@/components/ui/feedback';
import { Input, Select, Label } from '@/components/ui/form-controls';
import { apiRequest, isApiError } from '@/lib/api/client';
import { type Bill, stateLabel } from '@/lib/api/documents';
import { formatDateTime } from '@/lib/format';

type Command = (action: string, extra?: Record<string, unknown>) => void;

function Draft({ doc, busy, command }: { doc: Bill; busy: boolean; command: Command }) {
  const [customerId, customer] = useState(''),
    [containerNumber, container] = useState(''),
    [eta, setEta] = useState('');
  if (doc.shipmentId)
    return (
      <Button asChild>
        <Link href={'/shipments/' + doc.shipmentId}>Open draft shipment</Link>
      </Button>
    );
  return (
    <Panel
      title="Create draft shipment"
      description="Select the registered customer and one available container from the approved bill."
    >
      <form
        className="grid max-w-xl gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          command('draft', {
            customerId,
            containerNumber,
            ...(eta ? { estimatedDeliveryAt: new Date(eta).toISOString() } : {}),
          });
        }}
      >
        <Label htmlFor="customer">Matching customer</Label>
        <Select
          id="customer"
          required
          value={customerId}
          onChange={(e) => customer(e.target.value)}
        >
          <option value="">Select a customer</option>
          {doc.matches?.customers.map((c) => (
            <option key={c.id} value={c.id}>
              {c.companyName}
            </option>
          ))}
        </Select>
        <Label htmlFor="container">Matching container</Label>
        <Select
          id="container"
          required
          value={containerNumber}
          onChange={(e) => container(e.target.value)}
        >
          <option value="">Select a container</option>
          {doc.matches?.containers.map((c) => (
            <option key={c.id} disabled={!!c.shipments.length} value={c.containerNumber}>
              {c.containerNumber}
              {c.shipments.length ? ' (in use)' : ''}
            </option>
          ))}
        </Select>
        {!doc.fields?.estimatedDeliveryAt && (
          <>
            <Label htmlFor="eta">Shipment ETA (local time)</Label>
            <Input
              id="eta"
              required
              type="datetime-local"
              value={eta}
              onChange={(e) => setEta(e.target.value)}
            />
          </>
        )}
        <Button
          type="submit"
          disabled={
            busy || !customerId || !containerNumber || (!doc.fields?.estimatedDeliveryAt && !eta)
          }
        >
          Create draft
        </Button>
      </form>
    </Panel>
  );
}

export default function DocumentPage() {
  const { id } = useParams<{ id: string }>(),
    cache = useQueryClient();
  const key = ['document', id],
    path = '/documents/' + encodeURIComponent(id);
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => apiRequest<Bill>(path, { signal }),
    refetchInterval: (q) => (q.state.data?.status === 'PROCESSING' ? 3000 : false),
  });
  const action = useMutation({
    mutationFn: ({
      name,
      extra,
      version,
    }: {
      name: string;
      extra: Record<string, unknown>;
      version: number;
    }) =>
      apiRequest<Bill>(path + '/' + name, {
        method: name === 'review' ? 'PATCH' : 'POST',
        body: { version, ...extra },
      }),
    onSuccess: (d) => {
      cache.setQueryData(key, d);
      void cache.invalidateQueries({ queryKey: ['documents'] });
      if (d.shipmentId) void cache.invalidateQueries();
    },
    onError: (e) => {
      if (isApiError(e) && e.status === 409) void query.refetch();
    },
  });
  if (query.isPending) return <p>Loading document…</p>;
  if (query.isError) return <Alert>{query.error.message}</Alert>;
  const doc = query.data,
    busy = action.isPending;
  const command: Command = (name, extra = {}) =>
    action.mutate({ name, extra, version: doc.version });
  const warnings = [
    ...doc.issues,
    ...(doc.extraction?.warnings ?? []),
    ...(doc.matches?.warnings ?? []),
  ];
  return (
    <>
      <PageHeader
        title={doc.filename}
        description={stateLabel[doc.status]}
        actions={
          <Button asChild variant="secondary">
            <a href={'/api' + path + '/file'} download>
              Download original
            </a>
          </Button>
        }
      />
      <div className="space-y-4">
        {action.error && <Alert>{action.error.message}</Alert>}
        {doc.failure && <Alert>{doc.failure}</Alert>}
        {(doc.status === 'PROCESSING' ||
          (action.isPending && action.variables?.name === 'process')) && (
          <Alert tone="info">Processing document…</Alert>
        )}
        {doc.canProcess && (
          <Button loading={busy} onClick={() => command('process')}>
            {doc.status === 'UPLOADED' ? 'Extract fields' : 'Retry extraction'}
          </Button>
        )}
        {warnings.length > 0 && (
          <Alert tone="info" title="Validation findings">
            <ul className="list-disc pl-4">
              {warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          </Alert>
        )}
        {doc.fields && (
          <div className="grid items-start gap-4 xl:grid-cols-[minmax(240px,1fr)_2fr]">
            <Panel title="Document preview" description={'Page 1 of ' + doc.extraction?.pages}>
              <Image
                unoptimized
                src={'/api' + path + '/preview'}
                alt="First page of bill of lading"
                width={760}
                height={960}
                className="h-auto w-full"
              />
            </Panel>
            <ReviewFields key={doc.version} doc={doc} command={command} busy={busy} />
          </div>
        )}
        {doc.status === 'APPROVED' && <Draft doc={doc} command={command} busy={busy} />}
        <Panel title="Review history">
          <ol className="space-y-2 text-sm">
            {doc.history.map((h, i) => (
              <li key={i}>
                {h.afterData.operation ??
                  (h.afterData.fields ? 'Corrections saved' : stateLabel[h.afterData.status])}{' '}
                · {h.actor.fullName} · {formatDateTime(h.createdAt)}
              </li>
            ))}
          </ol>
        </Panel>
      </div>
    </>
  );
}
