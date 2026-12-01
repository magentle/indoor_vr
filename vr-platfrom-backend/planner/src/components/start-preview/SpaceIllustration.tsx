/** Lightweight vector concept illustration, not a live model or room state. */
export default function SpaceIllustration() {
  return (
    <div className="sp-space" aria-label="等距空间设计概念插画，非实时房间">
      <div className="sp-space-caption"><span /> SPATIAL DESIGN / CONCEPT</div>
      <svg viewBox="0 0 600 470" fill="none" aria-hidden="true">
        <defs>
          <linearGradient id="sp-floor" x1="300" y1="195" x2="320" y2="420" gradientUnits="userSpaceOnUse"><stop stopColor="#234754" /><stop offset="1" stopColor="#132b38" /></linearGradient>
          <linearGradient id="sp-wall" x1="180" y1="55" x2="310" y2="295" gradientUnits="userSpaceOnUse"><stop stopColor="#48677a" stopOpacity=".7" /><stop offset="1" stopColor="#182e3c" stopOpacity=".7" /></linearGradient>
          <linearGradient id="sp-light" x1="0" y1="0" x2="0" y2="1"><stop stopColor="#86ebdc" stopOpacity=".2" /><stop offset="1" stopColor="#86ebdc" stopOpacity="0" /></linearGradient>
          <pattern id="sp-grid" width="32" height="32" patternUnits="userSpaceOnUse" patternTransform="matrix(1 .52 -1 .52 300 135)"><path d="M32 0H0V32" stroke="#68afbd" strokeOpacity=".16" /></pattern>
          <filter id="sp-glow"><feGaussianBlur stdDeviation="5" /></filter>
        </defs>
        <ellipse cx="301" cy="398" rx="223" ry="38" fill="#000" opacity=".28" />
        <path d="M51 292 305 149 552 290 302 438Z" fill="url(#sp-grid)" />
        <path d="m86 289 218-126 216 125-218 127Z" fill="url(#sp-floor)" stroke="#62979e" strokeWidth="1.5" />
        <path d="m86 289 216 126v11L86 300Z" fill="#172d3b" /><path d="m302 415 218-127v12L302 426Z" fill="#0b202d" />
        <path d="M86 289V129L304 4v159Z" fill="url(#sp-wall)" stroke="#537b8a" strokeWidth="1.2" transform="translate(0 50) scale(1 .85)" />
        <path d="M304 53 520 178v160L304 212Z" fill="#152e3b" fillOpacity=".88" stroke="#3b5c6d" />
        <path d="M86 159 304 34 520 159" stroke="#85dbd2" strokeOpacity=".35" strokeDasharray="5 7" />
        <path d="M86 289V159M520 289V159" stroke="#7eb5c6" strokeOpacity=".4" strokeDasharray="4 6" />
        <path d="m326 89 104 60v90l-104-60Z" fill="#142734" stroke="#678993" />
        <path d="m332 100 92 53v75l-92-53Z" fill="#42707c" fillOpacity=".42" />
        <path d="m378 127 0 75m-46-65 92 53" stroke="#87b9bb" strokeOpacity=".7" strokeWidth="2" />
        <path d="m332 175 92 53-120 108-105-60Z" fill="url(#sp-light)" opacity=".6" />
        <path d="m172 286 124-72 145 84-126 73Z" fill="#54757a" fillOpacity=".33" stroke="#719299" strokeOpacity=".35" />
        <path d="m182 286 113-64 135 77-116 63Z" stroke="#86aaa9" strokeOpacity=".16" />
        {/* Sofa: grounded, fixed-scale furniture. */}
        <path d="m135 233 80-47 111 64-80 47Z" fill="#7c989b" />
        <path d="m135 233 111 64v36l-111-64Z" fill="#3c626d" /><path d="m246 297 80-47v35l-80 48Z" fill="#284856" />
        <path d="m134 233 0-34 24-14 109 63v35L244 296Z" fill="#739498" stroke="#8fafae" strokeOpacity=".5" />
        <path d="m158 185 109 63-23 14-110-63Z" fill="#a1b7b3" />
        <path d="m155 235 35-20 93 54-35 20Z" fill="#9fb4b0" /><path d="m192 215 24-14 93 54-24 14Z" fill="#afc2bb" />
        <path d="m249 290 57-33 19 11-58 34Z" fill="#92acaa" /><path d="m267 302 58-34v19l-58 33Z" fill="#476b74" />
        <path d="m171 239 14-22 29 17-13 22Z" fill="#d1b893" /><path d="m217 262 14-22 28 16-13 22Z" fill="#709797" />
        <path d="M145 275v10m170 6v10M251 335v9" stroke="#7e9b98" strokeWidth="3" />
        {/* Coffee table and a small book. */}
        <path d="m287 310 46-26 49 28-46 27Z" fill="#b7a587" stroke="#d2c2a5" />
        <path d="m287 310 49 29v7l-49-29Z" fill="#857d6e" /><path d="m336 339 46-27v7l-46 27Z" fill="#726e63" />
        <path d="M296 322v20m39 6v17m38-41v17" stroke="#64808a" strokeWidth="3" />
        <path d="m310 307 18-10 20 11-18 11Z" fill="#345b66" /><path d="m310 307 20 12v3l-20-12Z" fill="#c5d6ce" />
        <ellipse cx="355" cy="315" rx="8" ry="4" fill="#d1cbb4" /><path d="M349 305v9q6 5 12 0v-9" fill="#bcc3b3" /><ellipse cx="355" cy="305" rx="6" ry="3" fill="#253f4a" />
        {/* Shelf and plant. */}
        <path d="m436 243 39-23 33 19-39 23Z" fill="#8e9f97" /><path d="m436 243 33 19v48l-33-19Z" fill="#3a5760" /><path d="m469 262 39-23v48l-39 23Z" fill="#25434e" />
        <path d="m442 260 21 12m-21 13 21 12" stroke="#85aaa9" strokeOpacity=".6" />
        <ellipse cx="462" cy="233" rx="15" ry="8" fill="#9caf9c" /><path d="m447 232 5 22q10 7 20 0l5-22" fill="#667f79" />
        <path d="M462 234v-64m0 39-19-27m19 43 24-33" stroke="#619f86" strokeWidth="3" />
        <path d="M462 199q-31-18-25-37 30 7 25 37M462 182q-8-33 10-43 17 26-10 43M463 217q5-30 33-35 1 29-33 35" fill="#529b85" />
        <path d="M461 216q-25-1-31-21 23-9 31 21" fill="#73b59a" />
        {/* Scan frame. */}
        <path d="m115 306-28-16 28-16m375 0 28 16-28 16M279 176l24-14 24 14m-48 225 24 14 24-14" stroke="#83ebd5" strokeWidth="2" />
        <path className="sp-scan-line" d="m138 244 165-95 166 95-166 96Z" stroke="#74e6d6" strokeWidth="1.4" strokeOpacity=".48" />
        <path d="m73 334 229 132 240-139" stroke="#538188" strokeOpacity=".55" strokeDasharray="2 5" />
        <g fill="#8de8d4"><circle cx="302" cy="415" r="4" /><circle cx="520" cy="289" r="3" /><circle cx="86" cy="289" r="3" /></g>
        <circle cx="302" cy="415" r="12" fill="#8de8d4" opacity=".2" filter="url(#sp-glow)" />
      </svg>
      <div className="sp-space-note"><span className="sp-note-dot" /> ROOM → LAYOUT → EXPERIENCE</div>
    </div>
  );
}
