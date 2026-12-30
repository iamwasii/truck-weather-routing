const SVG = `<svg xmlns="http://www.w3.org/2000/svg" width="72" height="72" viewBox="0 0 36 36">
    <circle cx="18" cy="18" r="16" fill="rgb(27 42 53)" stroke="#fff" stroke-width="2.5"/>
    <path fill="#fff" d="M8 12h11v10H8zM20.5 14.500h4l3.5 4V22h-7.500z"/>
    <circle cx="12.5" cy="23" r="2.2" fill="#fff" stroke="rgb(27 42 53)"/>
    <circle cx="23.5" cy="23" r="2.2" fill="#fff" stroke="rgb(27 42 53)"/>
  </svg>`;

/** A white truck on a dark disc, in the shape deck.gl's IconLayer expects. */
export const TRUCK_ICON = {
  url: `data:image/svg+xml;utf8,${encodeURIComponent(SVG)}`,
  width: 72,
  height: 72,
};
