import React, { useMemo, useState } from 'react';
import {
  CameraSensorProfile,
  IlluminantProfile,
  InkMaterialProfile,
  PaperMaterialProfile,
  SPECTRAL_BANDS_NM,
  wavelengthNmToRgb,
} from '../synth/spectrify';

export type SpectralPlotTab = 'combined' | 'illuminant' | 'materials' | 'camera' | 'radiance';

interface SpectrifyChartProps {
  illuminant: IlluminantProfile;
  paper: PaperMaterialProfile;
  ink: InkMaterialProfile;
  camera: CameraSensorProfile;
  paperRadiance: readonly number[];
  inkRadiance: readonly number[];
  activeWavelengthNm: number;
  onSelectWavelengthNm?: (nm: number) => void;
}

const CHART_W = 680;
const CHART_H = 186;
const PAD_L = 42;
const PAD_R = 16;
const PAD_T = 16;
const PAD_B = 34;
const PLOT_W = CHART_W - PAD_L - PAD_R;
const PLOT_H = CHART_H - PAD_T - PAD_B;

function xForBand(idx: number): number {
  return PAD_L + (idx / (SPECTRAL_BANDS_NM.length - 1)) * PLOT_W;
}

function yForValue(val: number, maxY: number): number {
  const norm = Math.max(0, Math.min(1, val / Math.max(1e-4, maxY)));
  return PAD_T + (1 - norm) * PLOT_H;
}

function toPolyline(values: readonly number[], maxY: number): string {
  return values.map((v, i) => `${xForBand(i).toFixed(1)},${yForValue(v, maxY).toFixed(1)}`).join(' ');
}

function toAreaPath(values: readonly number[], maxY: number): string {
  const pts = values.map((v, i) => `${xForBand(i).toFixed(1)},${yForValue(v, maxY).toFixed(1)}`);
  const baseY = (PAD_T + PLOT_H).toFixed(1);
  return `M ${xForBand(0).toFixed(1)},${baseY} L ${pts.join(' L ')} L ${xForBand(values.length - 1).toFixed(1)},${baseY} Z`;
}

export const SpectrifyChart: React.FC<SpectrifyChartProps> = ({
  illuminant,
  paper,
  ink,
  camera,
  paperRadiance,
  inkRadiance,
  activeWavelengthNm,
  onSelectWavelengthNm,
}) => {
  const [tab, setTab] = useState<SpectralPlotTab>('combined');
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const selectedIdx = useMemo(() => {
    if (hoverIdx !== null) return hoverIdx;
    return Math.max(0, Math.min(SPECTRAL_BANDS_NM.length - 1, Math.round((activeWavelengthNm - 400) / 10)));
  }, [hoverIdx, activeWavelengthNm]);

  const maxY = useMemo(() => {
    if (tab === 'illuminant') return Math.max(1.2, ...illuminant.spd) * 1.08;
    if (tab === 'materials') return 1.15;
    if (tab === 'camera') return 1.1;
    if (tab === 'radiance') return Math.max(1.2, ...paperRadiance) * 1.08;
    return Math.max(1.3, ...illuminant.spd) * 1.05;
  }, [tab, illuminant.spd, paperRadiance]);

  const handleSvgPointer = (e: React.MouseEvent<SVGSVGElement>, commit: boolean) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const relX = ((e.clientX - rect.left) / Math.max(1, rect.width)) * CHART_W;
    const t = Math.max(0, Math.min(1, (relX - PAD_L) / PLOT_W));
    const idx = Math.round(t * (SPECTRAL_BANDS_NM.length - 1));
    setHoverIdx(idx);
    if (commit && onSelectWavelengthNm) {
      onSelectWavelengthNm(SPECTRAL_BANDS_NM[idx]);
    }
  };

  const probeNm = SPECTRAL_BANDS_NM[selectedIdx];
  const probeX = xForBand(selectedIdx);

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2.5">
        <div>
          <h3 className="text-xs font-semibold text-slate-900">
            31-Band Spectral Physics Response (400–700 nm · 10 nm)
          </h3>
          <div className="mt-0.5 font-mono text-[11px] text-slate-500 tabular-nums">
            <span>λ = {probeNm} nm</span>
            <span aria-hidden="true"> · </span>
            <span>I(λ) {illuminant.spd[selectedIdx].toFixed(2)}</span>
            <span aria-hidden="true"> · </span>
            <span>R_paper {paper.reflectance[selectedIdx].toFixed(2)}</span>
            <span aria-hidden="true"> · </span>
            <span>R_ink {ink.reflectance[selectedIdx].toFixed(2)}</span>
            <span aria-hidden="true"> · </span>
            <span>
              CFA ({camera.sR[selectedIdx].toFixed(2)}, {camera.sG[selectedIdx].toFixed(2)}, {camera.sB[selectedIdx].toFixed(2)})
            </span>
          </div>
        </div>

        <div className="flex items-center gap-0.5 rounded-md bg-slate-100 p-0.5">
          {(
            [
              ['combined', 'Combined'],
              ['illuminant', 'Illuminant'],
              ['materials', 'Reflectance'],
              ['camera', 'Camera CFA'],
              ['radiance', 'Radiance'],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`whitespace-nowrap rounded px-2 py-1 text-[11px] font-medium transition-colors ${
                tab === id ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="mt-2.5">
        <svg
          viewBox={`0 0 ${CHART_W} ${CHART_H}`}
          className="h-auto w-full cursor-crosshair select-none"
          role="img"
          aria-label="31-band spectral reflectance, illuminant, and camera sensor sensitivity chart"
          onMouseMove={(e) => handleSvgPointer(e, false)}
          onMouseLeave={() => setHoverIdx(null)}
          onClick={(e) => handleSvgPointer(e, true)}
        >
          {/* Horizontal grid lines */}
          {[0, 0.25, 0.5, 0.75, 1.0].map((frac) => {
            const y = PAD_T + (1 - frac) * PLOT_H;
            const labelVal = (frac * maxY).toFixed(1);
            return (
              <g key={frac}>
                <line
                  x1={PAD_L}
                  y1={y}
                  x2={CHART_W - PAD_R}
                  y2={y}
                  stroke="#e2e8f0"
                  strokeWidth={1}
                />
                <text
                  x={PAD_L - 6}
                  y={y + 3.5}
                  textAnchor="end"
                  fontSize="9.5"
                  fontFamily="IBM Plex Mono, monospace"
                  fill="#64748b"
                >
                  {labelVal}
                </text>
              </g>
            );
          })}

          {/* Vertical 50nm wavelength ticks */}
          {[400, 450, 500, 550, 600, 650, 700].map((nm) => {
            const idx = (nm - 400) / 10;
            const x = xForBand(idx);
            return (
              <g key={nm}>
                <line
                  x1={x}
                  y1={PAD_T}
                  x2={x}
                  y2={PAD_T + PLOT_H}
                  stroke="#f1f5f9"
                  strokeWidth={1}
                />
                <text
                  x={x}
                  y={CHART_H - 4}
                  textAnchor="middle"
                  fontSize="9.5"
                  fontFamily="IBM Plex Mono, monospace"
                  fill="#64748b"
                >
                  {nm}nm
                </text>
              </g>
            );
          })}

          {/* Visible spectrum reference bar directly below x-axis */}
          {SPECTRAL_BANDS_NM.map((nm, i) => {
            const [r, g, b] = wavelengthNmToRgb(nm);
            const segW = PLOT_W / SPECTRAL_BANDS_NM.length;
            return (
              <rect
                key={nm}
                x={PAD_L + i * segW}
                y={PAD_T + PLOT_H + 3}
                width={segW + 0.6}
                height={6}
                fill={`rgb(${r},${g},${b})`}
                opacity={0.85}
              />
            );
          })}

          {/* Curves per selected tab */}
          {(tab === 'combined' || tab === 'illuminant') && (
            <>
              <path d={toAreaPath(illuminant.spd, maxY)} fill="#f59e0b" fillOpacity={0.1} />
              <polyline
                points={toPolyline(illuminant.spd, maxY)}
                fill="none"
                stroke="#d97706"
                strokeWidth={2}
              />
            </>
          )}

          {(tab === 'combined' || tab === 'materials') && (
            <>
              <polyline
                points={toPolyline(paper.reflectance, maxY)}
                fill="none"
                stroke="#0f172a"
                strokeWidth={2}
              />
              <polyline
                points={toPolyline(ink.reflectance, maxY)}
                fill="none"
                stroke="#475569"
                strokeWidth={1.7}
                strokeDasharray="4 3"
              />
            </>
          )}

          {(tab === 'combined' || tab === 'camera') && (
            <>
              <polyline
                points={toPolyline(camera.sR, maxY)}
                fill="none"
                stroke="#dc2626"
                strokeWidth={tab === 'camera' ? 2 : 1.3}
                strokeOpacity={tab === 'camera' ? 1 : 0.72}
              />
              <polyline
                points={toPolyline(camera.sG, maxY)}
                fill="none"
                stroke="#16a34a"
                strokeWidth={tab === 'camera' ? 2 : 1.3}
                strokeOpacity={tab === 'camera' ? 1 : 0.72}
              />
              <polyline
                points={toPolyline(camera.sB, maxY)}
                fill="none"
                stroke="#2563eb"
                strokeWidth={tab === 'camera' ? 2 : 1.3}
                strokeOpacity={tab === 'camera' ? 1 : 0.72}
              />
            </>
          )}

          {tab === 'radiance' && (
            <>
              <path d={toAreaPath(paperRadiance, maxY)} fill="#0284c7" fillOpacity={0.14} />
              <polyline
                points={toPolyline(paperRadiance, maxY)}
                fill="none"
                stroke="#0284c7"
                strokeWidth={2}
              />
              <polyline
                points={toPolyline(inkRadiance, maxY)}
                fill="none"
                stroke="#334155"
                strokeWidth={1.8}
                strokeDasharray="4 3"
              />
            </>
          )}

          {/* Active / Hover wavelength vertical hairline cursor */}
          <line
            x1={probeX}
            y1={PAD_T}
            x2={probeX}
            y2={PAD_T + PLOT_H + 9}
            stroke="#0f172a"
            strokeWidth={1.2}
            strokeDasharray="2 2"
          />
          <circle
            cx={probeX}
            cy={yForValue(
              tab === 'radiance'
                ? paperRadiance[selectedIdx]
                : tab === 'materials'
                  ? paper.reflectance[selectedIdx]
                  : tab === 'camera'
                    ? Math.max(camera.sR[selectedIdx], camera.sG[selectedIdx], camera.sB[selectedIdx])
                    : illuminant.spd[selectedIdx],
              maxY
            )}
            r={3.5}
            fill="#0f172a"
          />
        </svg>

        {/* Clean inline legend */}
        <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-slate-600">
          {(tab === 'combined' || tab === 'illuminant') && (
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-block h-0.5 w-3.5 bg-amber-600" />
              Illuminant I(λ) · {illuminant.cctK}K
            </span>
          )}
          {(tab === 'combined' || tab === 'materials') && (
            <>
              <span className="inline-flex items-center gap-1.5">
                <span className="inline-block h-0.5 w-3.5 bg-slate-900" />
                Paper R(λ)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="inline-block h-0.5 w-3.5 border-t-2 border-dashed border-slate-500" />
                Ink R(λ)
              </span>
            </>
          )}
          {(tab === 'combined' || tab === 'camera') && (
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-block h-0.5 w-2.5 bg-red-600" />
              <span className="inline-block h-0.5 w-2.5 bg-green-600" />
              <span className="inline-block h-0.5 w-2.5 bg-blue-600" />
              Camera CFA S_R/G/B(λ)
            </span>
          )}
          {tab === 'radiance' && (
            <>
              <span className="inline-flex items-center gap-1.5">
                <span className="inline-block h-0.5 w-3.5 bg-sky-600" />
                Reflected Paper L(λ)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="inline-block h-0.5 w-3.5 border-t-2 border-dashed border-slate-700" />
                Reflected Ink L(λ)
              </span>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
