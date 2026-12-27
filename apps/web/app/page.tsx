"use client";

import { useRef, useState } from "react";
import type { ChangeEvent, FormEvent } from "react";
import { validateFile } from "../lib/validation.mjs";
import { formatBytes, scanError, reportName } from "../lib/scan-feedback.mjs";

type Scan = {
  verdict: "inconclusive";
  evidence: { format: string; width: number; height: number; bytes: number; sha256: string; exif: Record<string, string>; exif_note: string };
  detection: { status: "not_configured" | "uncalibrated" | "error"; model: string | null; score: number | null; note: string };
  provenance: "not_checked";
};

const API = "http://127.0.0.1:8000";

export default function Home() {
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<Scan | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [copyStatus, setCopyStatus] = useState("");
  const input = useRef<HTMLInputElement>(null);

  function choose(event: ChangeEvent<HTMLInputElement>) {
    const selected = event.target.files?.[0] ?? null;
    setResult(null);
    setCopyStatus("");
    const invalid = validateFile(selected);
    setError(invalid ?? "");
    setFile(invalid ? null : selected);
  }

  async function scan(event: FormEvent) {
    event.preventDefault();
    if (!file || busy) return;
    setBusy(true);
    setError("");
    setResult(null);
    setCopyStatus("");
    try {
      const response = await fetch(API + "/v1/scan/image", {
        method: "POST", headers: { "Content-Type": file.type },
        body: file, cache: "no-store", signal: AbortSignal.timeout(30000),
      });
      if (!response.ok) throw new Error(scanError(response.status));
      setResult(await response.json());
    } catch (err) {
      setError(err instanceof DOMException && err.name === "TimeoutError" ? "Waktu pemeriksaan habis. Coba lagi dengan file yang lebih kecil." :
        err instanceof TypeError ? "Backend lokal tidak tersedia. Jalankan FastAPI di port 8000." :
        err instanceof Error ? err.message : "Pemeriksaan gagal.");
    } finally { setBusy(false); }
  }

  function clear() {
    setFile(null); setResult(null); setError(""); setCopyStatus("");
    if (input.current) input.current.value = "";
  }

  async function copyHash() {
    if (!result) return;
    try {
      await navigator.clipboard.writeText(result.evidence.sha256);
      setCopyStatus("SHA-256 disalin.");
    } catch {
      setCopyStatus("Tidak bisa menyalin otomatis. Pilih dan salin hash secara manual.");
    }
  }

  function exportReport() {
    if (!result) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(result, null, 2)], {type: "application/json"}));
    const a = document.createElement("a");
    a.href = url; a.download = reportName(result.evidence.sha256); a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return <main>
    <header><div className="brand"><span className="logo" aria-hidden="true">V</span><div>VeriScan <strong>AI</strong><small>Digital evidence analyzer</small></div></div><span className="local">● Mode lokal</span></header>
    <section className="intro"><p className="eyebrow">PEMERIKSAAN GAMBAR</p><h1>Periksa bukti digital.</h1><p>Kenali informasi file dan indikasi AI tanpa menyimpulkan keaslian hanya dari satu indikator.</p></section>
    <div className="workspace">
      <section className="panel">
        <h2>Pilih gambar</h2><p>JPEG, PNG, WebP · Maks. 10 MiB</p>
        <form onSubmit={scan}>
          <label className="upload"><span className="uploadIcon" aria-hidden="true">↥</span><strong>{file ? file.name : "Pilih file dari perangkat"}</strong><span>{file ? formatBytes(file.size) : "File diproses oleh backend di komputer ini"}</span><input ref={input} type="file" accept="image/jpeg,image/png,image/webp" onChange={choose} disabled={busy} aria-label="Pilih gambar" /></label>
          <div className="actions"><button disabled={!file || busy}>{busy ? "Memeriksa…" : "Mulai pemeriksaan"}</button><button type="button" className="secondary" disabled={busy} onClick={clear}>Bersihkan</button></div>
          {error && <p role="alert" className="error">{error}</p>}
        </form>
        <div className="privacy"><strong>Privasi</strong><p>Tidak ada unggahan ke pihak ketiga, telemetri, atau penyimpanan file oleh aplikasi. Laporan hanya disimpan jika kamu mengunduhnya.</p></div>
      </section>
      <section className="panel results" aria-live="polite" aria-busy={busy}>
        <h2>Hasil pemeriksaan</h2>
        {!result ? <div className="placeholder"><span aria-hidden="true">◎</span><p>{busy ? "Menganalisis file…" : "Belum ada hasil"}</p><small>Hasil akan muncul setelah pemeriksaan selesai.</small></div> : <>
          <div className="verdict"><strong>Belum dapat disimpulkan</strong><p>Metadata dan keluaran model bukan bukti pasti bahwa konten dibuat oleh AI atau manusia.</p></div>
          <h3>Informasi file</h3><dl><dt>Format</dt><dd>{result.evidence.format}</dd><dt>Dimensi</dt><dd>{result.evidence.width} × {result.evidence.height} px</dd><dt>Ukuran</dt><dd>{formatBytes(result.evidence.bytes)}</dd><dt>SHA-256</dt><dd className="hash">{result.evidence.sha256}</dd></dl>
          <button type="button" className="secondary" onClick={copyHash}>Salin SHA-256</button>
          {copyStatus && <p role="status">{copyStatus}</p>}
          <p><small>Hash yang sama menunjukkan byte file yang sama, bukan bukti keaslian gambar.</small></p>
          <h3>Metadata EXIF</h3>{Object.keys(result.evidence.exif).length ? <dl>{Object.entries(result.evidence.exif).map(([key, value]) => <div className="pair" key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl> : <p>Tidak ada metadata yang ditampilkan.</p>}
          <small>Metadata dapat diubah atau dihapus.</small>
          <h3>Model deteksi AI</h3><p>{result.detection.status === "not_configured" ? "Model belum dikonfigurasi." : result.detection.status === "error" ? "Model gagal dijalankan." : "Model belum dikalibrasi."}</p>
          {result.detection.score !== null && <p>Skor mentah: {result.detection.score.toFixed(3)} (bukan probabilitas keaslian)</p>}
          {result.detection.model && <small>{result.detection.model}</small>}
          <h3>Provenance / C2PA</h3><p>Belum diperiksa pada versi ini.</p>
          <button type="button" className="secondary" onClick={exportReport}>Unduh laporan JSON</button>
        </>}
      </section>
    </div>
    <footer>VeriScan AI v0.1.1 · Fondasi eksperimental · Hasil membutuhkan verifikasi tambahan.</footer>
  </main>;
}
