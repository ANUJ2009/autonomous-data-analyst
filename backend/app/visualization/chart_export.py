"""Shared Plotly export styling and entrance animation for dashboard charts."""
from __future__ import annotations

from pathlib import Path


_CHART_POST_SCRIPT = r"""
(function () {
  const gd = document.getElementById('{plot_id}');
  if (!gd || !window.Plotly || !gd.data || !gd.data.length) return;
  const finalData = gd.data.map(trace => {
    const copy = {};
    Object.keys(trace).forEach(key => { copy[key] = trace[key]; });
    return copy;
  });
  const initialData = finalData.map(trace => {
    const initial = {};
    if (Array.isArray(trace.y) && trace.y.every(v => typeof v === 'number' && Number.isFinite(v))) {
      initial.y = trace.y.map(() => 0);
    }
    if (trace.marker && typeof trace.marker === 'object') {
      initial['marker.opacity'] = 0.08;
    }
    if (trace.line && typeof trace.line === 'object') {
      initial['line.width'] = Math.max(1, (trace.line.width || 2) * 0.55);
    }
    return initial;
  });
  const hasMotion = initialData.some(item => Object.keys(item).length);
  if (!hasMotion || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  Plotly.restyle(gd, initialData).then(() => Plotly.animate(
    gd,
    { data: finalData },
    { transition: { duration: 900, easing: 'cubic-in-out' }, frame: { duration: 900, redraw: false } }
  )).catch(() => {});
})();
"""


def write_animated_chart(figure, path: str | Path) -> None:
    """Write a responsive, softly themed Plotly chart with an entrance animation."""
    figure.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(239,243,252,0.78)",
        font={"family": "Inter, ui-sans-serif, system-ui, sans-serif", "color": "#344365", "size": 12},
        title={"font": {"size": 17, "color": "#202d4b"}, "x": 0.04, "xanchor": "left"},
        margin={"l": 58, "r": 24, "t": 62, "b": 58},
        hoverlabel={"bgcolor": "#202b50", "font": {"color": "#ffffff", "size": 12}, "bordercolor": "#7774ed"},
        transition={"duration": 700, "easing": "cubic-in-out"},
        autosize=True,
    )
    figure.update_xaxes(showgrid=False, zeroline=False, linecolor="rgba(130,145,180,.25)")
    figure.update_yaxes(gridcolor="rgba(142,157,190,.20)", zeroline=False, linecolor="rgba(130,145,180,.18)")
    figure.write_html(
        str(path),
        include_plotlyjs=True,
        full_html=True,
        config={"responsive": True, "displaylogo": False, "scrollZoom": False},
        post_script=_CHART_POST_SCRIPT,
    )
