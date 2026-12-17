import type { SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement>;

function Svg({ children, ...props }: IconProps) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={24}
      height={24}
      fill="none"
      aria-hidden="true"
      focusable="false"
      {...props}
    >
      {children}
    </svg>
  );
}

export function GiftIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M11.3 7.5C10.2 5.4 8.1 4.2 6.4 5c-1.3.7-1.1 2.3.2 3 1.2.7 3 .5 4.7-.5Z" fill="currentColor" />
      <path d="M12.7 7.5c1.1-2.1 3.2-3.3 4.9-2.5 1.3.7 1.1 2.3-.2 3-1.2.7-3 .5-4.7-.5Z" fill="currentColor" />
      <rect x="4.2" y="7.4" width="15.6" height="4.8" rx="1.7" fill="currentColor" />
      <rect x="5.4" y="12.2" width="13.2" height="8.6" rx="2" fill="currentColor" />
      <path d="M10.9 7.4h2.2v13.4h-2.2z" fill="rgba(0,0,0,0.3)" />
      <path d="M5.4 12.2h13.2v1.4H5.4z" fill="rgba(0,0,0,0.18)" />
    </Svg>
  );
}

export function CoinsIcon(props: IconProps) {
  return (
    <Svg fill="currentColor" {...props}>
      {[17.2, 12.9, 8.6].map((cy) => (
        <g key={cy} stroke="rgba(0,0,0,0.32)" strokeWidth="0.9">
          <path d={`M4.8 ${cy}v2.2a7.2 2.9 0 0 0 14.4 0v-2.2`} />
          <ellipse cx="12" cy={cy} rx="7.2" ry="2.9" />
        </g>
      ))}
    </Svg>
  );
}

export function TrophyIcon(props: IconProps) {
  return (
    <Svg fill="currentColor" {...props}>
      <path d="M7 3.6h10V9c0 3.5-2.2 5.8-5 5.8S7 12.5 7 9V3.6Z" />
      <path
        d="M7 5.6H4.2v1.6c0 2.4 1.5 4.1 3.8 4.4M17 5.6h2.8v1.6c0 2.4-1.5 4.1-3.8 4.4"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
      />
      <path d="M10.4 14.6h3.2l.5 3.6h-4.2l.5-3.6Z" />
      <rect x="7" y="18.2" width="10" height="2.6" rx="1.2" />
    </Svg>
  );
}

export function ClockIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <circle cx="12" cy="12" r="8.8" stroke="currentColor" strokeWidth="2.1" />
      <path d="M12 7.2v5.2l3.3 2" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" />
    </Svg>
  );
}

export function StarIcon(props: IconProps) {
  return (
    <Svg fill="currentColor" {...props}>
      <path d="M12 2.6l2.9 5.9 6.5.9-4.7 4.6 1.1 6.4L12 17.3l-5.8 3.1 1.1-6.4L2.6 9.4l6.5-.9L12 2.6Z" />
    </Svg>
  );
}

export function HeartIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <path
        d="M12 20.2S4.2 15.5 4.2 10c0-2.6 1.9-4.6 4.3-4.6 1.5 0 2.8.7 3.5 1.9.7-1.2 2-1.9 3.5-1.9 2.4 0 4.3 2 4.3 4.6 0 5.5-7.8 10.2-7.8 10.2Z"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinejoin="round"
      />
    </Svg>
  );
}

export function SparklesIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M9 3.2v4.6M6.7 5.5h4.6M17.5 13v4.6M15.2 15.3h4.6" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" />
      <path d="M17.4 3.4l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7.7-1.8Z" fill="currentColor" />
    </Svg>
  );
}

export function UsersIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <circle cx="9" cy="8.6" r="3.3" stroke="currentColor" strokeWidth="1.8" />
      <path d="M3.4 19.2c.5-3 2.9-4.7 5.6-4.7s5.1 1.7 5.6 4.7" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      <path d="M15.4 5.7a3.1 3.1 0 0 1 0 6M17.6 14.8c1.7.5 2.8 1.8 3.1 3.9" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </Svg>
  );
}

export function ArrowRightIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M5 12h14M13.4 6.4 19 12l-5.6 5.6" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
}

export function ChevronRightIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="m9 5 7 7-7 7" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
}

export function HomeIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M3.6 11.4 12 4l8.4 7.4V20h-5.6v-5.4h-5.6V20H3.6v-8.6Z" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
    </Svg>
  );
}

export function UserIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <circle cx="12" cy="8.2" r="3.6" stroke="currentColor" strokeWidth="1.8" />
      <path d="M4.6 20c.8-3.5 3.8-5.5 7.4-5.5s6.6 2 7.4 5.5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </Svg>
  );
}

export function FeedIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <rect x="4" y="4.5" width="16" height="15" rx="2.4" stroke="currentColor" strokeWidth="1.8" />
      <path d="M8 9h8M8 13h8M8 16.6h5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </Svg>
  );
}

export function ShieldIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M12 3 19 5.8v5.4c0 4.4-2.9 8-7 9.7-4.1-1.7-7-5.3-7-9.7V5.8L12 3Z" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
      <path d="m9 11.9 2.2 2.2 3.9-4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
}

export function LogoutIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4M10 8l-4 4 4 4M6 12h10" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
}

export function TicketIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M4 8.2A2.2 2.2 0 0 1 6.2 6h11.6A2.2 2.2 0 0 1 20 8.2v1.4a2.4 2.4 0 0 0 0 4.8v1.4a2.2 2.2 0 0 1-2.2 2.2H6.2A2.2 2.2 0 0 1 4 15.8v-1.4a2.4 2.4 0 0 0 0-4.8V8.2Z" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
      <path d="M14.4 6.6v10.8" stroke="currentColor" strokeWidth="1.8" strokeDasharray="1.6 2.4" strokeLinecap="round" />
    </Svg>
  );
}

export function TargetIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <circle cx="12" cy="12" r="8.4" stroke="currentColor" strokeWidth="1.8" />
      <circle cx="12" cy="12" r="4.4" stroke="currentColor" strokeWidth="1.8" />
      <circle cx="12" cy="12" r="1.3" fill="currentColor" />
    </Svg>
  );
}

export function CheckIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="m5 12.6 4.5 4.4L19 7.4" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" />
    </Svg>
  );
}

export function CloseIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="m6 6 12 12M18 6 6 18" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" />
    </Svg>
  );
}

export function SearchIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <circle cx="11" cy="11" r="6.6" stroke="currentColor" strokeWidth="1.8" />
      <path d="m16 16 4.4 4.4" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" />
    </Svg>
  );
}

export function AlertIcon(props: IconProps) {
  return (
    <Svg {...props}>
      <path d="M12 3.6 21.4 20H2.6L12 3.6Z" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
      <path d="M12 9.4v4.6" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" />
      <circle cx="12" cy="16.8" r="1" fill="currentColor" />
    </Svg>
  );
}
