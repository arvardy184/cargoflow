import { z } from 'zod';
import { DomainError } from '../common/errors/domain-error';
import { isValidContainerNumber } from '../containers/domain/container-number';
import { assertValidRoute } from '../shipments/domain/shipment-lifecycle';

const text = z.string().trim().min(1).max(200);
export const fieldsSchema = z.strictObject({
  documentNumber: text.nullable(),
  shipperName: text.nullable(),
  consigneeName: text.nullable(),
  originPort: text.nullable(),
  destinationPort: text.nullable(),
  containerNumbers: z.array(text).max(32),
  grossWeight: text.nullable(),
  weightUnit: text.nullable(),
  documentDate: text.nullable(),
  estimatedDeliveryAt: text.nullable(),
});
export type Fields = z.infer<typeof fieldsSchema>;
const line = z.strictObject({
  page: z.number().int().min(1).max(5),
  text: z.string().max(500),
  method: z.enum(['embedded', 'ocr']),
  ocrConfidence: z.number().min(0).max(100).nullable(),
});
export const extractionSchema = z.strictObject({
  fields: fieldsSchema,
  evidence: z.partialRecord(fieldsSchema.keyof(), z.array(line).max(600)),
  warnings: z.array(z.string().max(200)).max(600),
  pages: z.number().int().min(1).max(5),
  mode: z.enum(['baseline', 'mock', 'llm']),
  model: text,
  preview: z
    .string()
    .max(600000)
    .regex(/^\/9j\/[A-Za-z0-9+/=]+$/),
});
export const versionSchema = z.strictObject({ version: z.number().int().positive() });
export const reviewSchema = versionSchema.extend({ fields: fieldsSchema });
export const draftSchema = versionSchema.extend({
  customerId: z.string().min(1).max(30),
  containerNumber: text,
  estimatedDeliveryAt: z.iso.datetime({ offset: true }).optional(),
});
export const MAX_BYTES = 2 * 1024 * 1024;
export type Upload = { originalname: string; mimetype: string; buffer: Buffer };
const signatures: Record<string, Buffer> = {
  'application/pdf': Buffer.from('%PDF-'),
  'image/png': Buffer.from('89504e470d0a1a0a', 'hex'),
  'image/jpeg': Buffer.from('ffd8ff', 'hex'),
};

export function validateUpload(file?: Upload) {
  if (!file?.buffer.length) throw new DomainError('VALIDATION_ERROR', 'Choose a document.');
  if (file.buffer.length > MAX_BYTES)
    throw new DomainError('PAYLOAD_TOO_LARGE', 'Maximum upload is 2 MiB.');
  const prefix = signatures[file.mimetype];
  if (!prefix || !file.buffer.subarray(0, prefix.length).equals(prefix))
    throw new DomainError(
      'UNSUPPORTED_MEDIA_TYPE',
      'Expected a PDF, PNG or JPEG with a matching signature.',
    );
  return (
    file.originalname
      .split(/[\\/]/)
      .pop()
      ?.replace(/[^\p{L}\p{N}_. -]/gu, '_')
      .slice(0, 120) || 'document'
  );
}
export function parse<T>(schema: z.ZodType<T>, value: unknown): T {
  const result = schema.safeParse(value);
  if (!result.success)
    throw new DomainError(
      'VALIDATION_ERROR',
      'Invalid document fields.',
      result.error.issues.map((i) => ({ field: i.path.join('.'), messages: [i.message] })),
    );
  return result.data;
}

export function fieldFindings(f: Fields) {
  const errors: { field: keyof Fields; message: string }[] = [];
  function add(field: keyof Fields, message: string) {
    errors.push({ field, message });
  }
  for (const [key, value] of Object.entries(f)) {
    if (key !== 'estimatedDeliveryAt' && (!value || !value.length))
      add(key as keyof Fields, key + ' is required.');
  }
  if (f.originPort && f.destinationPort) {
    try {
      assertValidRoute(f.originPort, f.destinationPort);
    } catch {
      add('destinationPort', 'Origin and destination must differ.');
    }
    for (const key of ['originPort', 'destinationPort'] as const) {
      const port = f[key]!;
      if (port.length < 2 || port.length > 100)
        add(key, 'Port names must contain 2–100 characters.');
    }
  }
  for (const n of f.containerNumbers)
    if (!isValidContainerNumber(n)) add('containerNumbers', 'Invalid ISO 6346 number: ' + n);
  if (f.grossWeight && (!/^\d+(\.\d+)?$/.test(f.grossWeight) || Number(f.grossWeight) <= 0))
    add('grossWeight', 'Gross weight must be a positive decimal.');
  if (f.weightUnit && !['KG', 'LB', 'T'].includes(f.weightUnit))
    add('weightUnit', 'Weight unit must be KG, LB or T.');
  if (f.documentDate && !z.iso.date().safeParse(f.documentDate).success)
    add('documentDate', 'Document date must be YYYY-MM-DD.');
  if (
    f.estimatedDeliveryAt &&
    !z.iso.datetime({ offset: true }).safeParse(f.estimatedDeliveryAt).success
  )
    add('estimatedDeliveryAt', 'ETA must be an ISO timestamp including a timezone.');
  return errors;
}

export function issues(f: Fields) {
  return fieldFindings(f).map((e) => e.message);
}

export function routeDifferences(
  fields: Fields,
  reference: { originPort: string; destinationPort: string },
): string[] {
  const normalize = (port: string | null) => port?.trim().replace(/\s+/g, ' ').toLowerCase();
  return (['originPort', 'destinationPort'] as const).filter(
    (k) => normalize(fields[k]) !== normalize(reference[k]),
  );
}
