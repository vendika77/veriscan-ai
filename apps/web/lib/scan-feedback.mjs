/** Local UI formatters. Never interpret file metadata or raw model scores as proof. */
export function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return "—";
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KiB";
  return (bytes / (1024 * 1024)).toFixed(2) + " MiB";
}

export function scanError(status) {
  switch (status) {
    case 400: return "File kosong atau permintaan tidak valid.";
    case 403: return "Akses ditolak. Buka aplikasi melalui localhost.";
    case 413: return "Ukuran maksimum 10 MiB.";
    case 415: return "Format harus JPEG, PNG, atau WebP.";
    case 422: return "Gambar tidak valid, format tidak cocok, animasi, atau melebihi 20 megapiksel.";
    case 503: return "Backend lokal sedang sibuk. Coba lagi.";
    default: return "Pemeriksaan gagal. Coba lagi.";
  }
}

export function reportName(sha256) {
  const suffix = typeof sha256 === "string" && /^[a-f0-9]{64}$/i.test(sha256)
    ? "-" + sha256.slice(0, 12).toLowerCase() : "";
  return "veriscan-report" + suffix + ".json";
}
