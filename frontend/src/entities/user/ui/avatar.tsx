import { cn } from "@/shared/lib/utils";

const palettes = [
  { hat: "#d94b3d", coat: "#3f7d5c", glow: "#5b2a22" },
  { hat: "#f6c343", coat: "#8c3b2c", glow: "#3a2a12" },
  { hat: "#4d8fd6", coat: "#2f5f8a", glow: "#1c2c40" },
  { hat: "#c95b9e", coat: "#6c3f7d", glow: "#3a1f3c" },
  { hat: "#3fae8f", coat: "#2c6d62", glow: "#12312c" },
  { hat: "#e08a3c", coat: "#a8532f", glow: "#3d2212" },
  { hat: "#7f7bd9", coat: "#4b468f", glow: "#24214a" },
  { hat: "#d9d3c7", coat: "#7a6a58", glow: "#332d26" },
];

const skins = ["#f3c6a5", "#e3ab85", "#c98d65", "#a8734f", "#f7d7bd", "#8f5f42"];

function hashSeed(seed: string) {
  let hash = 2166136261;

  for (let index = 0; index < seed.length; index += 1) {
    hash ^= seed.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }

  return hash >>> 0;
}

interface AvatarProps {
  seed: string;
  size?: number;
  label?: string;
  className?: string;
}

export function Avatar({ seed, size = 40, label, className }: AvatarProps) {
  const hash = hashSeed(seed || "santa");
  const palette = palettes[hash % palettes.length] ?? palettes[0]!;
  const skin = skins[(hash >> 4) % skins.length] ?? skins[0]!;
  const hasBeard = ((hash >> 8) & 3) !== 0;
  const hasGlasses = ((hash >> 10) & 7) === 0;
  const tilt = ((hash >> 13) % 5) - 2;

  return (
    <svg
      viewBox="0 0 64 64"
      width={size}
      height={size}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      className={cn("shrink-0 rounded-full", className)}
    >
      <rect width="64" height="64" fill={palette.glow} />
      <circle cx="32" cy="66" r="30" fill={palette.glow} opacity="0.65" />
      <path d="M10 64c1.5-11 10-17 22-17s20.5 6 22 17Z" fill={palette.coat} />
      {hasBeard ? <path d="M16 36c1 12 7 20 16 20s15-8 16-20Z" fill="#f6f1e8" /> : null}
      <circle cx="32" cy="33" r="14" fill={skin} />
      <g transform={`rotate(${tilt} 32 26)`}>
        <path d="M16 27c0-10 7-18 16-18s16 8 16 18Z" fill={palette.hat} />
        <rect x="15" y="24" width="34" height="7" rx="3.5" fill="#f8f3ea" />
        <circle cx="49" cy="20" r="4.5" fill="#f8f3ea" />
      </g>
      <circle cx="26" cy="34" r="1.7" fill="#2b1b12" />
      <circle cx="38" cy="34" r="1.7" fill="#2b1b12" />
      {hasGlasses ? (
        <g fill="none" stroke="#2b1b12" strokeWidth="1.1" opacity="0.75">
          <circle cx="26" cy="34" r="4" />
          <circle cx="38" cy="34" r="4" />
          <path d="M30 34h4" />
        </g>
      ) : null}
      <circle cx="21.5" cy="38.5" r="2.4" fill="#e97a6a" opacity="0.35" />
      <circle cx="42.5" cy="38.5" r="2.4" fill="#e97a6a" opacity="0.35" />
      <path d="M27 40.5c1.6 1.6 3.4 2.4 5 2.4s3.4-.8 5-2.4" fill="none" stroke="#7a3b2a" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}
