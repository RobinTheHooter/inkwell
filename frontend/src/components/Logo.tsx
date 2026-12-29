export default function Logo({ size = 30, withText = true, light = false }: { size?: number; withText?: boolean; light?: boolean }) {
  return (
    <span className={`logo${light ? " logo-light" : ""}`}>
      <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
        <defs>
          <linearGradient id="ink-g" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#5b67f5" />
            <stop offset="1" stopColor="#1e2b8f" />
          </linearGradient>
        </defs>
        <rect width="32" height="32" rx="9" fill="url(#ink-g)" />
        <path d="M16 6c0 0-7 8.2-7 13a7 7 0 0 0 14 0c0-4.8-7-13-7-13z" fill="#fff" />
        <circle cx="13.2" cy="19.5" r="1.8" fill="#c9cdfb" />
      </svg>
      {withText && <span className="logo-text">Inkwell</span>}
    </span>
  );
}
