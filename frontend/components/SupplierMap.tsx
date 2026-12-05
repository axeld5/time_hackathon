"use client";

import "leaflet/dist/leaflet.css";
import type { LatLngBoundsExpression } from "leaflet";
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip } from "react-leaflet";
import { fmtDec1, fmtPct } from "@/lib/format";
import { RISK_LABEL, countryName } from "@/lib/reference";
import type { RiskLevel, Site, SupplierSummary } from "@/lib/types";
import { RISK_COLOR, RISK_RADIUS } from "./riskColors";

export type MapView = "europe" | "world";

const RISK_RANK: Record<RiskLevel, number> = { low: 0, medium: 1, high: 2 };

/** Suppliers are import flows located at their origin country: group those sharing a point. */
interface Origin {
  key: string;
  lat: number;
  lon: number;
  label: string;
  risk: RiskLevel;
  suppliers: SupplierSummary[];
}

function groupByOrigin(suppliers: SupplierSummary[]): Origin[] {
  const map = new Map<string, Origin>();
  for (const s of suppliers) {
    const key = `${s.lat.toFixed(3)},${s.lon.toFixed(3)}`;
    const o = map.get(key);
    if (o) {
      o.suppliers.push(s);
      if (RISK_RANK[s.risk] > RISK_RANK[o.risk]) o.risk = s.risk;
    } else {
      map.set(key, { key, lat: s.lat, lon: s.lon, label: s.country ? countryName(s.country) : s.city, risk: s.risk, suppliers: [s] });
    }
  }
  return [...map.values()].map((o) => ({
    ...o,
    suppliers: [...o.suppliers].sort((a, b) => RISK_RANK[b.risk] - RISK_RANK[a.risk]),
  }));
}

const inEurope = (o: { lat: number; lon: number }) => o.lon > -25 && o.lon < 50 && o.lat > 33 && o.lat < 72;

export default function SupplierMap({
  site,
  suppliers,
  view = "europe",
  height = 440,
  materialName = (id: string) => id,
}: {
  site: Site;
  suppliers: SupplierSummary[];
  view?: MapView;
  height?: number;
  materialName?: (id: string) => string;
}) {
  const origins = groupByOrigin(suppliers);
  // "europe" frames the site and European / near-East origins; "world" frames every origin.
  const framed = view === "europe" ? origins.filter(inEurope) : origins;
  const lats = [site.lat, ...framed.map((s) => s.lat)];
  const lons = [site.lon, ...framed.map((s) => s.lon)];
  const pad = view === "europe" ? 1.5 : 4;
  const bounds: LatLngBoundsExpression = [
    [Math.min(...lats) - pad, Math.min(...lons) - pad],
    [Math.max(...lats) + pad, Math.max(...lons) + pad],
  ];
  const ordered = [...origins].sort((a, b) => RISK_RADIUS[a.risk] - RISK_RADIUS[b.risk]);
  return (
    <div style={{ height }} className="overflow-hidden rounded-lg border border-line">
      <MapContainer
        key={view}
        bounds={bounds}
        scrollWheelZoom={false}
        worldCopyJump
        style={{ height: "100%", width: "100%" }}
        aria-label="Map of import origins and the Quimper production site"
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {ordered.map((o) => (
          <Polyline
            key={`l-${o.key}`}
            positions={[
              [o.lat, o.lon],
              [site.lat, site.lon],
            ]}
            pathOptions={{ color: RISK_COLOR[o.risk], weight: o.risk === "high" ? 2 : 1.25, opacity: 0.45, dashArray: o.risk === "low" ? "4 4" : undefined }}
          />
        ))}
        {ordered.map((o) => (
          <CircleMarker
            key={o.key}
            center={[o.lat, o.lon]}
            radius={RISK_RADIUS[o.risk]}
            pathOptions={{ color: "var(--halo)", weight: 2, fillColor: RISK_COLOR[o.risk], fillOpacity: 0.95 }}
          >
            <Tooltip direction="top" offset={[0, -6]}>
              <strong>{o.label}</strong> · {o.suppliers.length} import flow{o.suppliers.length === 1 ? "" : "s"}
              {o.suppliers.map((s) => (
                <span key={s.supplier_id} style={{ display: "block" }}>
                  {materialName(s.material_id)}: {RISK_LABEL[s.risk].toLowerCase()} risk · price {fmtPct(s.price_trend_pct, true)} · delay P50{" "}
                  {fmtDec1(s.delay_days_p50)} d · fill {fmtPct(s.fill_rate_p50 * 100)}
                </span>
              ))}
            </Tooltip>
          </CircleMarker>
        ))}
        <CircleMarker center={[site.lat, site.lon]} radius={9} pathOptions={{ color: "var(--halo)", weight: 3, fillColor: "var(--map-site)", fillOpacity: 1 }}>
          <Tooltip direction="left" offset={[-8, 0]} permanent>
            <strong>{site.city}</strong> — production site
          </Tooltip>
        </CircleMarker>
      </MapContainer>
    </div>
  );
}
