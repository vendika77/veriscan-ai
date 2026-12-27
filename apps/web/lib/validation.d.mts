export const MAX_BYTES: number;
export const ACCEPTED_TYPES: string[];
export function validateFile(file: {size: number; type: string} | null): string | null;
