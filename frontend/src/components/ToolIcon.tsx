import React from "react";

interface ToolIconProps {
  name: string;
  size?: number;
  color?: string;
}

export const BrandLogo: React.FC<{ height?: number }> = ({ height = 32 }) => (
  <span style={{ display: "inline-flex", alignItems: "center", gap: 10 }}>
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 48 48"
      width={height}
      height={height}
      aria-hidden="true"
    >
      <rect x="2" y="2" width="44" height="44" rx="11" fill="#E5322D" />
      <path
        d="M15 10.5h12.5l8.5 8.5v18.5a2 2 0 0 1-2 2H15a2 2 0 0 1-2-2v-25a2 2 0 0 1 2-2z"
        fill="#FFFFFF"
      />
      <path d="M27.5 10.5V17a2 2 0 0 0 2 2H36" fill="#FDBA74" />
      <rect x="17" y="22.5" width="14" height="3.2" rx="1.6" fill="#E5322D" />
      <rect x="17" y="28.5" width="10" height="3.2" rx="1.6" fill="#33333B" />
    </svg>
    <span
      style={{
        fontSize: Math.round(height * 0.64),
        fontWeight: 800,
        letterSpacing: "-0.03em",
        color: "#33333B",
        lineHeight: 1,
      }}
    >
      PDF <span style={{ color: "#E5322D" }}>Ki</span> Duniya
    </span>
  </span>
);

const DualBadge: React.FC<{
  size: number;
  backFill: string;
  frontFill: string;
  backText?: string;
  backTextColor?: string;
  frontText: string;
  arrowDir?: "to" | "from";
}> = ({
  size,
  backFill,
  frontFill,
  backText,
  backTextColor = "#33333B",
  frontText,
  arrowDir = "from",
}) => (
  <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 50" width={size} height={size}>
    <rect x="1" y="1" width="31" height="31" rx="6" fill={backFill} />
    <rect x="18" y="18" width="31" height="31" rx="6" fill={frontFill} />
    {backText && (
      <text
        x="16.5"
        y="16"
        textAnchor="middle"
        fontSize="10"
        fontWeight="800"
        fontFamily="system-ui, sans-serif"
        fill={backTextColor}
      >
        {backText}
      </text>
    )}
    <path
      d={
        arrowDir === "from"
          ? "M8 8l6.5 6.5M14.5 9.5v5h-5"
          : "M15 15L8.5 8.5M8.5 13.5v-5h5"
      }
      stroke={backTextColor}
      strokeWidth="2.4"
      strokeLinecap="round"
      strokeLinejoin="round"
      fill="none"
    />
    <text
      x="33.5"
      y="38.5"
      textAnchor="middle"
      fontSize={frontText.length > 2 ? "11.5" : "18"}
      fontWeight="800"
      fontFamily="system-ui, sans-serif"
      fill="#FFFFFF"
    >
      {frontText}
    </text>
  </svg>
);

const TileLogo: React.FC<{
  size: number;
  bg: string;
  accent?: string;
  children: React.ReactNode;
}> = ({ size, bg, children }) => (
  <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 50" width={size} height={size}>
    <rect x="2" y="2" width="46" height="46" rx="10" fill={bg} />
    {children}
  </svg>
);

export const ToolIcon: React.FC<ToolIconProps> = ({ name, size = 48 }) => {
  switch (name) {
    case "Combine": // Merge PDF
      return (
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 50" width={size} height={size}>
          <rect x="1" y="1" width="31" height="31" rx="6" fill="#EE6C4D" />
          <rect x="18" y="18" width="31" height="31" rx="6" fill="#E5322D" />
          <path
            d="M10 10l7 7m0-5v5h-5M40 40l-7-7m0 5v-5h5"
            stroke="#FFF"
            strokeWidth="2.6"
            strokeLinecap="round"
            strokeLinejoin="round"
            fill="none"
          />
        </svg>
      );

    case "Scissors": // Split PDF
      return (
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 50" width={size} height={size}>
          <rect x="1" y="1" width="31" height="31" rx="6" fill="#F08066" />
          <rect x="18" y="18" width="31" height="31" rx="6" fill="#E5322D" />
          <path
            d="M17 17l-7-7m0 5v-5h5M33 33l7 7m0-5v5h-5"
            stroke="#FFF"
            strokeWidth="2.6"
            strokeLinecap="round"
            strokeLinejoin="round"
            fill="none"
          />
        </svg>
      );

    case "FileMinus": // Remove Pages
      return (
        <TileLogo size={size} bg="#E5322D">
          <path d="M16 11h12l7 7v21H16V11z" fill="#FFF" fillOpacity="0.22" />
          <path d="M16 11h12l7 7v21H16V11z" stroke="#FFF" strokeWidth="2.4" fill="none" strokeLinejoin="round" />
          <path d="M21 26h9" stroke="#FFF" strokeWidth="3" strokeLinecap="round" />
        </TileLogo>
      );

    case "FileOutput": // Extract Pages
      return (
        <TileLogo size={size} bg="#F0544F">
          <rect x="11" y="10" width="18" height="24" rx="3" fill="#FFF" fillOpacity="0.25" stroke="#FFF" strokeWidth="2.2" />
          <rect x="21" y="16" width="18" height="24" rx="3" fill="#FFF" />
          <path d="M26 28h9m-3-3l3 3-3 3" stroke="#E5322D" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" fill="none" />
        </TileLogo>
      );

    case "LayoutGrid": // Organize PDF
      return (
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 50" width={size} height={size}>
          <rect x="3" y="3" width="20" height="20" rx="5" fill="#E5322D" />
          <rect x="27" y="3" width="20" height="20" rx="5" fill="#F59E0B" />
          <rect x="3" y="27" width="20" height="20" rx="5" fill="#F59E0B" />
          <rect x="27" y="27" width="20" height="20" rx="5" fill="#E5322D" />
          <path d="M10 13h6M34 37h6M37 34v6" stroke="#FFF" strokeWidth="2.4" strokeLinecap="round" />
        </svg>
      );

    case "ScanLine": // Scan to PDF
      return (
        <TileLogo size={size} bg="#E5322D">
          <path d="M13 18v-5h5M32 13h5v5M37 32v5h-5M18 37h-5v-5" stroke="#FFF" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" fill="none" />
          <line x1="10" y1="25" x2="40" y2="25" stroke="#FEF08A" strokeWidth="3" strokeLinecap="round" />
        </TileLogo>
      );

    case "Minimize2": // Compress PDF (4 green quadrants like iLovePDF)
      return (
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 50" width={size} height={size}>
          <rect x="1" y="1" width="21" height="21" rx="4" fill="#7AB648" />
          <rect x="28" y="1" width="21" height="21" rx="4" fill="#7AB648" />
          <rect x="1" y="28" width="21" height="21" rx="4" fill="#7AB648" />
          <rect x="28" y="28" width="21" height="21" rx="4" fill="#5D9432" />
          <path
            d="M8 8l7 7m0-4.5V15h-4.5M42 8l-7 7m4.5 0H35v-4.5M8 42l7-7m-4.5 0H15v4.5M42 42l-7-7m0 4.5V35h4.5"
            stroke="#FFF"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
            fill="none"
          />
        </svg>
      );

    case "Wrench": // Repair PDF
      return (
        <TileLogo size={size} bg="#65A30D">
          <path
            d="M31.5 14.5a6.5 6.5 0 0 0-8.4 8.4L14 32a2.8 2.8 0 0 0 4 4l9.1-9.1a6.5 6.5 0 0 0 8.4-8.4l-3.6 3.6-4-4 3.6-3.6z"
            fill="#FFF"
          />
        </TileLogo>
      );

    case "ScanText": // OCR PDF
      return (
        <TileLogo size={size} bg="#16A34A">
          <rect x="11" y="10" width="28" height="30" rx="4" fill="#FFF" fillOpacity="0.18" stroke="#FFF" strokeWidth="2.2" />
          <text x="25" y="28" textAnchor="middle" fontSize="13" fontWeight="800" fontFamily="system-ui, sans-serif" fill="#FFF">
            OCR
          </text>
          <line x1="14" y1="34" x2="36" y2="34" stroke="#BBF7D0" strokeWidth="2.4" strokeLinecap="round" />
        </TileLogo>
      );

    case "ImagePlus": // JPG to PDF
      return <DualBadge size={size} backFill="#FEF3C7" frontFill="#F59E0B" backTextColor="#B45309" frontText="PDF" arrowDir="from" />;

    case "FileText": // Word to PDF
      return <DualBadge size={size} backFill="#DBEAFE" frontFill="#2B579A" backTextColor="#1E3A8A" frontText="W" arrowDir="to" />;

    case "Presentation": // PowerPoint to PDF
      return <DualBadge size={size} backFill="#FFEDD5" frontFill="#D24726" backTextColor="#9A3412" frontText="P" arrowDir="to" />;

    case "Sheet": // Excel to PDF
      return <DualBadge size={size} backFill="#DCFCE7" frontFill="#217346" backTextColor="#14532D" frontText="X" arrowDir="to" />;

    case "Globe": // HTML to PDF
      return <DualBadge size={size} backFill="#E0F2FE" frontFill="#0284C7" backTextColor="#075985" frontText="&lt;/&gt;" arrowDir="to" />;

    case "Images": // PDF to JPG
      return <DualBadge size={size} backFill="#FDE68A" frontFill="#F59E0B" backTextColor="#92400E" frontText="JPG" arrowDir="from" />;

    case "FileType2": // PDF to Word
      return <DualBadge size={size} backFill="#DCE5FA" frontFill="#2B579A" backTextColor="#295795" frontText="W" arrowDir="from" />;

    case "MonitorPlay": // PDF to PowerPoint
      return <DualBadge size={size} backFill="#FDE2D8" frontFill="#D24726" backTextColor="#9A3412" frontText="P" arrowDir="from" />;

    case "Table2": // PDF to Excel
      return <DualBadge size={size} backFill="#D1FAE5" frontFill="#217346" backTextColor="#14532D" frontText="X" arrowDir="from" />;

    case "Archive": // PDF to PDF/A
      return (
        <TileLogo size={size} bg="#334155">
          <path d="M25 9l13 5v10c0 8.5-5.5 14.5-13 17-7.5-2.5-13-8.5-13-17V14l13-5z" fill="#FFF" fillOpacity="0.16" stroke="#FFF" strokeWidth="2.2" />
          <text x="25" y="29" textAnchor="middle" fontSize="11.5" fontWeight="800" fontFamily="system-ui, sans-serif" fill="#FFF">
            PDF/A
          </text>
        </TileLogo>
      );

    case "FileCode2": // PDF to Markdown
      return <DualBadge size={size} backFill="#E2E8F0" frontFill="#1E293B" backTextColor="#334155" frontText="MD" arrowDir="from" />;

    case "PenLine": // Edit PDF
      return (
        <TileLogo size={size} bg="#7C3AED">
          <path d="M16 34l2.5-7.5L31 14l5 5-12.5 12.5L16 34z" fill="#FFF" />
          <path d="M28.5 16.5l5 5" stroke="#7C3AED" strokeWidth="2" />
          <line x1="15" y1="38" x2="36" y2="38" stroke="#DDD6FE" strokeWidth="2.6" strokeLinecap="round" />
        </TileLogo>
      );

    case "Stamp": // Watermark
      return (
        <TileLogo size={size} bg="#6366F1">
          <path d="M21 17a4 4 0 1 1 8 0c0 2.5-2 4-2 7h6a3 3 0 0 1 3 3v4H14v-4a3 3 0 0 1 3-3h6c0-3-2-4.5-2-7z" fill="#FFF" />
          <line x1="12" y1="36" x2="38" y2="36" stroke="#C7D2FE" strokeWidth="3" strokeLinecap="round" />
        </TileLogo>
      );

    case "RotateCw": // Rotate PDF
      return (
        <TileLogo size={size} bg="#8B5CF6">
          <path d="M35 22a11 11 0 1 0 2 9" stroke="#FFF" strokeWidth="3.2" strokeLinecap="round" fill="none" />
          <path d="M37 15v8h-8" stroke="#FFF" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" fill="none" />
        </TileLogo>
      );

    case "Hash": // Page Numbers
      return (
        <TileLogo size={size} bg="#7C3AED">
          <rect x="11" y="10" width="28" height="30" rx="4" fill="#FFF" fillOpacity="0.18" stroke="#FFF" strokeWidth="2.2" />
          <text x="25" y="29" textAnchor="middle" fontSize="15" fontWeight="800" fontFamily="system-ui, sans-serif" fill="#FFF">
            1·2
          </text>
        </TileLogo>
      );

    case "Crop": // Crop PDF
      return (
        <TileLogo size={size} bg="#9333EA">
          <path d="M17 11v21h21M11 17h21v21" stroke="#FFF" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" fill="none" />
        </TileLogo>
      );

    case "CheckSquare": // PDF Forms
      return (
        <TileLogo size={size} bg="#6D28D9">
          <rect x="11" y="13" width="28" height="9" rx="2.5" fill="#FFF" />
          <rect x="11" y="27" width="12" height="10" rx="2.5" fill="#DDD6FE" />
          <path d="M14 32l2.5 2.5 4-4.5" stroke="#4C1D95" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" fill="none" />
          <rect x="27" y="29" width="12" height="6" rx="2" fill="#FFF" fillOpacity="0.7" />
        </TileLogo>
      );

    case "Signature": // Sign PDF
      return (
        <TileLogo size={size} bg="#0D9488">
          <path
            d="M12 31c3-8 6-14 8-14s0 12 3 12 5-8 7-8 2 7 5 7 3-2 4-2"
            stroke="#FFF"
            strokeWidth="2.8"
            strokeLinecap="round"
            strokeLinejoin="round"
            fill="none"
          />
          <line x1="11" y1="37" x2="39" y2="37" stroke="#99F6E4" strokeWidth="2.6" strokeLinecap="round" />
        </TileLogo>
      );

    case "Lock": // Protect PDF
      return (
        <TileLogo size={size} bg="#0F766E">
          <path d="M18 22v-4a7 7 0 0 1 14 0v4" stroke="#FFF" strokeWidth="3" fill="none" strokeLinecap="round" />
          <rect x="14" y="22" width="22" height="16" rx="4" fill="#FFF" />
          <circle cx="25" cy="30" r="2.5" fill="#0F766E" />
        </TileLogo>
      );

    case "Unlock": // Unlock PDF
      return (
        <TileLogo size={size} bg="#14B8A6">
          <path d="M18 22v-4a7 7 0 0 1 13.5-2.5" stroke="#FFF" strokeWidth="3" fill="none" strokeLinecap="round" />
          <rect x="14" y="22" width="22" height="16" rx="4" fill="#FFF" />
          <circle cx="25" cy="30" r="2.5" fill="#0F766E" />
        </TileLogo>
      );

    case "GitCompare": // Compare PDF
      return (
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 50 50" width={size} height={size}>
          <rect x="2" y="6" width="22" height="36" rx="5" fill="#0F766E" />
          <rect x="26" y="6" width="22" height="36" rx="5" fill="#0284C7" />
          <line x1="7" y1="16" x2="19" y2="16" stroke="#FFF" strokeWidth="2.4" strokeLinecap="round" />
          <line x1="7" y1="23" x2="19" y2="23" stroke="#99F6E4" strokeWidth="2.4" strokeLinecap="round" />
          <line x1="31" y1="16" x2="43" y2="16" stroke="#FFF" strokeWidth="2.4" strokeLinecap="round" />
          <line x1="31" y1="23" x2="43" y2="23" stroke="#FCA5A5" strokeWidth="2.4" strokeLinecap="round" />
          <line x1="31" y1="30" x2="40" y2="30" stroke="#FFF" strokeWidth="2.4" strokeLinecap="round" />
        </svg>
      );

    case "EyeOff": // Redact PDF
      return (
        <TileLogo size={size} bg="#33333B">
          <rect x="10" y="13" width="30" height="5" rx="2" fill="#94A3B8" />
          <rect x="10" y="22" width="30" height="7" rx="2" fill="#E5322D" />
          <rect x="10" y="33" width="20" height="5" rx="2" fill="#94A3B8" />
        </TileLogo>
      );

    case "Sparkles": // AI Summarizer
      return (
        <TileLogo size={size} bg="#0284C7">
          <path d="M25 10l3.2 10.8L39 24l-10.8 3.2L25 38l-3.2-10.8L11 24l10.8-3.2L25 10z" fill="#FFF" />
          <circle cx="37" cy="14" r="2.2" fill="#BAE6FD" />
        </TileLogo>
      );

    case "Languages": // Translate PDF
      return (
        <TileLogo size={size} bg="#0EA5E9">
          <rect x="7" y="8" width="20" height="20" rx="5" fill="#FFF" />
          <text x="17" y="22" textAnchor="middle" fontSize="12" fontWeight="800" fontFamily="system-ui, sans-serif" fill="#0284C7">
            A
          </text>
          <rect x="23" y="22" width="20" height="20" rx="5" fill="#0369A1" stroke="#FFF" strokeWidth="1.6" />
          <text x="33" y="36" textAnchor="middle" fontSize="12" fontWeight="800" fontFamily="system-ui, sans-serif" fill="#FFF">
            अ
          </text>
        </TileLogo>
      );

    case "Workflow": // Custom Workflows
      return (
        <TileLogo size={size} bg="#4F46E5">
          <rect x="9" y="11" width="12" height="12" rx="3" fill="#FFF" />
          <rect x="29" y="11" width="12" height="12" rx="3" fill="#C7D2FE" />
          <rect x="29" y="29" width="12" height="12" rx="3" fill="#FFF" />
          <path d="M21 17h8M35 23v6" stroke="#FFF" strokeWidth="2.4" strokeLinecap="round" />
        </TileLogo>
      );

    default:
      return (
        <TileLogo size={size} bg="#E5322D">
          <path d="M16 11h12l7 7v21H16V11z" fill="#FFF" />
        </TileLogo>
      );
  }
};
