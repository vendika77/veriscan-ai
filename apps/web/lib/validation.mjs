export const MAX_BYTES = 10 * 1024 * 1024;
export const ACCEPTED_TYPES = ["image/jpeg", "image/png", "image/webp"];
export function validateFile(file) {
  if (!file || file.size === 0) return "Pilih gambar yang tidak kosong.";
  if (file.size > MAX_BYTES) return "Ukuran maksimum 10 MiB.";
  if (!ACCEPTED_TYPES.includes(file.type)) return "Format harus JPEG, PNG, atau WebP.";
  return null;
}
