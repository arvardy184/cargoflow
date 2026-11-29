import { Module } from '@nestjs/common';
import { AuditModule } from '../audit/audit.module';
import { ShipmentsModule } from '../shipments/shipments.module';
import { DocumentsController } from './documents.controller';
import { DocumentsService } from './documents.service';
import { ExtractorService } from './extractor.service';

@Module({
  imports: [AuditModule, ShipmentsModule],
  controllers: [DocumentsController],
  providers: [DocumentsService, ExtractorService],
})
export class DocumentsModule {}
