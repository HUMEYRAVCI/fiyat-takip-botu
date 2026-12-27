"""Streamlit panosu: kitap fiyatlarını, kategorileri, grafikleri ve raporları tarayıcıda gösterir.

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

BOOK_CATEGORIES = [
    "Dünya Klasikleri",
    "Türk Edebiyatı",
    "Modern Klasikler",
    "Distopya",
    "Bilim & Felsefe",
    "Kişisel Gelişim",
    "Genel",
]

st.set_page_config(page_title="Kitap Fiyat Takip Botu", page_icon="📚", layout="wide")
st.title("📚 Akıllı Kitap Fiyat ve Stok Takip Botu")

# ---------- Kenar çubuğu ----------
st.sidebar.header("⚙️ Ayarlar")
demo = st.sidebar.radio("Veri kaynağı", ["Gerçek veri", "Demo (sahte) veri"]) == "Demo (sahte) veri"
history_path = main.DEMO_HISTORY if demo else processor.HISTORY_PATH

if st.sidebar.button("🔄 Şimdi tara", width="stretch"):
    log = io.StringIO()
    with st.spinner("Kitap fiyatları taranıyor..."), contextlib.redirect_stdout(log):
        try:
            main.run(demo=demo)
        except Exception as err:  # arayüz çökmesin
            print(f"[HATA] {err}")
    st.session_state["last_log"] = log.getvalue()
    st.rerun()

# ---------- Veri ----------
try:
    products = main.load_products()
except (ValueError, FileNotFoundError) as err:
    st.error(f"urls.json okunamadı: {err}")
    st.stop()

history = processor.load_history(history_path)
analysis = processor.analyze(history, products)

available_categories = sorted(
    {p.get("category", "Genel") for p in products}
    | (set(analysis["category"].dropna().unique()) if not analysis.empty and "category" in analysis else set())
)

st.sidebar.header("🔎 Filtreler")
selected_category = st.sidebar.selectbox("Kategori", ["Tümü"] + available_categories)
name_filter = st.sidebar.text_input("Kitap adı içeriyor")
max_price = st.sidebar.number_input("En yüksek fiyat (0 = sınırsız)", min_value=0.0, value=0.0, step=10.0)
only_in_stock = st.sidebar.checkbox("Sadece stokta olanlar")
only_dropped = st.sidebar.checkbox("Sadece fiyatı düşenler")

if "last_log" in st.session_state:
    with st.expander("Son tarama çıktısı", expanded=False):
        st.code(st.session_state["last_log"] or "(çıktı yok)")

tab_products, tab_add, tab_reports = st.tabs(["📊 Kitaplar", "➕ Kitap Ekle / Düzenle", "📄 Raporlar"])

# ---------- Kitaplar ----------
with tab_products:
    if analysis.empty:
        st.info("Henüz veri yok. Soldaki **🔄 Şimdi tara** düğmesine basın.")
    else:
        view = analysis.copy()
        if selected_category != "Tümü":
            view = view[view["category"] == selected_category]
        if name_filter:
            view = view[view["name"].str.contains(name_filter, case=False, na=False)]
        if max_price > 0:
            view = view[view["current_price"] <= max_price]
        if only_in_stock:
            view = view[view["in_stock"]]
        if only_dropped:
            view = view[view["dropped"] | processor.alert_mask(view)]

        last_scan = history["timestamp"].max()
        drop_count = int((analysis["dropped"] | processor.alert_mask(analysis)).sum())
        c1, c2, c3 = st.columns(3)
        c1.metric("Takip edilen kitap", len(analysis))
        c2.metric("Fiyatı düşen / Fırsat", drop_count)
        c3.metric("Son tarama", f"{last_scan:%d.%m.%Y %H:%M}")

        table = pd.DataFrame(
            {
                "Kitap": view["name"],
                "Kategori": view["category"],
                "Mağaza": view["site"],
                "Şu Anki Fiyat": view["current_price"],
                "Önceki Fiyat": view["previous_price"],
                "Değişim %": view["change_pct"],
                "En Düşük": view["lowest_price"],
                "Stok": view["in_stock"].map({True: "Satışta", False: "Tükendi"}),
                "Durum": view.apply(
                    lambda r: "🎯 Hedefe ulaştı" if r["newly_below"]
                    else "📉 Fiyat düştü" if r["dropped"]
                    else "✅ Uygun fiyat" if r["below_target"]
                    else "👀 Takipte",
                    axis=1,
                ),
            }
        )
        st.dataframe(
            table,
            hide_index=True,
            width="stretch",
            column_config={
                "Şu Anki Fiyat": st.column_config.NumberColumn(format="%.2f TL"),
                "Önceki Fiyat": st.column_config.NumberColumn(format="%.2f TL"),
                "Değişim %": st.column_config.NumberColumn(format="%+.1f%%"),
                "En Düşük": st.column_config.NumberColumn(format="%.2f TL"),
            },
        )

        comparison = processor.compare_sites(view)
        if not comparison.empty:
            st.subheader("🏷️ Mağaza karşılaştırması")
            st.dataframe(
                comparison.rename(
                    columns={
                        "group": "Kitap", "cheapest_site": "En ucuz mağaza", "cheapest_price": "En ucuz fiyat",
                        "priciest_site": "Diğer mağaza", "priciest_price": "Diğer fiyat",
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
            png = base64.b64decode(reporter.make_price_chart(h, f"{r['name']} ({r['category']})", r["target_price"]))
            cols[i % 2].image(png, width="stretch")

# ---------- Kitap ekle / düzenle ----------
with tab_add:
    st.subheader("Yeni kitap ekle")
    with st.form("add_product", clear_on_submit=True):
        name = st.text_input("Kitap adı")
        category = st.selectbox("Kategori", BOOK_CATEGORIES)
        url = st.text_input("Kitap sayfası adresi (https://...)")
        price_sel = st.text_input(
            "Fiyat CSS seçicisi",
            value="auto",
            help="Kitapyurdu için 'span.ky-product-sell-price', JSON-LD destekleyen diğer siteler için 'auto' yazabilirsiniz.",
        )
        name_sel = st.text_input("Kitap adı CSS seçicisi (isteğe bağlı)", placeholder="h1.pr_header__heading")
        target = st.number_input(
            "İsteğe bağlı hedef fiyat (0 = mevcut fiyatından düşünce otomatik haber ver)",
            min_value=0.0,
            value=0.0,
            step=10.0,
        )
        group = st.text_input("Mağaza karşılaştırma grubu (isteğe bağlı, aynı kitap için aynı yazın)")
        submitted = st.form_submit_button("Kitabı ekle")

    if submitted:
        if not url.startswith("http") or not price_sel.strip():
            st.error("Geçerli bir adres (http ile başlamalı) ve fiyat seçicisi gerekli.")
        elif any(p["url"] == url for p in products):
            st.warning("Bu kitap adresi zaten takip ediliyor.")
        else:
            entry = {
                "name": name.strip() or url,
                "category": category,
                "url": url.strip(),
                "price_selector": price_sel.strip(),
            }
            if target > 0:
                entry["target_price"] = target
            if name_sel.strip():
                entry["name_selector"] = name_sel.strip()
            if group.strip():
                entry["group"] = group.strip()
            raw = json.loads(main.URLS_PATH.read_text(encoding="utf-8"))
            raw.append(entry)
            main.URLS_PATH.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            st.success("Kitap eklendi. Sonraki taramada takibe alınacak.")

    st.subheader("Mevcut kitabı düzenle")
    if products:
        names = [f"[{p.get('category', 'Genel')}] {p.get('name', p['url'])}" for p in products]
        choice = st.selectbox("Kitap seçin", range(len(products)), format_func=lambda i: names[i])
        current_cat = products[choice].get("category", "Genel")
        cat_options = BOOK_CATEGORIES if current_cat in BOOK_CATEGORIES else [current_cat] + BOOK_CATEGORIES
        new_cat = st.selectbox("Kategori", cat_options, index=cat_options.index(current_cat), key="edit_cat")
        current_target = float(products[choice]["target_price"]) if products[choice].get("target_price") is not None else 0.0
        new_target = st.number_input(
            "İsteğe bağlı hedef fiyat (0 = otomatik fiyat düşüşü takibi)",
            min_value=0.0,
            value=current_target,
            step=10.0,
            key="edit_target",
        )
        if st.button("Değişiklikleri kaydet"):
            raw = json.loads(main.URLS_PATH.read_text(encoding="utf-8"))
            raw[choice]["category"] = new_cat
            if new_target > 0:
                raw[choice]["target_price"] = new_target
            else:
                raw[choice].pop("target_price", None)
            main.URLS_PATH.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            st.success("Kitap bilgileri güncellendi.")
            st.rerun()

# ---------- Raporlar ----------
with tab_reports:
    reports = sorted(reporter.REPORTS_DIR.glob("rapor_*.html"), reverse=True)
    if not reports:
        st.info("Henüz rapor yok. Bir kitabın fiyatı önceki fiyatından düşünce otomatik oluşur.")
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
