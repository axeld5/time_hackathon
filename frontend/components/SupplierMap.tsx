"use client";

import "leaflet/dist/leaflet.css";
import type { LatLngBoundsExpression } from "leaflet";
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip } from "react-leaflet";
import { fmtDec1, fmtPct } from "@/lib/format";
import { RISK_LABEL } from "@/lib/reference";
import type { Site, SupplierSummary } from "@/lib/types";
import { RISK_COLOR, RISK_RADIUS } from "./riskColors";


export type MapView = "europe" | "france";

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
  // "france" frames metropolitan France (Quimper + French suppliers); "europe" frames everything incl. Alba and Giresun.
  const framed = view === "france" ? suppliers.filter((s) => s.lon > -6 && s.lon < 8.5 && s.lat > 41 && s.lat < 51.5) : suppliers;
  const lats = [site.lat, ...framed.map((s) => s.lat)];
  const lons = [site.lon, ...framed.map((s) => s.lon)];
  const pad = view === "france" ? 0.6 : 1.5;
  const bounds: LatLngBoundsExpression = [
    [Math.min(...lats) - pad, Math.min(...lons) - pad],
    [Math.max(...lats) + pad, Math.max(...lons) + pad],
  ];
  const ordered = [...suppliers].sort((a, b) => RISK_RADIUS[a.risk] - RISK_RADIUS[b.risk]);
  return (
    <div style={{ height }} className="overflow-hidden rounded-lg border border-line">
      <MapContainer key={view} bounds={bounds} scrollWheelZoom={false} style={{ height: "100%", width: "100%" }} aria-label="Carte des fournisseurs et du site de Quimper">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {ordered.map((s) => (
          <Polyline
            key={`l-${s.supplier_id}`}
            positions={[
              [s.lat, s.lon],
              [site.lat, site.lon],
            ]}
            pathOptions={{ color: RISK_COLOR[s.risk], weight: s.risk === "high" ? 2 : 1.25, opacity: 0.45, dashArray: s.risk === "low" ? "4 4" : undefined }}
          />
        ))}
        {ordered.map((s) => (
          <CircleMarker
            key={s.supplier_id}
            center={[s.lat, s.lon]}
            radius={RISK_RADIUS[s.risk]}
            pathOptions={{ color: "#ffffff", weight: 2, fillColor: RISK_COLOR[s.risk], fillOpacity: 0.95 }}
          >
            <Tooltip direction="top" offset={[0, -6]}>
              <strong>{s.name}</strong>
              <br />
              {s.city} · {materialName(s.material_id)}
              <br />
              Risque {RISK_LABEL[s.risk].toLowerCase()} · prix {fmtPct(s.price_trend_pct, true)} · retard P50 {fmtDec1(s.delay_days_p50)} j · service{" "}
              {fmtPct(s.fill_rate_p50 * 100)}
            </Tooltip>
          </CircleMarker>
        ))}
        <CircleMarker center={[site.lat, site.lon]} radius={9} pathOptions={{ color: "#ffffff", weight: 3, fillColor: "#0d2340", fillOpacity: 1 }}>
          <Tooltip direction="left" offset={[-8, 0]} permanent>
            <strong>Quimper</strong> — site de production
          </Tooltip>
        </CircleMarker>
      </MapContainer>
    </div>
  );
}
