export const fieldLabels = {
  documentNumber: 'Document number',
  shipperName: 'Shipper',
  consigneeName: 'Consignee',
  originPort: 'Origin port',
  destinationPort: 'Destination port',
  containerNumbers: 'Container numbers',
  grossWeight: 'Gross weight',
  weightUnit: 'Weight unit',
  documentDate: 'Document date',
  estimatedDeliveryAt: 'Estimated delivery (ISO timestamp)',
};
export type Field = keyof typeof fieldLabels;
export type DocumentFields = Record<Exclude<Field, 'containerNumbers'>, string | null> & {
  containerNumbers: string[];
};
export type DocumentState =
  'UPLOADED' | 'PROCESSING' | 'REVIEW_REQUIRED' | 'APPROVED' | 'REJECTED' | 'FAILED';
export const stateLabel: Record<DocumentState, string> = {
  UPLOADED: 'Uploaded',
  PROCESSING: 'Processing',
  REVIEW_REQUIRED: 'Review required',
  APPROVED: 'Approved',
  REJECTED: 'Rejected',
  FAILED: 'Failed',
};
export interface DocumentRow {
  id: string;
  filename: string;
  status: DocumentState;
  version: number;
  shipmentId: string | null;
}
export interface Bill extends DocumentRow {
  fields: DocumentFields | null;
  fieldFindings: { field: Field; message: string }[];
  canProcess: boolean;
  failure: string | null;
  issues: string[];
  extraction: {
    model: string;
    pages: number;
    warnings: string[];
    fields: DocumentFields;
    evidence: Partial<
      Record<Field, { page: number; text: string; method: string; ocrConfidence: number | null }[]>
    >;
  } | null;
  matches: {
    customers: { id: string; companyName: string }[];
    containers: { id: string; containerNumber: string; shipments: { id: string }[] }[];
    warnings: string[];
  } | null;
  history: {
    actor: { fullName: string };
    createdAt: string;
    afterData: { status: DocumentState; operation?: string; fields?: DocumentFields };
  }[];
}
