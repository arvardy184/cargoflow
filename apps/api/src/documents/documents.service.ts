import { Injectable } from '@nestjs/common';
import { createHash } from 'node:crypto';
import { Document, DocumentStatus, Prisma } from '@prisma/client';
import { AuditService } from '../audit/audit.service';
import { AuthenticatedUser } from '../auth/auth.types';
import { DomainError } from '../common/errors/domain-error';
import { paginated, PaginationQueryDto, toSkipTake } from '../common/pagination';
import { normalizeContainerNumber } from '../containers/domain/container-number';
import { PrismaService } from '../prisma/prisma.service';
import { CONTAINER_ASSIGNMENT_TX, ShipmentsService } from '../shipments/shipments.service';
import {
  draftSchema,
  Fields,
  fieldFindings,
  fieldsSchema,
  issues,
  parse,
  routeDifferences,
  reviewSchema,
  Upload,
  validateUpload,
} from './document.schema';
import { ExtractorService } from './extractor.service';

type Tx = Prisma.TransactionClient;
const summary = {
  id: true,
  filename: true,
  status: true,
  version: true,
  shipmentId: true,
  createdAt: true,
  updatedAt: true,
} as const;
function scope(actor: AuthenticatedUser) {
  return actor.role === 'ADMIN' ? {} : { uploaderId: actor.id };
}
function conflict(): never {
  throw new DomainError(
    'CONCURRENT_MODIFICATION',
    'Document state changed. Refresh and try again.',
  );
}

@Injectable()
export class DocumentsService {
  constructor(
    private readonly db: PrismaService,
    private readonly audit: AuditService,
    private readonly extractor: ExtractorService,
    private readonly shipments: ShipmentsService,
  ) {}

  async upload(file: Upload, actor: AuthenticatedUser) {
    const filename = validateUpload(file);
    return this.db.$transaction(async (tx) => {
      const doc = await tx.document.create({
        data: {
          filename,
          mime: file.mimetype,
          digest: createHash('sha256').update(file.buffer).digest('hex'),
          uploaderId: actor.id,
          file: { create: { original: Uint8Array.from(file.buffer) } },
        },
        select: summary,
      });
      await this.audit.record(tx, {
        actorId: actor.id,
        entityType: 'DOCUMENT',
        entityId: doc.id,
        action: 'CREATE',
        afterData: { status: doc.status, version: doc.version },
      });
      return doc;
    });
  }
  async list(q: PaginationQueryDto, actor: AuthenticatedUser) {
    const where = scope(actor);
    const [rows, total] = await this.db.$transaction([
      this.db.document.findMany({
        where,
        select: summary,
        orderBy: [{ createdAt: 'desc' }, { id: 'desc' }],
        ...toSkipTake(q),
      }),
      this.db.document.count({ where }),
    ]);
    return paginated(rows, total, q);
  }
  private async get(tx: Tx, id: string, actor: AuthenticatedUser) {
    const doc = await tx.document.findFirst({ where: { id, ...scope(actor) } });
    if (!doc) throw DomainError.notFound('Document', id);
    return doc;
  }
  private async matches(tx: Tx, f: Fields) {
    const [customers, containers] = await Promise.all([
      tx.customer.findMany({
        where: {
          companyName: { in: [f.shipperName, f.consigneeName].filter((s): s is string => !!s) },
        },
        select: { id: true, companyName: true },
      }),
      tx.container.findMany({
        where: { containerNumber: { in: f.containerNumbers.map(normalizeContainerNumber) } },
        select: {
          id: true,
          containerNumber: true,
          shipments: {
            where: { status: { not: 'DELIVERED' } },
            take: 1,
            select: {
              id: true,
              shipmentNumber: true,
              origin: true,
              destination: true,
              estimatedDeliveryAt: true,
              customerId: true,
            },
          },
        },
      }),
    ]);
    const warnings: string[] = [];
    if (!customers.length)
      warnings.push('No registered customer matches the shipper or consignee.');
    for (const n of f.containerNumbers) {
      const found = containers.find((c) => c.containerNumber === normalizeContainerNumber(n));
      if (!found) warnings.push('Unregistered container: ' + n);
      for (const s of found?.shipments ?? []) {
        warnings.push('Container already assigned to ' + s.shipmentNumber);
        const differing = routeDifferences(f, {
          originPort: s.origin,
          destinationPort: s.destination,
        });
        if (!customers.some((c) => c.id === s.customerId)) differing.push('customer');
        if (
          f.estimatedDeliveryAt &&
          new Date(f.estimatedDeliveryAt).getTime() !== s.estimatedDeliveryAt.getTime()
        )
          differing.push('ETA');
        if (differing.length)
          warnings.push(s.shipmentNumber + ' differs on ' + differing.join(', '));
      }
    }
    return { customers, containers, warnings };
  }
  async detail(id: string, actor: AuthenticatedUser) {
    const doc = await this.get(this.db, id, actor);
    const f = doc.reviewed ? fieldsSchema.parse(doc.reviewed) : null;
    const history = await this.db.auditLog.findMany({
      where: { entityType: 'DOCUMENT', entityId: id },
      orderBy: [{ createdAt: 'asc' }, { id: 'asc' }],
      select: { createdAt: true, afterData: true, actor: { select: { fullName: true } } },
    });
    return {
      id,
      filename: doc.filename,
      status: doc.status,
      version: doc.version,
      updatedAt: doc.updatedAt,
      shipmentId: doc.shipmentId,
      canProcess:
        doc.status === 'UPLOADED' ||
        doc.status === 'FAILED' ||
        (doc.status === 'PROCESSING' && Date.now() - doc.updatedAt.getTime() > 60_000),
      failure: doc.failure,
      extraction: doc.extraction,
      fields: f,
      fieldFindings: f ? fieldFindings(f) : [],
      issues: f ? issues(f) : [],
      matches: f ? await this.matches(this.db, f) : null,
      history,
    };
  }
  async file(id: string, actor: AuthenticatedUser, preview: boolean) {
    const doc = await this.get(this.db, id, actor);
    const where = { documentId: id };
    const bytes = preview
      ? (await this.db.documentFile.findUniqueOrThrow({ where, select: { preview: true } })).preview
      : (await this.db.documentFile.findUniqueOrThrow({ where, select: { original: true } }))
          .original;
    if (!bytes) throw DomainError.notFound('Preview', id);
    return { bytes: Buffer.from(bytes), mime: preview ? 'image/jpeg' : doc.mime };
  }
  private async change(
    tx: Tx,
    doc: Document,
    actor: AuthenticatedUser,
    version: number,
    allowed: DocumentStatus[],
    status: DocumentStatus,
    data: Prisma.DocumentUpdateManyMutationInput = {},
    details: Prisma.InputJsonObject = {},
  ) {
    if (!allowed.includes(doc.status) || doc.version !== version) conflict();
    const update = await tx.document.updateMany({
      where: { id: doc.id, version, status: doc.status },
      data: { ...data, status, version: { increment: 1 } },
    });
    if (!update.count) conflict();
    await this.audit.record(tx, {
      entityType: 'DOCUMENT',
      entityId: doc.id,
      actorId: actor.id,
      action: doc.status === status ? 'UPDATE' : 'STATUS_CHANGE',
      beforeData: { status: doc.status, version },
      afterData: { status, version: version + 1, ...details },
    });
  }
  async process(id: string, actor: AuthenticatedUser, version: number) {
    const started = await this.db.$transaction(async (tx) => {
      const doc = await this.get(tx, id, actor);
      const allowed: DocumentStatus[] = ['UPLOADED', 'FAILED'];
      if (Date.now() - doc.updatedAt.getTime() > 60_000) allowed.push('PROCESSING');
      await this.change(tx, doc, actor, version, allowed, 'PROCESSING', { failure: null });
      return doc;
    });
    const file = await this.db.documentFile.findUniqueOrThrow({
      where: { documentId: id },
      select: { original: true },
    });
    const claimed = { ...started, status: DocumentStatus.PROCESSING, version: version + 1 };
    let result: Awaited<ReturnType<ExtractorService['extract']>>;
    try {
      result = await this.extractor.extract(file.original, started.mime);
    } catch {
      await this.db.$transaction((tx) =>
        this.change(tx, claimed, actor, claimed.version, ['PROCESSING'], 'FAILED', {
          failure:
            'Extraction failed. Check the document and service availability before retrying.',
        }),
      );
      return this.detail(id, actor);
    }
    const { preview, ...extraction } = result;
    await this.db.$transaction(async (tx) => {
      await this.change(
        tx,
        claimed,
        actor,
        claimed.version,
        ['PROCESSING'],
        'REVIEW_REQUIRED',
        { extraction, reviewed: result.fields },
        { model: result.model, mode: result.mode },
      );
      await tx.documentFile.update({
        where: { documentId: id },
        data: { preview: Uint8Array.from(Buffer.from(preview, 'base64')) },
      });
    });
    return this.detail(id, actor);
  }
  async review(id: string, actor: AuthenticatedUser, body: unknown) {
    const { version, fields } = parse(reviewSchema, body);
    await this.db.$transaction(async (tx) => {
      const doc = await this.get(tx, id, actor);
      await this.change(
        tx,
        doc,
        actor,
        version,
        ['REVIEW_REQUIRED'],
        'REVIEW_REQUIRED',
        { reviewed: fields },
        { fields },
      );
    });
    return this.detail(id, actor);
  }
  async decide(id: string, actor: AuthenticatedUser, version: number, approve: boolean) {
    await this.db.$transaction(async (tx) => {
      const doc = await this.get(tx, id, actor);
      if (doc.status !== 'REVIEW_REQUIRED' || doc.version !== version) conflict();
      const fields = fieldsSchema.parse(doc.reviewed);
      const problems = issues(fields);
      if (approve && problems.length) throw new DomainError('VALIDATION_ERROR', problems.join(' '));
      await this.change(
        tx,
        doc,
        actor,
        version,
        ['REVIEW_REQUIRED'],
        approve ? 'APPROVED' : 'REJECTED',
        approve ? { approvedNumber: fields.documentNumber } : {},
      );
    });
    return this.detail(id, actor);
  }
  async draft(id: string, actor: AuthenticatedUser, body: unknown) {
    const input = parse(draftSchema, body);
    await this.db.$transaction(async (tx) => {
      const doc = await this.get(tx, id, actor);
      if (doc.shipmentId || doc.status !== 'APPROVED' || doc.version !== input.version) conflict();
      const f = fieldsSchema.parse(doc.reviewed);
      const matches = await this.matches(tx, f);
      const container = matches.containers.find((c) => c.containerNumber === input.containerNumber);
      const eta = f.estimatedDeliveryAt ?? input.estimatedDeliveryAt;
      if (
        !matches.customers.some((c) => c.id === input.customerId) ||
        !container ||
        !eta ||
        !f.originPort ||
        !f.destinationPort
      )
        throw new DomainError(
          'VALIDATION_ERROR',
          'Select a matching customer and container, and supply any missing ETA.',
        );
      if (
        f.estimatedDeliveryAt &&
        input.estimatedDeliveryAt &&
        Date.parse(input.estimatedDeliveryAt) !== Date.parse(f.estimatedDeliveryAt)
      )
        throw new DomainError('VALIDATION_ERROR', 'ETA differs from the approved document.');
      await this.change(
        tx,
        doc,
        actor,
        input.version,
        ['APPROVED'],
        'APPROVED',
        {},
        {
          operation: 'Create draft',
          containerNumber: input.containerNumber,
          customerId: input.customerId,
          estimatedDeliveryAt: eta,
        },
      );
      const shipmentId = await this.shipments.createInTransaction(
        tx,
        {
          customerId: input.customerId,
          containerId: container.id,
          origin: f.originPort,
          destination: f.destinationPort,
          estimatedDeliveryAt: eta,
        },
        actor,
      );
      await tx.document.update({ where: { id }, data: { shipmentId } });
    }, CONTAINER_ASSIGNMENT_TX);
    return this.detail(id, actor);
  }
}
