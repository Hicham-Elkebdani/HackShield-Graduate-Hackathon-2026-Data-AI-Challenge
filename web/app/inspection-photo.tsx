import type { Evidence, PhotoAssessment } from "./claim-result";

export type InspectionPhoto = {
  src: string;
  name: string;
  assessment?: PhotoAssessment;
  zones: Evidence[];
};

const views = ["Vue d’ensemble", "Détail du dommage", "Gros plan"];
export const viewName = (index: number) => views[index];

function geometry(evidence?: Evidence) {
  if (!evidence) return;
  const { bbox_xyxy: box, image_width: width, image_height: height } = evidence.attributes;
  if (typeof width !== "number" || typeof height !== "number" || width <= 0 || height <= 0 ||
      !Array.isArray(box) || box.length !== 4 || !box.every(Number.isFinite)) return;
  const [left, top, right, bottom] = box as number[];
  if (right <= left || bottom <= top) return;
  return { width, height, left, top, right, bottom };
}

export function PhotoFrame({ photo, view, zone, thumbnail = false, fill = false }: {
  photo: InspectionPhoto; view: number; zone: number; thumbnail?: boolean; fill?: boolean;
}) {
  const selected = geometry(photo.zones[zone]);
  if (!selected) return <img className="inspection-original" src={photo.src} alt={thumbnail ? "" : photo.name} />;
  const { width, height, left, top, right, bottom } = selected;
  const crop = view === 0 ? 1 : (view === 1 ? 1.45 : 0.78) *
    Math.max((right - left) / width, (bottom - top) / height);
  const w = width * Math.min(1, crop);
  const h = height * Math.min(1, crop);
  const x = Math.max(0, Math.min(width - w, (left + right - w) / 2));
  const y = Math.max(0, Math.min(height - h, (top + bottom - h) / 2));
  const fontSize = w * 0.021;
  return <svg viewBox={[x, y, w, h].join(" ")} className="inspection-frame"
    role={thumbnail ? undefined : "img"} aria-hidden={thumbnail || undefined}
    aria-label={photo.name + " · " + viewName(view)} preserveAspectRatio={fill || thumbnail ? "xMidYMid slice" : "xMidYMid meet"}>
    <image href={photo.src} width={width} height={height} />
    {!thumbnail && photo.zones.map((item, index) => {
      const box = geometry(item);
      if (!box) return null;
      const active = zone === index;
      const labelX = Math.max(box.left, x);
      const labelY = Math.max(box.top - fontSize * 1.6, y);
      return <g key={item.evidence_id} opacity={active ? 1 : .65}>
        <rect x={box.left} y={box.top} width={box.right - box.left} height={box.bottom - box.top}
          fill="none" stroke="#ffba49" strokeWidth={active ? 3 : 1.5} vectorEffect="non-scaling-stroke" />
        {active && view < 2 && <g transform={"translate(" + labelX + " " + labelY + ")"}><g className="inspection-zone-label">
          <rect width={fontSize * 7.6} height={fontSize * 1.6} rx={fontSize * .14} fill="#ffba49" />
          <text x={fontSize * .36} y={fontSize * 1.14} fontSize={fontSize} fontWeight="700" fill="#1a1813">
            Zone {index + 1} · {Math.round(item.confidence * 100)} %
          </text>
        </g></g>}
      </g>;
    })}
  </svg>;
}
