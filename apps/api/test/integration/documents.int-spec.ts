import { Role } from '@prisma/client';
import { AuditService } from '../../src/audit/audit.service';
import { ExtractorService } from '../../src/documents/extractor.service';
import { Fields } from '../../src/documents/document.schema';
import {
  createActor,
  createTestApp,
  hoursFromNow,
  seedBase,
  TestApp,
  type Actor,
  type BaseFixture,
} from './harness';

describe('Document operations', () => {
  let t: TestApp, f: BaseFixture, fields: Fields;
  beforeAll(async () => {
    t = await createTestApp();
  });
  afterAll(async () => {
    await t.close();
  });
  beforeEach(async () => {
    f = await seedBase(t);
    const customer = await t.prisma.customer.findUniqueOrThrow({ where: { id: f.customer.id } });
    fields = {
      documentNumber: 'FBL-1',
      shipperName: customer.companyName,
      consigneeName: 'Fictional Wren',
      originPort: 'Port One',
      destinationPort: 'Port Two',
      containerNumbers: f.containers.slice(0, 2).map((c) => c.containerNumber),
      grossWeight: '121',
      weightUnit: 'KG',
      documentDate: '2030-01-12',
      estimatedDeliveryAt: null,
    };
    jest.spyOn(t.app.get(ExtractorService), 'extract').mockResolvedValue({
      fields: { ...fields, grossWeight: null },
      evidence: {},
      warnings: [],
      pages: 1,
      model: 'offline-test',
      mode: 'mock',
      preview: '/9j/2Q==',
    });
  });
  afterEach(() => jest.restoreAllMocks());
  function upload(bytes = Buffer.from('%PDF-fixture')) {
    return t
      .http()
      .post('/api/documents')
      .set(f.ops.auth)
      .attach('file', bytes, { filename: 'sample.pdf', contentType: 'application/pdf' });
  }
  const post = (
    id: string,
    op: string,
    version: number,
    extra: object = {},
    actor: Actor = f.ops,
  ) =>
    t
      .http()
      .post('/api/documents/' + id + '/' + op)
      .set(actor.auth)
      .send({ version, ...extra });
  async function reviewed() {
    const { id } = (await upload().expect(201)).body as { id: string };
    await post(id, 'process', 1).expect(201);
    await post(id, 'approve', 3).expect(400);
    await t
      .http()
      .patch('/api/documents/' + id + '/review')
      .set(f.ops.auth)
      .send({ version: 3, fields })
      .expect(200);
    return id;
  }
  it('rejects missing credentials, mismatched signatures, oversized and duplicate files', async () => {
    await t.http().get('/api/documents').expect(401);
    await upload(Buffer.from('wrong')).expect(415);
    await upload(Buffer.alloc(2 * 1024 * 1024 + 1)).expect(413);
    await upload().expect(201);
    await upload().expect(409);
  });
  it('limits files, inbox and decisions to the owner and administrators', async () => {
    const id = await reviewed(),
      other = await createActor(t, Role.OPERATIONS);
    for (const suffix of ['', '/file', '/preview'])
      await t
        .http()
        .get('/api/documents/' + id + suffix)
        .set(other.auth)
        .expect(404);
    await t
      .http()
      .get('/api/documents')
      .set(other.auth)
      .expect(200)
      .expect((r) => expect(r.body.data).toHaveLength(0));
    await post(id, 'approve', 4, {}, other).expect(404);
    await post(id, 'reject', 4, {}, f.admin).expect(201);
    await post(id, 'approve', 5).expect(409);
  });
  it('enforces one concurrent approval and one draft with an explicit matched container and ETA', async () => {
    const id = await reviewed();
    await post(id, 'draft', 4, {
      customerId: f.customer.id,
      containerNumber: fields.containerNumbers[0],
    }).expect(409);
    const approvals = await Promise.all([post(id, 'approve', 4), post(id, 'approve', 4)]);
    expect(approvals.map((r) => r.status).sort()).toEqual([201, 409]);
    const input = {
      customerId: f.customer.id,
      containerNumber: fields.containerNumbers[1],
      estimatedDeliveryAt: hoursFromNow(48),
    };
    await post(id, 'draft', 5, { ...input, containerNumber: 'unknown' }).expect(400);
    await post(id, 'draft', 5, { ...input, customerId: 'unknown' }).expect(400);
    await post(id, 'draft', 5, {
      customerId: f.customer.id,
      containerNumber: input.containerNumber,
    }).expect(400);
    const drafts = await Promise.all([post(id, 'draft', 5, input), post(id, 'draft', 5, input)]);
    expect(drafts.map((r) => r.status).sort()).toEqual([201, 409]);
    const shipment = await t.prisma.shipment.findFirstOrThrow();
    expect(shipment).toMatchObject({
      status: 'DRAFT',
      createdById: f.ops.id,
      containerId: f.containers[1].id,
    });
    expect(await t.prisma.shipmentEvent.count()).toBe(1);
    expect(await t.prisma.auditLog.count({ where: { entityType: 'DOCUMENT' } })).toBe(6);
    expect(await t.prisma.document.findUnique({ where: { id } })).toMatchObject({
      shipmentId: shipment.id,
      version: 6,
    });
  });
  it('rolls back document claim, shipment, event and sequence on shipment audit failure', async () => {
    const id = await reviewed();
    await post(id, 'approve', 4).expect(201);
    const audit = t.app.get(AuditService),
      original = audit.record.bind(audit);
    jest.spyOn(audit, 'record').mockImplementation((tx, entry) => {
      if (entry.entityType === 'SHIPMENT') throw new Error('injected failure');
      return original(tx, entry);
    });
    await post(id, 'draft', 5, {
      customerId: f.customer.id,
      containerNumber: fields.containerNumbers[0],
      estimatedDeliveryAt: hoursFromNow(48),
    }).expect(500);
    expect(await t.prisma.document.findUnique({ where: { id } })).toMatchObject({
      shipmentId: null,
      version: 5,
    });
    expect(await t.prisma.shipment.count()).toBe(0);
    expect(await t.prisma.shipmentEvent.count()).toBe(0);
    expect(await t.prisma.sequenceCounter.count()).toBe(0);
    expect(await t.prisma.auditLog.count({ where: { entityType: 'DOCUMENT' } })).toBe(5);
  });
  it('records a failure and allows a bounded retry with a fresh version', async () => {
    jest
      .mocked(t.app.get(ExtractorService).extract)
      .mockRejectedValueOnce(new Error('private detail'));
    const { id } = (await upload().expect(201)).body as { id: string };
    const failed = await post(id, 'process', 1).expect(201);
    expect(failed.body).toMatchObject({ status: 'FAILED', version: 3 });
    expect(failed.body.failure).not.toContain('private');
    await post(id, 'process', 1).expect(409);
    await post(id, 'process', 3).expect(201);
  });
  it('protects against approval of a second rendition with the same bill number', async () => {
    const id = await reviewed();
    await post(id, 'approve', 4).expect(201);
    const second = (await upload(Buffer.from('%PDF-rendition')).expect(201)).body as { id: string };
    await post(second.id, 'process', 1).expect(201);
    await t
      .http()
      .patch('/api/documents/' + second.id + '/review')
      .set(f.ops.auth)
      .send({ version: 3, fields })
      .expect(200);
    await post(second.id, 'approve', 4).expect(409);
  });
});
