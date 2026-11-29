/** Apply the same deterministic checks used during review to frozen predictions. */
import { readFileSync, writeFileSync } from 'node:fs';
import { z } from 'zod';
import { fieldsSchema, issues, routeDifferences } from '../src/documents/document.schema';

const sampleSchema = z.object({
  file: z.string(),
  gold: fieldsSchema,
  predicted: fieldsSchema.nullable(),
  reference: z.object({ originPort: z.string(), destinationPort: z.string() }),
});
const [input, output] = process.argv.slice(2);
if (!input || !output) throw new Error('Supply the benchmark JSON and a validation output path.');
const run = z
  .object({ datasetVersion: z.string(), timestampUTC: z.string(), samples: z.array(sampleSchema) })
  .parse(JSON.parse(readFileSync(input, 'utf8')));
const samples = run.samples.map(({ file, gold, predicted, reference }) => {
  const findings = predicted ? issues(predicted) : [];
  const discrepancy = predicted ? routeDifferences(predicted, reference) : [];
  return {
    file,
    findings,
    discrepancy,
    expectedDiscrepancy: routeDifferences(gold, reference),
    route: predicted ? 'REVIEW_REQUIRED' : 'FAILED',
    exact: JSON.stringify(gold) === JSON.stringify(predicted),
  };
});
const summary = {
  datasetVersion: run.datasetVersion,
  extractionTimestamp: run.timestampUTC,
  sampleCount: samples.length,
  withFieldIssues: samples.filter((s) => s.findings.length).length,
  withRouteDiscrepancies: samples.filter((s) => s.discrepancy.length).length,
  incorrectDespitePassingFieldChecks: samples.filter(
    (s) => !s.exact && !s.findings.length && s.route === 'REVIEW_REQUIRED',
  ).length,
  reviewCount: samples.filter((s) => s.route === 'REVIEW_REQUIRED').length,
  samples,
};
writeFileSync(output, JSON.stringify(summary, null, 2) + '\n');
