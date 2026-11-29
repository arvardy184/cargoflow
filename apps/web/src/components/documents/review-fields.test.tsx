import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { expect, it, vi } from 'vitest';
import { renderWithClient, mockApi, apiErrorBody } from '@/test/utils';
import type { Bill } from '@/lib/api/documents';
import UploadPage from '@/app/(app)/documents/upload/page';
import { ReviewFields } from './review-fields';

vi.mock('next/navigation', () => ({ useRouter: () => ({ push: vi.fn() }) }));
const fields = {
  documentNumber: 'FBL-1',
  shipperName: 'Fictional Finch',
  consigneeName: null,
  originPort: null,
  destinationPort: null,
  containerNumbers: ['FICU1000010'],
  grossWeight: null,
  weightUnit: null,
  documentDate: null,
  estimatedDeliveryAt: null,
};
const doc: Bill = {
  id: 'doc',
  version: 3,
  filename: 'bill.pdf',
  status: 'REVIEW_REQUIRED',
  shipmentId: null,
  failure: null,
  canProcess: false,
  fields,
  fieldFindings: [],
  issues: ['Missing consignee'],
  matches: null,
  history: [],
  extraction: {
    fields,
    model: 'test',
    pages: 1,
    warnings: [],
    evidence: {
      documentNumber: [{ page: 1, text: 'B/L No: FBL-1', method: 'embedded', ocrConfidence: null }],
    },
  },
};
it('shows extracted values, source evidence and saves edits before approval', async () => {
  const cmd = vi.fn();
  renderWithClient(<ReviewFields doc={doc} command={cmd} busy={false} />);
  expect(screen.getByLabelText('Document number')).toHaveValue('FBL-1');
  expect(screen.getByText(/B\/L No: FBL-1/)).toBeVisible();
  expect(screen.getByRole('button', { name: 'Approve extraction' })).toBeDisabled();
  await userEvent.type(screen.getByLabelText('Consignee'), 'Fictional Wren');
  await userEvent.click(screen.getByRole('button', { name: 'Save corrections' }));
  expect(cmd).toHaveBeenCalledWith('review', {
    fields: { ...fields, consigneeName: 'Fictional Wren' },
  });
});
it('shows approved fields read-only', () => {
  renderWithClient(
    <ReviewFields doc={{ ...doc, status: 'APPROVED' }} command={vi.fn()} busy={false} />,
  );
  expect(screen.getByLabelText('Shipper')).toHaveAttribute('readonly');
  expect(screen.queryByRole('button', { name: 'Approve extraction' })).toBeNull();
});
it('blocks an oversized upload and shows duplicate errors from the API', async () => {
  mockApi({
    'POST /documents': {
      status: 409,
      body: apiErrorBody(409, 'DUPLICATE_RESOURCE', 'Document already exists.'),
    },
  });
  renderWithClient(<UploadPage />);
  const input = screen.getByLabelText('Document file');
  await userEvent.upload(
    input,
    new File([new Uint8Array(2097153)], 'big.pdf', { type: 'application/pdf' }),
  );
  expect(screen.getByRole('button', { name: 'Upload' })).toBeDisabled();
  await userEvent.upload(input, new File(['%PDF-small'], 'small.pdf', { type: 'application/pdf' }));
  await userEvent.click(screen.getByRole('button', { name: 'Upload' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Document already exists.');
});
