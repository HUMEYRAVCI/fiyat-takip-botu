"""Streamlit panosu: gerçek kitap fiyatlarını, kategorileri, grafikleri ve raporları gösterir.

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
    "Edebiyat",
    "Çocuk Kitapları",
    "Sınav",
    "Kişisel Gelişim",
    "Bilgisayar",
    "Kültür",
    "Tarih",
    "Felsefe-Düşünce",
    "Psikoloji",
    "Ders Kitapları",
    "Siyaset",
    "Genel",
]

st.set_page_config(page_title="Kitap Fiyat Takip Botu", page_icon="📚", layout="wide")
st.title("📚 Akıllı Kitap Fiyat ve Stok Takip Botu")

# ---------- Kenar çubuğu ----------
st.sidebar.header("⚙️ Canlı Tarama")
if st.sidebar.button("🔄 Gerçek siteleri şimdi tara", width="stretch"):
    log = io.StringIO()
    with st.spinner("Kitapyurdu kategorileri taranıyor (~20 sn)..."), contextlib.redirect_stdout(log):
        try:
            main.run()
        except Exception as err:
            print(f"[HATA] {err}")
    st.session_state["last_log"] = log.getvalue()
    st.rerun()

# ---------- Gerçek Veri ----------
try:
    specs = main.load_products()
except (ValueError, FileNotFoundError) as err:
    st.error(f"urls.json okunamadı: {err}")
    st.stop()

history = processor.load_history(processor.HISTORY_PATH)
tracked = processor.tracked_products(history, specs)
analysis = processor.analyze(history, tracked)

available_categories = sorted(
    {s.get("category", "Genel") for s in specs}
    | (set(analysis["category"].dropna().unique()) if not analysis.empty and "category" in analysis else set())
)

st.sidebar.header("🔎 Filtreler")
selected_category = st.sidebar.selectbox("Kategori", ["Tümü"] + available_categories)
name_filter = st.sidebar.text_input("Kitap adı ara")
max_price = st.sidebar.number_input("En yüksek fiyat (0 = sınırsız)", min_value=0.0, value=0.0, step=10.0)
only_in_stock = st.sidebar.checkbox("Sadece stokta olanlar")
only_dropped = st.sidebar.checkbox("Sadece fiyatı düşenler")

if "last_log" in st.session_state:
    with st.expander("Son tarama çıktısı", expanded=False):
        st.code(st.session_state["last_log"] or "(çıktı yok)")

tab_products, tab_add, tab_reports = st.tabs(["📊 Kitaplar", "➕ Özel Kitap Ekle", "📄 Raporlar"])

# ---------- Kitaplar ----------
with tab_products:
    if analysis.empty:
        st.info("Henüz gerçek tarama verisi yok. Soldaki **🔄 Gerçek siteleri şimdi tara** düğmesine basın.")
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
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Takip edilen gerçek kitap", len(analysis))
        c2.metric("Kategori sayısı", analysis["category"].nunique())
        c3.metric("Fiyatı düşen / Fırsat", drop_count)
        c4.metric("Son tarama", f"{last_scan:%d.%m.%Y %H:%M}")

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
                "Link": view["url"],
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
                "Link": st.column_config.LinkColumn("Mağaza Linki", display_text="Siteye Git ↗"),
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

        st.subheader("📈 Kitap Fiyat Geçmişi")
        if not view.empty:
            view_reset = view.reset_index(drop=True)
            labels = [
                f"[{r['category']}] {r['name']} — {r['current_price']:.2f} TL"
                for _, r in view_reset.iterrows()
            ]
            chosen_idx = st.selectbox("Grafiğini incelemek istediğiniz kitabı seçin", range(len(labels)), format_func=lambda i: labels[i])
            chosen = view_reset.iloc[chosen_idx]
            h = history[history["url"] == chosen["url"]]
            if not h.empty:
                png = base64.b64decode(reporter.make_price_chart(h, f"{chosen['name']} ({chosen['category']})", chosen["target_price"]))
                st.image(png)

# ---------- Özel kitap ekle ----------
with tab_add:
    st.subheader("Özel tekil kitap ekle")
    with st.form("add_product", clear_on_submit=True):
        name = st.text_input("Kitap adı")
        category = st.selectbox("Kategori", BOOK_CATEGORIES)
        url = st.text_input("Kitap sayfası adresi (https://...)")
        price_sel = st.text_input(
            "Fiyat CSS seçicisi",
            value="span.ky-product-sell-price",
            help="Kitapyurdu için 'span.ky-product-sell-price', JSON-LD destekleyen diğer siteler için 'auto' yazabilirsiniz.",
        )
        name_sel = st.text_input("Kitap adı CSS seçicisi (isteğe bağlı)", placeholder="h1.pr_header__heading")
        target = st.number_input(
            "İsteğe bağlı hedef fiyat (0 = mevcut fiyatından düşünce otomatik haber ver)",
            min_value=0.0,
            value=0.0,
            step=10.0,
        )
        group = st.text_input("Mağaza karşılaştırma grubu (isteğe bağlı)")
        submitted = st.form_submit_button("Kitabı ekle")

    if submitted:
        if not url.startswith("http") or not price_sel.strip():
            st.error("Geçerli bir adres (http ile başlamalı) ve fiyat seçicisi gerekli.")
        elif any(p["url"] == url.strip() for p in specs):
            st.warning("Bu kitap adresi zaten takip ediliyor.")
        else:
            entry = {
                "name": name.strip() or url.strip(),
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
            st.success("Kitap eklendi. Sonraki canlı taramada takibe alınacak.")

    manual_items = [(i, p) for i, p in enumerate(specs) if p.get("type") != "listing"]
    if manual_items:
        st.subheader("Tekil kitabı düzenle")
        choice_idx = st.selectbox(
            "Kitap seçin",
            range(len(manual_items)),
            format_func=lambda k: f"[{manual_items[k][1].get('category', 'Genel')}] {manual_items[k][1].get('name', manual_items[k][1]['url'])}",
        )
        orig_index, item = manual_items[choice_idx]
        current_cat = item.get("category", "Genel")
        cat_options = BOOK_CATEGORIES if current_cat in BOOK_CATEGORIES else [current_cat] + BOOK_CATEGORIES
        new_cat = st.selectbox("Kategori", cat_options, index=cat_options.index(current_cat), key="edit_cat")
        current_target = float(item["target_price"]) if item.get("target_price") is not None else 0.0
        new_target = st.number_input(
            "İsteğe bağlı hedef fiyat (0 = otomatik fiyat düşüşü takibi)",
            min_value=0.0,
            value=current_target,
            step=10.0,
            key="edit_target",
        )
        if st.button("Değişiklikleri kaydet"):
            raw = json.loads(main.URLS_PATH.read_text(encoding="utf-8"))
            raw[orig_index]["category"] = new_cat
            if new_target > 0:
                raw[orig_index]["target_price"] = new_target
            else:
                raw[orig_index].pop("target_price", None)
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
        else:
            from streamlit.components.v1 import html as render_html

            render_html(content, height=800, scrolling=True)
