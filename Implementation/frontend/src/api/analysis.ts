// frontend/src/api/analysis.ts
import type { OcrExtractedFile, UploadFileItem, UploadResponse } from '../types';

export async function uploadAndExtract(items: UploadFileItem[]): Promise<{ extraction_session_id: string; files: OcrExtractedFile[] }> {
  const formData = new FormData();
  items.forEach(item => formData.append('files', item.file));
  const metadata = items.map(item => ({
    year: item.year,
    is_half_year: item.isHalfYear,
    is_repeating: item.isRepeating ?? false,
  }));
  formData.append('metadata', JSON.stringify(metadata));
  const res = await fetch('/api/upload-and-extract', { method: 'POST', body: formData });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function startAnalysisFromOcr(extraction_session_id: string, files: { file_id: string; text: string }[]): Promise<UploadResponse> {
  const res = await fetch('/api/start-analysis', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ extraction_session_id, files }),
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}
