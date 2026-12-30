/** A quiet, pale base map, so the weather and routes carry the colour. */
export const MAP_STYLES: google.maps.MapTypeStyle[] = [
  { stylers: [{ saturation: -85 }, { lightness: 12 }] },
  { featureType: "poi", stylers: [{ visibility: "off" }] },
  { featureType: "transit", stylers: [{ visibility: "off" }] },
  { featureType: "road", elementType: "labels.icon", stylers: [{ saturation: 0 }] },
  { featureType: "road.local", stylers: [{ visibility: "simplified" }] },
];
