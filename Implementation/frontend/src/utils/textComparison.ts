/**
 * Utility functions for comparing text changes and detecting outdated summaries.
 * Used to warn users when generated AI summaries are based on older data.
 */

/**
 * Normalize text for comparison by removing extra whitespace and punctuation.
 * This allows us to compare semantic content rather than exact formatting.
 *
 * @param text - The text to normalize
 * @returns Normalized text (lowercase, extra spaces removed)
 */
export function normalizeText(text: string): string {
  return text
    .toLowerCase()
    .replace(/\s+/g, " ") // Normalize whitespace
    .trim();
}

/**
 * Calculate the similarity ratio between two texts using a simple character-level comparison.
 * Uses the Levenshtein distance approach to measure how different two strings are.
 *
 * @param text1 - First text to compare
 * @param text2 - Second text to compare
 * @returns Similarity ratio from 0.0 (completely different) to 1.0 (identical)
 */
export function calculateTextSimilarity(text1: string, text2: string): number {
  const normalized1 = normalizeText(text1);
  const normalized2 = normalizeText(text2);

  // Quick check for exact match
  if (normalized1 === normalized2) {
    return 1.0;
  }

  // Use a simple Levenshtein distance calculation
  const distance = levenshteinDistance(normalized1, normalized2);
  const maxLength = Math.max(normalized1.length, normalized2.length);

  if (maxLength === 0) {
    return 1.0;
  }

  return 1.0 - distance / maxLength;
}

/**
 * Calculate the Levenshtein distance between two strings.
 * This represents the minimum number of single-character edits required to change one string into another.
 *
 * @param str1 - First string
 * @param str2 - Second string
 * @returns Levenshtein distance (number of edits)
 */
function levenshteinDistance(str1: string, str2: string): number {
  const matrix: number[][] = [];

  // Initialize first column and row
  for (let i = 0; i <= str2.length; i++) {
    matrix[i] = [i];
  }

  for (let j = 0; j <= str1.length; j++) {
    matrix[0][j] = j;
  }

  // Fill the matrix
  for (let i = 1; i <= str2.length; i++) {
    for (let j = 1; j <= str1.length; j++) {
      if (str2.charAt(i - 1) === str1.charAt(j - 1)) {
        matrix[i][j] = matrix[i - 1][j - 1];
      } else {
        matrix[i][j] = Math.min(
          matrix[i - 1][j - 1] + 1, // substitution
          matrix[i][j - 1] + 1,     // insertion
          matrix[i - 1][j] + 1      // deletion
        );
      }
    }
  }

  return matrix[str2.length][str1.length];
}

/**
 * Check if text has changed significantly (more than a threshold).
 * Used to detect when a generated summary is based on outdated data.
 *
 * @param originalText - The original text when summary was generated
 * @param currentText - The current text in the field
 * @param changeThreshold - Threshold for detecting significant change (default 0.9 = 10% change)
 * @returns true if the text has changed significantly (similarity < threshold)
 */
export function hasTextChangedSignificantly(
  originalText: string,
  currentText: string,
  changeThreshold: number = 0.9
): boolean {
  const similarity = calculateTextSimilarity(originalText, currentText);
  return similarity < changeThreshold;
}

/**
 * Create a simple hash of text content for storage and comparison.
 * Note: This is not a cryptographic hash, just for simple comparison purposes.
 *
 * @param text - The text to hash
 * @returns A numeric hash of the text
 */
export function hashText(text: string): number {
  let hash = 0;
  const str = normalizeText(text);

  for (let i = 0; i < str.length; i++) {
    const char = str.charCodeAt(i);
    hash = (hash << 5) - hash + char;
    hash = hash & hash; // Convert to 32-bit integer
  }

  return Math.abs(hash);
}

/**
 * State snapshot for detecting changes in the form data.
 * Used to determine if a generated summary is still valid.
 */
export interface FormStateSnapshot {
  reportCount: number;
  reportHashes: Record<string, number>; // reportId -> text hash
  itemRatings: Record<string, Record<string, number>>; // reportId -> itemId -> rating
  itemEvidence: Record<string, Record<string, string[]>>; // reportId -> itemId -> evidence[]
}

/**
 * Create a snapshot of the current form state for later comparison.
 *
 * @param reports - Array of Zeugnis reports
 * @returns A snapshot of the current state
 */
export function createFormStateSnapshot(reports: any[]): FormStateSnapshot {
  const reportHashes: Record<string, number> = {};
  const itemRatings: Record<string, Record<string, number>> = {};
  const itemEvidence: Record<string, Record<string, string[]>> = {};

  for (const report of reports) {
    reportHashes[report.id] = hashText(report.text);
    itemRatings[report.id] = { ...report.itemValues };
    itemEvidence[report.id] = { ...report.itemEvidence };
  }

  return {
    reportCount: reports.length,
    reportHashes,
    itemRatings,
    itemEvidence,
  };
}

/**
 * Detect what changes have been made compared to a previous snapshot.
 * Returns information about the types of changes that occurred.
 *
 * @param oldSnapshot - Previous state snapshot
 * @param newSnapshot - Current state snapshot
 * @returns Object describing the changes
 */
export interface StateChanges {
  reportCountChanged: boolean;
  reportTextChanged: boolean;
  ratingsChanged: boolean;
  evidenceChanged: boolean;
  anyChangeDetected: boolean;
  changedReportIds: string[];
}

export function detectStateChanges(
  oldSnapshot: FormStateSnapshot,
  newSnapshot: FormStateSnapshot
): StateChanges {
  const changedReportIds: string[] = [];

  // Check if number of reports changed
  const reportCountChanged = oldSnapshot.reportCount !== newSnapshot.reportCount;

  // Check for text changes in each report
  let reportTextChanged = false;
  for (const reportId of Object.keys(oldSnapshot.reportHashes)) {
    if (oldSnapshot.reportHashes[reportId] !== newSnapshot.reportHashes[reportId]) {
      reportTextChanged = true;
      changedReportIds.push(reportId);
    }
  }

  // Check for rating changes
  let ratingsChanged = false;
  for (const reportId of Object.keys(oldSnapshot.itemRatings)) {
    const oldRatings = oldSnapshot.itemRatings[reportId] || {};
    const newRatings = newSnapshot.itemRatings[reportId] || {};

    if (JSON.stringify(oldRatings) !== JSON.stringify(newRatings)) {
      ratingsChanged = true;
      if (!changedReportIds.includes(reportId)) {
        changedReportIds.push(reportId);
      }
    }
  }

  // Check for evidence changes
  let evidenceChanged = false;
  for (const reportId of Object.keys(oldSnapshot.itemEvidence)) {
    const oldEvidence = oldSnapshot.itemEvidence[reportId] || {};
    const newEvidence = newSnapshot.itemEvidence[reportId] || {};

    if (JSON.stringify(oldEvidence) !== JSON.stringify(newEvidence)) {
      evidenceChanged = true;
      if (!changedReportIds.includes(reportId)) {
        changedReportIds.push(reportId);
      }
    }
  }

  const anyChangeDetected =
    reportCountChanged || reportTextChanged || ratingsChanged || evidenceChanged;

  return {
    reportCountChanged,
    reportTextChanged,
    ratingsChanged,
    evidenceChanged,
    anyChangeDetected,
    changedReportIds,
  };
}

/**
 * Check if text has changed dramatically (>threshold).
 * If so, ratings for that report should be reset to avoid stale predictions.
 *
 * @param originalText - Text when summary was generated
 * @param currentText - Current text
 * @param resetThreshold - If similarity < this threshold, return true (default 0.1 = 90% change)
 * @returns true if text changed dramatically enough to warrant resetting ratings
 */
export function shouldResetRatingsForText(
  originalText: string,
  currentText: string,
  resetThreshold: number = 0.1
): boolean {
  const similarity = calculateTextSimilarity(originalText, currentText);
  return similarity < resetThreshold;
}
