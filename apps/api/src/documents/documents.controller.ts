import {
  Body,
  Controller,
  Get,
  Header,
  Param,
  Patch,
  Post,
  Query,
  StreamableFile,
  UploadedFile,
  UseInterceptors,
} from '@nestjs/common';
import { FileInterceptor } from '@nestjs/platform-express';
import { ApiBearerAuth, ApiBody, ApiConsumes, ApiCookieAuth, ApiTags } from '@nestjs/swagger';
import { CurrentUser } from '../auth/decorators';
import type { AuthenticatedUser } from '../auth/auth.types';
import { PaginationQueryDto } from '../common/pagination';
import { MAX_BYTES, parse, Upload, versionSchema } from './document.schema';
import { DocumentsService } from './documents.service';

@ApiTags('documents')
@ApiBearerAuth()
@ApiCookieAuth()
@Controller('documents')
export class DocumentsController {
  constructor(private readonly docs: DocumentsService) {}
  @Get() list(@Query() q: PaginationQueryDto, @CurrentUser() actor: AuthenticatedUser) {
    return this.docs.list(q, actor);
  }
  @Post()
  @ApiConsumes('multipart/form-data')
  @ApiBody({
    schema: {
      type: 'object',
      required: ['file'],
      properties: { file: { type: 'string', format: 'binary' } },
    },
  })
  @UseInterceptors(
    FileInterceptor('file', { limits: { fileSize: MAX_BYTES, files: 1, fields: 0, parts: 2 } }),
  )
  upload(@UploadedFile() file: Upload, @CurrentUser() actor: AuthenticatedUser) {
    return this.docs.upload(file, actor);
  }
  @Get(':id') detail(@Param('id') id: string, @CurrentUser() actor: AuthenticatedUser) {
    return this.docs.detail(id, actor);
  }
  @Header('Cache-Control', 'private, no-store') @Get(':id/preview') async preview(
    @Param('id') id: string,
    @CurrentUser() actor: AuthenticatedUser,
  ) {
    const { bytes, mime } = await this.docs.file(id, actor, true);
    return new StreamableFile(bytes, { type: mime });
  }
  @Header('Cache-Control', 'private, no-store') @Get(':id/file') async file(
    @Param('id') id: string,
    @CurrentUser() actor: AuthenticatedUser,
  ) {
    const { bytes, mime } = await this.docs.file(id, actor, false);
    return new StreamableFile(bytes, {
      type: mime,
      disposition:
        'attachment; filename="bill-of-lading.' +
        { 'application/pdf': 'pdf', 'image/png': 'png', 'image/jpeg': 'jpg' }[mime] +
        '"',
    });
  }
  @Post(':id/process') process(
    @Param('id') id: string,
    @CurrentUser() actor: AuthenticatedUser,
    @Body() body: unknown,
  ) {
    return this.docs.process(id, actor, parse(versionSchema, body).version);
  }
  @Patch(':id/review') review(
    @Param('id') id: string,
    @CurrentUser() actor: AuthenticatedUser,
    @Body() body: unknown,
  ) {
    return this.docs.review(id, actor, body);
  }
  @Post(':id/approve') approve(
    @Param('id') id: string,
    @CurrentUser() actor: AuthenticatedUser,
    @Body() body: unknown,
  ) {
    return this.docs.decide(id, actor, parse(versionSchema, body).version, true);
  }
  @Post(':id/reject') reject(
    @Param('id') id: string,
    @CurrentUser() actor: AuthenticatedUser,
    @Body() body: unknown,
  ) {
    return this.docs.decide(id, actor, parse(versionSchema, body).version, false);
  }
  @Post(':id/draft') draft(
    @Param('id') id: string,
    @CurrentUser() actor: AuthenticatedUser,
    @Body() body: unknown,
  ) {
    return this.docs.draft(id, actor, body);
  }
}
