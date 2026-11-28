'use client';
import { useState } from 'react';
import { Panel } from '@/components/ui/feedback';
import { Button } from '@/components/ui/button';
import { Label, Input } from '@/components/ui/form-controls';
import { type Bill, type DocumentFields, type Field, fieldLabels } from '@/lib/api/documents';
type Command = (action: string, extra?: Record<string, unknown>) => void;
export function ReviewFields({
  doc,
  busy,
  command,
}: {
  doc: Bill;
  busy: boolean;
  command: Command;
}) {
  const [fields, setFields] = useState<DocumentFields>(doc.fields!);
  const [containers, setContainers] = useState(fields.containerNumbers.join(', '));
  const edited = {
    ...fields,
    containerNumbers: containers
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean),
  };
  const dirty = JSON.stringify(edited) !== JSON.stringify(doc.fields);
  const editable = doc.status === 'REVIEW_REQUIRED';
  return (
    <Panel title="Extracted fields" description={doc.extraction?.model}>
      <div className="grid gap-4 sm:grid-cols-2">
        {(Object.keys(fieldLabels) as Field[]).map((key) => (
          <div key={key}>
            <Label htmlFor={key}>{fieldLabels[key]}</Label>
            <Input
              id={key}
              readOnly={!editable}
              aria-invalid={!dirty && doc.fieldFindings.some((f) => f.field === key)}
              disabled={busy}
              placeholder="Missing"
              value={key === 'containerNumbers' ? containers : (fields[key] ?? '')}
              onChange={(e) =>
                key === 'containerNumbers'
                  ? setContainers(e.target.value)
                  : setFields({ ...fields, [key]: e.target.value || null })
              }
            />
            {doc.extraction &&
              JSON.stringify(doc.fields?.[key]) !== JSON.stringify(doc.extraction.fields[key]) && (
                <p className="text-xs text-muted">
                  Originally extracted: {String(doc.extraction.fields[key] ?? 'Missing')}
                </p>
              )}
            {!dirty &&
              doc.fieldFindings
                .filter((f) => f.field === key)
                .map((f) => (
                  <p key={f.message} className="text-xs text-danger">
                    {f.message}
                  </p>
                ))}
            <div className="mt-1 text-xs text-muted">
              {(doc.extraction?.evidence[key] ?? []).map((line, i) => (
                <p key={i}>
                  Page {line.page} · {line.method}
                  {line.ocrConfidence !== null
                    ? ' · OCR ' + line.ocrConfidence.toFixed(0) + '/100'
                    : ''}{' '}
                  · {line.text}
                </p>
              ))}
              {!doc.extraction?.evidence[key]?.length && 'No source evidence'}
            </div>
          </div>
        ))}
      </div>
      {editable && (
        <div className="mt-5 flex flex-wrap gap-2">
          <Button
            variant="secondary"
            disabled={busy || !dirty}
            onClick={() => command('review', { fields: edited })}
          >
            Save corrections
          </Button>
          <Button
            disabled={busy || dirty || !!doc.issues.length}
            onClick={() => command('approve')}
          >
            Approve extraction
          </Button>
          <Button variant="danger" disabled={busy || dirty} onClick={() => command('reject')}>
            Reject extraction
          </Button>
        </div>
      )}
    </Panel>
  );
}
