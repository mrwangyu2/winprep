// 内联 SVG 图标集（stroke 风格，24×24）
const svg = (body) =>
  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
  body +
  "</svg>";

export const ICONS = {
  globe: svg(
    '<path d="M15.686 15A14.5 14.5 0 0 1 12 22a14.5 14.5 0 0 1 0-20a10 10 0 1 0 9.542 13M2 12h8.5M20 6V4a2 2 0 1 0-4 0v2"></path><rect width="8" height="5" x="14" y="6" rx="1"></rect>'
  ),
  sparkles: svg(
    '<path d="M11.017 2.814a1 1 0 0 1 1.966 0l1.051 5.558a2 2 0 0 0 1.594 1.594l5.558 1.051a1 1 0 0 1 0 1.966l-5.558 1.051a2 2 0 0 0-1.594 1.594l-1.051 5.558a1 1 0 0 1-1.966 0l-1.051-5.558a2 2 0 0 0-1.594-1.594l-5.558-1.051a1 1 0 0 1 0-1.966l5.558-1.051a2 2 0 0 0 1.594-1.594zM20 2v4m2-2h-4"></path><circle cx="4" cy="20" r="2"></circle>'
  ),
  arrow: svg('<path d="M5 12h14m-7-7l7 7l-7 7"></path>'),
  arrowLeft: svg('<path d="m12 19-7-7 7-7"></path><path d="M19 12H5"></path>'),
  trash: svg(
    '<path d="M10 11v6m4-6v6m5-11v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path>'
  ),
  window: svg('<rect width="20" height="16" x="2" y="4" rx="2"></rect><path d="M14 4v4m4-4v4M2 8h20"></path>'),
  sliders: svg(
    '<path d="M10 5H3m9 14H3M14 3v4m2 10v4m5-9h-9m9 7h-5m5-14h-7m-6 5v4m0-2H3"></path>'
  ),
  chevron: svg('<path d="m9 18 6-6-6-6"></path>'),
  x: svg('<path d="M18 6L6 18M6 6l12 12"></path>'),
  warn: svg(
    '<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path><path d="M12 9v4m0 4h.01"></path>'
  ),
  pause: svg('<rect width="5" height="18" x="14" y="3" rx="1"></rect><rect width="5" height="18" x="5" y="3" rx="1"></rect>'),
  play: svg('<path d="m6 3 14 9-14 9V3z"></path>'),
  shield: svg(
    '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"></path><path d="m9 12l2 2l4-4"></path>'
  ),
  activity: svg('<path d="M22 12h-4l-3 9L9 3l-3 9H2"></path>'),
  history: svg(
    '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"></path><path d="M3 3v5h5"></path><path d="M12 7v5l4 2"></path>'
  ),
  list: svg('<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"></path>'),
  info: svg('<circle cx="12" cy="12" r="10"></circle><path d="M12 16v-4m0-4h.01"></path>'),
  check: svg('<path d="M20 6L9 17l-5-5"></path>'),
  eye: svg(
    '<path d="M2.062 12.348a1 1 0 0 1 0-.696a10.75 10.75 0 0 1 19.876 0a1 1 0 0 1 0 .696a10.75 10.75 0 0 1-19.876 0"></path><circle cx="12" cy="12" r="3"></circle>'
  ),
  eyeOff: svg(
    '<path d="M10.733 5.076a10.744 10.744 0 0 1 11.205 6.575a1 1 0 0 1 0 .696a10.747 10.747 0 0 1-1.444 2.49"></path><path d="M14.084 14.158a3 3 0 0 1-4.242-4.242"></path><path d="M17.479 17.499a10.75 10.75 0 0 1-15.417-5.151a1 1 0 0 1 0-.696a10.75 10.75 0 0 1 4.446-5.143"></path><path d="m2 2l20 20"></path>'
  ),
  key: svg('<path d="m15.5 7.5l2.3 2.3a1 1 0 0 0 1.4 0l2.1-2.1a1 1 0 0 0 0-1.4L19 4"></path><path d="m21 2l-9.6 9.6"></path><circle cx="7.5" cy="15.5" r="5.5"></circle>'),
  refresh: svg('<path d="M3 12a9 9 0 0 1 9-9a9.75 9.75 0 0 1 6.74 2.74L21 8"></path><path d="M21 3v5h-5"></path><path d="M21 12a9 9 0 0 1-9 9a9.75 9.75 0 0 1-6.74-2.74L3 16"></path><path d="M8 16H3v5"></path>'),
  stop: svg('<rect width="14" height="14" x="5" y="5" rx="2"></rect>'),
  skip: svg('<path d="m5 4l10 8l-10 8V4z"></path><path d="M19 5v14"></path>'),
  file: svg(
    '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7z"></path><path d="M14 2v4a2 2 0 0 0 2 2h4M16 13H8m8 4H8m2-8H8"></path>'
  ),
  tasks: svg('<path d="m3 17 2 2 4-4"></path><path d="m3 7 2 2 4-4"></path><path d="M13 6h8"></path><path d="M13 12h8"></path><path d="M13 18h8"></path>'),
  bot: svg(
    '<rect width="18" height="10" x="3" y="11" rx="2"></rect><circle cx="12" cy="5" r="2"></circle><path d="M12 7v4"></path><path d="M8 16h.01M16 16h.01"></path>'
  ),
  terminal: svg('<path d="m4 17l6-6l-6-6"></path><path d="M12 19h8"></path>'),
  lock: svg('<rect width="18" height="11" x="3" y="11" rx="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path>'),
};
