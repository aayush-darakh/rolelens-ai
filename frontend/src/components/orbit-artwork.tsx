export function OrbitArtwork() {
  return (
    <div className="orbit-artwork" aria-hidden="true">
      <svg viewBox="0 0 460 296" fill="none" focusable="false">
        <g className="orbit-guides">
          <path d="M30 148h400M230 16v264" strokeDasharray="2 7" />
          <circle cx="230" cy="148" r="121" />
          <circle cx="230" cy="148" r="90" />
          <circle cx="230" cy="148" r="61" />
          <path d="M230 19v12m0 234v12M101 148h12m234 0h12" />
        </g>
        <g className="orbit-tracks">
          <ellipse cx="230" cy="148" rx="174" ry="52" transform="rotate(-25 230 148)" />
          <ellipse cx="230" cy="148" rx="158" ry="33" transform="rotate(24 230 148)" />
          <ellipse cx="230" cy="148" rx="127" ry="67" transform="rotate(-56 230 148)" strokeDasharray="3 6" />
          <path d="M312 94c42-16 77-20 92-8M58 199c10 19 62 12 114-7" />
        </g>
        <g className="orbit-nodes">
          <circle cx="349" cy="84" r="5" /><circle cx="112" cy="199" r="4" />
          <circle cx="293" cy="226" r="3" /><circle cx="188" cy="72" r="3" />
        </g>
      </svg>
      <span className="brand-icon orbit-emblem"><span className="lens-mark" /></span>
    </div>
  );
}
