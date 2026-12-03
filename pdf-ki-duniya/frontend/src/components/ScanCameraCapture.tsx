import React, { useRef, useState } from "react";
import { Camera, StopCircle } from "lucide-react";

interface ScanCameraCaptureProps {
  onCaptured: (file: File) => void;
}

export const ScanCameraCapture: React.FC<ScanCameraCaptureProps> = ({ onCaptured }) => {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [active, setActive] = useState(false);
  const [err, setErr] = useState("");
  const streamRef = useRef<MediaStream | null>(null);

  const startCam = async () => {
    setErr("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
      streamRef.current = stream;
      setActive(true);
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          videoRef.current.play().catch(() => {});
        }
      }, 50);
    } catch (e) {
      setErr(`Camera unavailable: ${(e as Error).message}`);
    }
  };

  const stopCam = () => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    setActive(false);
  };

  const capture = () => {
    const vid = videoRef.current;
    if (!vid) return;
    const canvas = document.createElement("canvas");
    canvas.width = vid.videoWidth || 1280;
    canvas.height = vid.videoHeight || 720;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.drawImage(vid, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        onCaptured(new File([blob], `scan_${Date.now()}.jpg`, { type: "image/jpeg" }));
      },
      "image/jpeg",
      0.92
    );
  };

  return (
    <div style={{ marginTop: 12 }}>
      {err && <div className="alert alert-error">{err}</div>}
      {!active ? (
        <button type="button" className="btn btn-secondary" onClick={startCam}>
          <Camera size={15} /> Open Camera Scanner
        </button>
      ) : (
        <div className="panel" style={{ padding: 12 }}>
          <video ref={videoRef} style={{ width: "100%", maxHeight: 320, borderRadius: 6, background: "#000" }} />
          <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
            <button type="button" className="btn btn-primary" onClick={capture}>
              <Camera size={15} /> Capture Page
            </button>
            <button type="button" className="btn btn-secondary" onClick={stopCam}>
              <StopCircle size={15} /> Close Camera
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
