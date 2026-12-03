import React, { useRef, useState } from "react";
import { UploadCloud } from "lucide-react";

interface DropzoneProps {
  accept: string;
  multiple: boolean;
  label?: string;
  hint?: string;
  onFilesSelected: (files: File[]) => void;
}

export const Dropzone: React.FC<DropzoneProps> = ({
  accept,
  multiple,
  label = "Select PDF files",
  hint = "or drop PDFs here",
  onFilesSelected,
}) => {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const handleFiles = (list: FileList | null) => {
    if (!list || list.length === 0) return;
    const arr = Array.from(list);
    onFilesSelected(multiple ? arr : [arr[0]]);
  };

  return (
    <div
      className={`dropzone ${dragging ? "dragging" : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        handleFiles(e.dataTransfer.files);
      }}
    >
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        multiple={multiple}
        style={{ display: "none" }}
        onChange={(e) => {
          handleFiles(e.target.files);
          e.target.value = "";
        }}
      />
      <UploadCloud size={52} color="#E5322D" strokeWidth={1.75} />
      <div style={{ marginTop: 18 }}>
        <button
          type="button"
          className="btn btn-primary btn-cta"
          onClick={() => inputRef.current?.click()}
        >
          {label}
        </button>
      </div>
      <p style={{ marginTop: 14, marginBottom: 0 }}>{hint}</p>
    </div>
  );
};
