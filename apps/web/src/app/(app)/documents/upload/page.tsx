'use client';
import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { PageHeader } from '@/components/app-shell';
import { Alert, Panel } from '@/components/ui/feedback';
import { Button } from '@/components/ui/button';
import { Input, Label } from '@/components/ui/form-controls';
import { apiRequest } from '@/lib/api/client';
import type { DocumentRow } from '@/lib/api/documents';

export default function UploadPage() {
  const router = useRouter(),
    cache = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const error =
    file &&
    (!['application/pdf', 'image/jpeg', 'image/png'].includes(file.type) ||
      file.size > 2 * 1024 * 1024 ||
      file.size === 0)
      ? 'Choose a nonempty PDF, PNG or JPEG up to 2 MiB.'
      : null;
  const upload = useMutation({
    mutationFn: async (selected: File) => {
      const data = new FormData();
      data.append('file', selected);
      return apiRequest<DocumentRow>('/documents', { method: 'POST', body: data });
    },
    onSuccess: (doc) => {
      void cache.invalidateQueries({ queryKey: ['documents'] });
      router.push('/documents/' + doc.id);
    },
  });
  return (
    <>
      <PageHeader title="Upload document" />
      <Panel title="Bill of lading" description="PDF, PNG or JPEG. Up to 2 MiB and 5 pages.">
        <form
          className="max-w-lg space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (file && !error) upload.mutate(file);
          }}
        >
          <Label htmlFor="bill">Document file</Label>
          <Input
            id="bill"
            type="file"
            accept="application/pdf,image/jpeg,image/png"
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null);
              upload.reset();
            }}
          />
          {(error || upload.error) && <Alert>{error || upload.error?.message}</Alert>}
          <Button type="submit" disabled={!file || !!error} loading={upload.isPending}>
            Upload
          </Button>
        </form>
      </Panel>
    </>
  );
}
