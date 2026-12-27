"""Otomatik raporlama modülü: CSV + grafikli modern HTML fiyat takip raporu."""
import base64
import io
from datetime import datetime, timedelta
from html import escape
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # ekransız ortamda da grafik çizebilmek için
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter

from processor import alert_mask, compare_sites

REPORTS_DIR = Path(__file__).resolve().parent / "reports"

BLUE, RED, GREEN = "#2563eb", "#dc2626", "#16a34a"


def _num(value):
    """1299.9 -> '1.299,90'"""
    return f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _tl(value):
    return "-" if pd.isna(value) else f"{_num(value)} TL"


def _pct(value):
    return "-" if pd.isna(value) else f"{value:+.1f}%"


def make_price_chart(product_history, name, target=None):
    """Bir ürünün fiyat geçmişi grafiğini PNG olarak (base64 metni) döndürür."""
    h = product_history.sort_values("timestamp")
    times = pd.to_datetime(h["timestamp"])
    prices = h["price"].astype(float)

    fig, ax = plt.subplots(figsize=(6.8, 3.2), dpi=120)
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#ffffff")

    ax.plot(
        times,
        prices,
        marker="o",
        color=BLUE,
        linewidth=2.2,
        markersize=6,
        label="Fiyat",
    )

    low, high = float(prices.min()), float(prices.max())
    span = high - low
    pad = span * 0.25 if span > 0 else max(high * 0.08, 5.0)
    ax.set_ylim(max(0, low - pad), high + pad)

    # Tek kayıt varsa veya aralık çok kısaysa tarih eksenini yıllara yayma
    if len(times) == 1 or (times.iloc[-1] - times.iloc[0]).total_seconds() < 3600:
        center = times.iloc[-1]
        ax.set_xlim(center - timedelta(hours=2), center + timedelta(hours=2))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d.%m %H:%M"))
        ax.xaxis.set_major_locator(mdates.HourLocator(interval=1))
    else:
        locator = mdates.AutoDateLocator()
        ax.xaxis.set_major_locator(locator)
        ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator))

    # Görülen en ucuz fiyatı işaretle
    i_min = prices.idxmin()
    ax.scatter(
        times.loc[i_min],
        prices.loc[i_min],
        color=GREEN,
        s=95,
        zorder=5,
        label=f"Görülen en ucuz ({_num(prices.loc[i_min])} TL)",
    )

    # Son fiyat etiketi
    ax.annotate(
        f"{_num(prices.iloc[-1])} TL",
        (times.iloc[-1], prices.iloc[-1]),
        textcoords="offset points",
        xytext=(0, 12),
        ha="center",
        fontsize=9,
        color="#0f172a",
        fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.3", fc="#eff6ff", ec="#bfdbfe", lw=1),
    )

    ax.set_title(name, fontsize=11, fontweight="bold", loc="left", color="#0f172a", pad=10)
    ax.set_ylabel("Fiyat (TL)", fontsize=9, color="#475569")
    ax.tick_params(colors="#475569", labelsize=8.5)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: _num(v).rsplit(",", 1)[0]))
    ax.grid(axis="y", color="#e2e8f0", linestyle="--", linewidth=0.8)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#cbd5e1")
    ax.legend(fontsize=8.5, loc="upper right", frameon=False)
    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=fig.get_facecolor())
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _get_category(row):
    val = row["category"] if "category" in row.index else None
    if pd.isna(val) or not str(val).strip():
        return "Genel"
    return str(val).strip()


def _status_badge(row):
    if row["newly_below"]:
        return "<span class='badge badge-deal'>Fırsat! Alınabilir</span>"
    if row["dropped"]:
        return "<span class='badge badge-deal'>Fiyat Düştü!</span>"
    if row["below_target"]:
        return "<span class='badge badge-good'>Alınabilir Fiyatta</span>"
    return "<span class='badge badge-watch'>Takipte</span>"


def _stock_badge(in_stock):
    if in_stock:
        return "<span class='stock stock-in'>Satışta</span>"
    return "<span class='stock stock-out'>Tükendi</span>"


def _build_html(analysis, charts, stamp):
    total_count = len(analysis)
    alerts = alert_mask(analysis)
    deal_mask = alerts | analysis["dropped"].fillna(False).astype(bool) | analysis["below_target"].fillna(False).astype(bool)
    deal_count = int(deal_mask.sum())
    in_stock_count = int(analysis["in_stock"].sum()) if "in_stock" in analysis else 0

    rows = []
    for idx, r in analysis.iterrows():
        row_cls = "deal-row" if bool(deal_mask.loc[idx]) else ""
        url = escape(str(r["url"]))
        name = escape(str(r["name"]))
        category = escape(_get_category(r))
        site = escape(str(r["site"]))
        prev_text = "—" if pd.isna(r["previous_price"]) else _tl(r["previous_price"])
        rows.append(
            f"<tr class='{row_cls}'>"
            f"<td class='product-cell'>"
            f"<a class='product-name' href='{url}' target='_blank' rel='noopener'>{name}</a>"
            f"<a class='visit-link' href='{url}' target='_blank' rel='noopener'>Siteye Git ↗</a>"
            f"</td>"
            f"<td><span class='cat-tag'>{category}</span></td>"
            f"<td><span class='site-tag'>{site}</span></td>"
            f"<td class='price-now'>{_tl(r['current_price'])}</td>"
            f"<td class='price-muted'>{prev_text}</td>"
            f"<td class='price-low'>{_tl(r['lowest_price'])}</td>"
            f"<td>{_stock_badge(r['in_stock'])}</td>"
            f"<td>{_status_badge(r)}</td>"
            f"</tr>"
        )

    cards = "".join(
        f"<div class='chart-card'><img alt='{escape(str(r['name']))} fiyat grafiği' "
        f"src='data:image/png;base64,{charts[r['url']]}'></div>"
        for _, r in analysis.iterrows()
        if r["url"] in charts
    )

    comparison = compare_sites(analysis)
    compare_section = ""
    if not comparison.empty:
        crow = "".join(
            f"<tr>"
            f"<td><strong>{escape(str(c['group']))}</strong></td>"
            f"<td class='price-low'>{escape(str(c['cheapest_site']))} — {_tl(c['cheapest_price'])}</td>"
            f"<td class='price-muted'>{escape(str(c['priciest_site']))} — {_tl(c['priciest_price'])}</td>"
            f"<td><span class='badge badge-deal'>{_tl(c['saving'])} daha ucuz</span></td>"
            f"</tr>"
            for _, c in comparison.iterrows()
        )
        compare_section = (
            "<section class='section'>"
            "<h2 class='section-title'>Mağaza Karşılaştırması</h2>"
            "<div class='table-card'><div class='table-wrap'><table>"
            "<thead><tr><th>Kitap / Ürün</th><th>En Ucuz Mağaza</th><th>Diğer Mağaza</th><th>Tasarruf</th></tr></thead>"
            f"<tbody>{crow}</tbody></table></div></div></section>"
        )

    chart_section = (
        f"<section class='section'><h2 class='section-title'>Fiyat Geçmişi</h2>"
        f"<div class='chart-grid'>{cards}</div></section>"
        if cards
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Fiyat Takip Listem</title>
<style>
  :root {{
    --bg: #f6f8fb;
    --surface: #ffffff;
    --border: #e2e8f0;
    --text: #0f172a;
    --muted: #64748b;
    --accent: #2563eb;
    --deal-text: #047857;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 32px 20px 56px;
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    line-height: 1.5;
  }}
  .container {{
    max-width: 1140px;
    margin: 0 auto;
  }}
  .header {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-end;
    gap: 16px;
    margin-bottom: 24px;
  }}
  .header h1 {{
    margin: 0;
    font-size: 1.75rem;
    font-weight: 700;
    letter-spacing: -0.02em;
  }}
  .subtitle {{
    margin: 4px 0 0;
    color: var(--muted);
    font-size: 0.92rem;
  }}
  .timestamp {{
    background: var(--surface);
    border: 1px solid var(--border);
    padding: 8px 14px;
    border-radius: 999px;
    font-size: 0.85rem;
    color: var(--muted);
  }}
  .stats {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: 14px;
    margin-bottom: 24px;
  }}
  .stat-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 16px 20px;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
  }}
  .stat-label {{
    font-size: 0.8rem;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 0.04em;
    font-weight: 600;
  }}
  .stat-value {{
    margin-top: 6px;
    font-size: 1.5rem;
    font-weight: 700;
    color: var(--text);
  }}
  .stat-value.highlight {{
    color: var(--deal-text);
  }}
  .table-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    box-shadow: 0 4px 16px rgba(15, 23, 42, 0.04);
    overflow: hidden;
  }}
  .table-wrap {{
    overflow-x: auto;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    min-width: 720px;
  }}
  thead th {{
    background: #f8fafc;
    color: #475569;
    font-size: 0.78rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    padding: 14px 18px;
    text-align: left;
    border-bottom: 1px solid var(--border);
  }}
  tbody td {{
    padding: 15px 18px;
    border-bottom: 1px solid #f1f5f9;
    vertical-align: middle;
    font-size: 0.94rem;
  }}
  tbody tr:last-child td {{
    border-bottom: none;
  }}
  tbody tr:hover {{
    background: #f8fafc;
  }}
  tbody tr.deal-row {{
    background: #f0fdf4;
  }}
  tbody tr.deal-row:hover {{
    background: #dcfce7;
  }}
  .product-cell {{
    display: flex;
    flex-direction: column;
    gap: 3px;
  }}
  .product-name {{
    color: var(--text);
    text-decoration: none;
    font-weight: 600;
  }}
  .product-name:hover {{
    color: var(--accent);
  }}
  .visit-link {{
    font-size: 0.8rem;
    color: var(--accent);
    text-decoration: none;
    width: fit-content;
  }}
  .visit-link:hover {{
    text-decoration: underline;
  }}
  .cat-tag {{
    display: inline-block;
    background: #eef2ff;
    color: #3730a3;
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 0.8rem;
    font-weight: 600;
    white-space: nowrap;
  }}
  .site-tag {{
    display: inline-block;
    background: #f1f5f9;
    color: #334155;
    padding: 4px 10px;
    border-radius: 8px;
    font-size: 0.82rem;
    font-weight: 500;
  }}
  .price-now {{
    font-weight: 700;
    color: var(--text);
    white-space: nowrap;
  }}
  .price-muted {{
    color: var(--muted);
    white-space: nowrap;
  }}
  .price-low {{
    font-weight: 600;
    color: var(--deal-text);
    white-space: nowrap;
  }}
  .stock {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 0.84rem;
    font-weight: 600;
  }}
  .stock::before {{
    content: "";
    width: 7px;
    height: 7px;
    border-radius: 50%;
  }}
  .stock-in {{ color: #15803d; }}
  .stock-in::before {{ background: #22c55e; }}
  .stock-out {{ color: #b91c1c; }}
  .stock-out::before {{ background: #ef4444; }}
  .badge {{
    display: inline-block;
    padding: 5px 11px;
    border-radius: 999px;
    font-size: 0.8rem;
    font-weight: 600;
    white-space: nowrap;
  }}
  .badge-deal {{ background: #d1fae5; color: #065f46; }}
  .badge-good {{ background: #dbeafe; color: #1e40af; }}
  .badge-drop {{ background: #fef3c7; color: #92400e; }}
  .badge-watch {{ background: #f1f5f9; color: #475569; }}
  .section {{
    margin-top: 32px;
  }}
  .section-title {{
    margin: 0 0 14px;
    font-size: 1.2rem;
    font-weight: 700;
    color: var(--text);
  }}
  .chart-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(460px, 1fr));
    gap: 18px;
  }}
  .chart-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 14px;
    box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
  }}
  .chart-card img {{
    width: 100%;
    height: auto;
    display: block;
  }}
  @media (max-width: 600px) {{
    .chart-grid {{ grid-template-columns: 1fr; }}
  }}
</style>
</head>
<body>
  <div class="container">
    <header class="header">
      <div>
        <h1>Fiyat Takip Listem</h1>
        <p class="subtitle">Takip edilen kitapların güncel mağaza fiyatları ve indirim durumu</p>
      </div>
      <div class="timestamp">Son kontrol: {stamp}</div>
    </header>

    <section class="stats">
      <div class="stat-card">
        <div class="stat-label">Takip Edilen Kitap</div>
        <div class="stat-value">{total_count}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Fiyatı Düşen / Fırsat</div>
        <div class="stat-value highlight">{deal_count}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Satışta Olan</div>
        <div class="stat-value">{in_stock_count} / {total_count}</div>
      </div>
    </section>

    <div class="table-card">
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Kitap</th>
              <th>Kategori</th>
              <th>Mağaza</th>
              <th>Şu Anki Fiyat</th>
              <th>Önceki Fiyat</th>
              <th>Görülen En Ucuz</th>
              <th>Stok Durumu</th>
              <th>Bildirim Durumu</th>
            </tr>
          </thead>
          <tbody>
            {''.join(rows)}
          </tbody>
        </table>
      </div>
    </div>

    {compare_section}
    {chart_section}
  </div>
</body>
</html>"""


def generate_report(analysis, history=None, out_dir=REPORTS_DIR):
    """En az bir ürün belirlenen fiyata YENİ düştüyse CSV + HTML rapor üretir
    (aynı ürün için her çalıştırmada tekrar rapor çıkmaz). Üretilmezse None döner.
    `history` verilirse rapora her ürün için fiyat grafiği eklenir."""
    hits = analysis[alert_mask(analysis)]
    if hits.empty:
        return None

    charts = {}
    if history is not None:
        for _, r in analysis.iterrows():
            h = history[history["url"] == r["url"]]
            if not h.empty:
                charts[r["url"]] = make_price_chart(h, r["name"], r["target_price"])

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    name = f"rapor_{now:%Y%m%d_%H%M%S}"

    hits.to_csv(out / f"{name}.csv", index=False, encoding="utf-8-sig")
    html_path = out / f"{name}.html"
    html_path.write_text(_build_html(analysis, charts, f"{now:%d.%m.%Y %H:%M}"), encoding="utf-8")
    return html_path