import { AnalysisFile } from '../types';

export function computeGradesToShow(files: AnalysisFile[]): number[] {
  const uploadedGrades = files
    .map(f => (f.result?.file_metrics?.year || f.year) as number | undefined)
    .filter((y): y is number => !!y && y >= 1 && y <= 4);
  if (uploadedGrades.length === 0) return [1, 2, 3, 4];
  const min = Math.min(...uploadedGrades);
  const max = Math.max(...uploadedGrades);
  return Array.from({ length: max - min + 1 }, (_, i) => min + i);
}
