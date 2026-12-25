"""Streamlit panosu (bonus): fiyatları, grafikleri ve raporları tarayıcıda gösterir.

Çalıştırmak için:  streamlit run app.py
"""
import base64
import contextlib
import io
import json
from datetime import datetime

import pandas as pd
import streamlit as st

import main
import processor
import reporter

st.set_page_config(page_title="Fiyat Takip Botu", page_icon="🛒", layout="wide")
st.title("🛒 Akıllı Fiyat ve Stok Takip Botu")

# ---------- Kenar çubuğu ----------
st.sidebar.header("⚙️ Ayarlar")
demo = st.sidebar.radio("Veri kaynağı", ["Gerçek veri", "Demo (sahte) veri"]) == "Demo (sahte) veri"
history_path = main.DEMO_HISTORY if demo else processor.HISTORY_PATH

if st.sidebar.button("🔄 Şimdi tara", width="stretch"):
    log = io.StringIO()
    with st.spinner("Taranıyor..."), contextlib.redirect_stdout(log):
        try:
            main.run(demo=demo)
        except Exception as err:  # arayüz çökmesin
            print(f"[HATA] {err}")
    st.session_state["last_log"] = log.getvalue()
    st.rerun()

st.sidebar.header("🔎 Filtreler")
name_filter = st.sidebar.text_input("Ürün adı içeriyor")
max_price = st.sidebar.number_input("En yüksek fiyat (0 = sınırsız)", min_value=0.0, value=0.0, step=10.0)
only_in_stock = st.sidebar.checkbox("Sadece stokta olanlar")

# ---------- Veri ----------
try:
    products = main.load_products()
except (ValueError, FileNotFoundError) as err:
    st.error(f"urls.json okunamadı: {err}")
    st.stop()

history = processor.load_history(history_path)
analysis = processor.analyze(history, products)

if "last_log" in st.session_state:
    with st.expander("Son tarama çıktısı", expanded=False):
        st.code(st.session_state["last_log"] or "(çıktı yok)")

tab_products, tab_add, tab_reports = st.tabs(["📊 Ürünler", "➕ Ürün Ekle / Hedef Güncelle", "📄 Raporlar"])

# ---------- Ürünler ----------
with tab_products:
    if analysis.empty:
        st.info("Henüz veri yok. Soldaki **🔄 Şimdi tara** düğmesine basın.")
    else:
        view = analysis.copy()
        if name_filter:
            view = view[view["name"].str.contains(name_filter, case=False, na=False)]
        if max_price > 0:
            view = view[view["current_price"] <= max_price]
        if only_in_stock:
            view = view[view["in_stock"]]

        last_scan = history["timestamp"].max()
        c1, c2, c3 = st.columns(3)
        c1.metric("Takip edilen ürün", len(analysis))
        c2.metric("Hedefin altında", int(analysis["below_target"].sum()))
        c3.metric("Son tarama", f"{last_scan:%d.%m.%Y %H:%M}")

        table = pd.DataFrame(
            {
                "Ürün": view["name"],
                "Site": view["site"],
                "Güncel": view["current_price"],
                "Önceki": view["previous_price"],
                "Değişim %": view["change_pct"],
                "En düşük": view["lowest_price"],
                "Hedef": view["target_price"],
                "Stok": view["in_stock"].map({True: "Var", False: "Yok"}),
                "Durum": view.apply(
                    lambda r: "🎯 Hedefe yeni ulaştı" if r["newly_below"]
                    else "✅ Hedefin altında" if r["below_target"]
                    else "📉 Düştü" if r["dropped"] else "—",
                    axis=1,
                ),
            }
        )
        st.dataframe(
            table,
            hide_index=True,
            width="stretch",
            column_config={
                "Güncel": st.column_config.NumberColumn(format="%.2f"),
                "Önceki": st.column_config.NumberColumn(format="%.2f"),
                "Değişim %": st.column_config.NumberColumn(format="%+.1f%%"),
                "En düşük": st.column_config.NumberColumn(format="%.2f"),
                "Hedef": st.column_config.NumberColumn(format="%.2f"),
            },
        )

        comparison = processor.compare_sites(view)
        if not comparison.empty:
            st.subheader("🏷️ Site karşılaştırması")
            st.dataframe(
                comparison.rename(
                    columns={
                        "group": "Ürün grubu", "cheapest_site": "En ucuz site", "cheapest_price": "En ucuz fiyat",
                        "priciest_site": "En pahalı site", "priciest_price": "En pahalı fiyat",
                        "saving": "Fark", "saving_pct": "Fark %",
                    }
                ),
                hide_index=True, width="stretch",
            )

        st.subheader("📈 Fiyat geçmişi")
        cols = st.columns(2)
        for i, (_, r) in enumerate(view.iterrows()):
            h = history[history["url"] == r["url"]]
            if h.empty:
                continue
            png = base64.b64decode(reporter.make_price_chart(h, r["name"], r["target_price"]))
            cols[i % 2].image(png, width="stretch")

# ---------- Ürün ekle / hedef güncelle ----------
with tab_add:
    st.subheader("Yeni ürün ekle")
    with st.form("add_product", clear_on_submit=True):
        name = st.text_input("Ürün adı")
        url = st.text_input("Ürün sayfası adresi (https://...)")
        target = st.number_input("Hedef fiyat", min_value=0.0, step=10.0)
        price_sel = st.text_input("Fiyat CSS seçicisi", placeholder="p.price_color")
        name_sel = st.text_input("Ürün adı CSS seçicisi (isteğe bağlı)", placeholder="h1")
        group = st.text_input("Karşılaştırma grubu (isteğe bağlı, aynı ürün için aynı yazın)")
        submitted = st.form_submit_button("Ekle")

    if submitted:
        if not url.startswith("http") or not price_sel or target <= 0:
            st.error("Adres (http ile başlamalı), fiyat seçicisi ve 0'dan büyük hedef fiyat gerekli.")
        elif any(p["url"] == url for p in products):
            st.warning("Bu adres zaten takip ediliyor.")
        else:
            entry = {"name": name or url, "url": url, "target_price": target, "price_selector": price_sel}
            if name_sel:
                entry["name_selector"] = name_sel
            if group:
                entry["group"] = group
            raw = json.loads(main.URLS_PATH.read_text(encoding="utf-8"))
            raw.append(entry)
            main.URLS_PATH.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
            st.success("Ürün eklendi. Sonraki taramada takibe alınacak.")

    st.subheader("Hedef fiyatı güncelle")
    if products:
        names = [f"{p.get('name', p['url'])}" for p in products]
        choice = st.selectbox("Ürün", range(len(products)), format_func=lambda i: names[i])
        new_target = st.number_input("Yeni hedef fiyat", min_value=0.0, value=float(products[choice]["target_price"]), step=10.0)
        if st.button("Hedefi güncelle"):
            raw = json.loads(main.URLS_PATH.read_text(encoding="utf-8"))
            raw[choice]["target_price"] = new_target
            main.URLS_PATH.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
            st.success("Hedef fiyat güncellendi.")
            st.rerun()

# ---------- Raporlar ----------
with tab_reports:
    reports = sorted(reporter.REPORTS_DIR.glob("rapor_*.html"), reverse=True)
    if not reports:
        st.info("Henüz rapor yok. Bir ürün hedef fiyata ulaşınca otomatik oluşur.")
    else:
        selected = st.selectbox(
            "Rapor seçin", reports,
            format_func=lambda p: datetime.strptime(p.stem[6:], "%Y%m%d_%H%M%S").strftime("%d.%m.%Y %H:%M:%S"),
        )
        content = selected.read_text(encoding="utf-8")
        st.download_button("⬇️ HTML olarak indir", content, file_name=selected.name, mime="text/html")
        if hasattr(st, "iframe"):
            st.iframe(selected, height=800)
        else:  # eski Streamlit sürümleri için
            from streamlit.components.v1 import html as render_html

            render_html(content, height=800, scrolling=True)
