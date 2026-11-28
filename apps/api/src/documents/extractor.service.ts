import { Inject, Injectable, ServiceUnavailableException } from '@nestjs/common';
import { APP_ENV, AppEnv } from '../config/env';
import { extractionSchema } from './document.schema';

@Injectable()
export class ExtractorService {
  constructor(@Inject(APP_ENV) private readonly env: AppEnv) {}
  async extract(bytes: Uint8Array, mime: string) {
    if (!this.env.AI_SERVICE_TOKEN)
      throw new ServiceUnavailableException('Extraction service is not configured.');
    const url = new URL('/internal/extract', this.env.AI_SERVICE_URL);
    url.searchParams.set('mode', this.env.AI_EXTRACTION_MODE);
    const res = await fetch(url, {
      method: 'POST',
      body: Uint8Array.from(bytes),
      redirect: 'error',
      headers: { Authorization: 'Bearer ' + this.env.AI_SERVICE_TOKEN, 'Content-Type': mime },
      signal: AbortSignal.timeout(45000),
    });
    if (!res.ok || !res.body) {
      await res.body?.cancel();
      throw new Error('Extraction failed');
    }
    const chunks: Uint8Array[] = [];
    let size = 0;
    const reader = res.body.getReader();
    while (true) {
      const packet = await reader.read();
      if (packet.done) break;
      const value: unknown = packet.value;
      if (!(value instanceof Uint8Array)) throw new Error('Unexpected response stream');
      size += value.byteLength;
      if (size > 2_000_000) {
        await reader.cancel();
        throw new Error('Extraction exceeds limit');
      }
      chunks.push(value);
    }
    return extractionSchema.parse(JSON.parse(Buffer.concat(chunks).toString('utf8')));
  }
}
