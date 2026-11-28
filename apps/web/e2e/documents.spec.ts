import { readFileSync } from 'node:fs';
import { randomUUID } from 'node:crypto';
import { resolve } from 'node:path';
import { expect, test } from '@playwright/test';

test('operator extracts a bill, corrects records, approves and creates one draft', async ({
  page,
}) => {
  await page.goto('/documents');
  await page.getByLabel('Email').fill('ops@cargoflow.local');
  await page.getByLabel('Password').fill(process.env.E2E_PASSWORD ?? 'CargoFlow!2026');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page).toHaveURL(/\/documents$/);
  const customers = (await (await page.request.get('/api/customers')).json()) as {
    data: { companyName: string }[];
  };
  const containers = (await (
    await page.request.get('/api/containers?available=true&pageSize=100')
  ).json()) as { data: { containerNumber: string }[] };
  const code = containers.data.at(-1)!.containerNumber;
  const serial = randomUUID();
  const sample = readFileSync(resolve(__dirname, '../../../apps/ai-service/benchmark/example.pdf'));
  await page.getByRole('link', { name: 'Upload document' }).click();
  await page.getByLabel('Document file').setInputFiles({
    name: 'demo.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.concat([sample, Buffer.from('\n% ' + serial + '\n')]),
  });
  await page.getByRole('button', { name: 'Upload', exact: true }).click();
  await page.getByRole('button', { name: 'Extract fields' }).click();
  await expect(page.getByLabel('Document number')).toHaveValue('FBL-0000');
  await page.getByLabel('Document number').fill('FBL-' + serial);
  await page.getByLabel('Shipper', { exact: true }).fill(customers.data[0].companyName);
  await page.getByLabel('Container numbers').fill(code);
  await page.getByRole('button', { name: 'Save corrections' }).click();
  await page.getByRole('button', { name: 'Approve extraction' }).click();
  await page.getByLabel('Matching customer').selectOption({ index: 1 });
  await page.getByLabel('Matching container').selectOption(code);
  const eta = new Date(Date.now() + 30 * 86400000).toISOString().slice(0, 16);
  await page.getByLabel('Shipment ETA (local time)').fill(eta);
  await page.getByRole('button', { name: 'Create draft', exact: true }).click();
  await page.getByRole('link', { name: 'Open draft shipment' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Draft');
});
