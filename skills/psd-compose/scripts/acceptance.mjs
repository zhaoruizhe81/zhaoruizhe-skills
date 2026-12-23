import { differences, fontWarnings } from './photopea-structure.mjs';
import { textReview } from './layer-pixels.mjs';
import { comparison } from './pixel-diff.mjs';

export function pending(edit = false) {
  return { pass: false, structurePass: false, visualStatus: 'untested', editabilityStatus: edit ? 'pending' : 'untested' };
}

export function inspectStructure(report, expected, actual) {
  report.differences = differences(expected, actual);
  report.structurePass = report.differences.length === 0;
  report.fontWarnings = fontWarnings(expected.typography, actual.typography);
  report.textWarnings = textReview(expected.typography, actual.typography);
}

export async function inspectRender(report, input, png, options, edited = false) {
  const diff = report.pixelDiff = await comparison(input, png, options, edited);
  const reasons = report.visualReasons = [];
  if (!diff.renderedVisible) reasons.push('fully transparent render');
  if (diff.changed && options.reference) reasons.push('approved reference differs');
  if (diff.fraction >= .95 && diff.meanMaxChannel >= 64) reasons.push('widespread high-contrast difference');
  const failure = reasons.length > 0;
  if (diff.skipped) reasons.push(diff.skipped);
  if (diff.changed && !options.reference) reasons.push('local preview differs');
  if (report.fontWarnings?.length) reasons.push('font substitution');
  if (report.textWarnings?.length) reasons.push('check text bitmap');
  report.visualStatus = failure ? 'fail' : reasons.length ? 'review' : 'pass';
  report.pass = report.structurePass && report.visualStatus === 'pass' &&
    ['untested', 'pass'].includes(report.editabilityStatus);
}

export function exitCode(report) {
  if (report.error || report.cleanupError) return 2;
  if (!report.structurePass || report.visualStatus === 'fail' || report.editabilityStatus === 'fail') return 1;
  return report.pass ? 0 : 3;
}
