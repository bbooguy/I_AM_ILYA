import altair as alt
import pandas as pd
import streamlit as st

from data import DIMENSIONS, filter_data, load_data
from settings import active_filters, selected_years


def chart_counts(frame, field, label, limit=None):
    counts = frame[field].value_counts().head(limit).rename_axis(field).reset_index(name="count")
    return alt.Chart(counts).mark_bar().encode(
        x=alt.X("count:Q", title="Записи"),
        y=alt.Y(f"{field}:N", sort="-x", title=label),
        tooltip=[alt.Tooltip(f"{field}:N", title=label), alt.Tooltip("count:Q", title="Записи")],
    )


def show_charts(frame, years):
    dynamics, attacks, rankings, sectors = st.tabs(["Динамика", "Типы атак", "Топ-10", "Отрасли"])
    with dynamics:
        monthly = st.radio("Группировка", ["По годам", "По месяцам"], horizontal=True) == "По месяцам"
        frequency = "M" if monthly else "Y"
        periods = frame.date.dt.to_period(frequency).value_counts()
        index = pd.period_range(f"{min(years)}-01", f"{max(years)}-12", freq=frequency)
        trend = periods.reindex(index, fill_value=0).rename_axis("period").reset_index(name="count")
        trend = trend.loc[trend.period.dt.year.isin(years)].copy()
        trend["period"] = trend.period.astype(str)
        st.altair_chart(alt.Chart(trend).mark_line(point=True).encode(
            x=alt.X("period:O", title="Период", axis=alt.Axis(labelOverlap="greedy")),
            y=alt.Y("count:Q", title="Записи"),
            tooltip=["period:O", "count:Q"],
        ))
    with attacks:
        st.altair_chart(chart_counts(frame, "attack_type", "Тип атаки"))
    with rankings:
        entity = st.radio("Рейтинг", ["Вендоры", "Продукты"], horizontal=True)
        field = "vendor" if entity == "Вендоры" else "product"
        st.altair_chart(chart_counts(frame, field, entity, 10))
    with sectors:
        matrix = frame.groupby(["attack_type", "target_sector"]).size().reset_index(name="count")
        st.altair_chart(alt.Chart(matrix).mark_rect().encode(
            x=alt.X("target_sector:N", title="Отрасль"),
            y=alt.Y("attack_type:N", title="Тип атаки"),
            color=alt.Color("count:Q", title="Записи"),
            tooltip=["attack_type:N", "target_sector:N", "count:Q"],
        ))


def dashboard():
    st.title("Аналитика CVE")
    filters = active_filters()
    years = selected_years(filters)
    with st.expander("Активные фильтры"):
        st.write(f"Годы: {', '.join(map(str, years))} · CVSS от {filters['cvss']:.1f}")
        for field, label in DIMENSIONS.items():
            st.write(f"{label}: {', '.join(filters[field]) or 'Все'}")
        st.write(f"Доступный эксплойт: {'Только Yes' if filters['available'] else 'Все'}")
        st.write(f"Статус: {'Только Exploited' if filters['exploited'] else 'Все'}")
    frame = filter_data(load_data(years), filters)
    metrics = st.columns(4)
    metrics[0].metric("Записи CVE", len(frame))
    metrics[1].metric("Средний CVSS", f"{frame.cvss_score.mean():.2f}" if len(frame) else "—")
    metrics[2].metric("Critical", int(frame.severity.eq("Critical").sum()))
    metrics[3].metric("Затронуто узлов", int(frame.affected_hosts.sum()))
    if frame.empty:
        st.info("По этим настройкам нет данных.")
        return
    show_charts(frame, years)
    search, export = st.columns([3, 1], vertical_alignment="bottom")
    query = search.text_input("Поиск по CVE, вендору или продукту").strip()
    export.download_button(
        "Скачать CSV",
        frame.to_csv(index=False).encode("utf-8-sig"),
        file_name="cve_filtered.csv",
        mime="text/csv",
        help="Выгружает все записи по сохранённым фильтрам.",
    )
    visible = frame
    if query:
        match = pd.Series(False, index=frame.index)
        for field in ("cve_id", "vendor", "product"):
            match |= frame[field].astype(str).str.contains(query, case=False, regex=False)
        visible = frame.loc[match]
    st.dataframe(visible, hide_index=True)
    if visible.empty:
        st.info("Поиск не дал результатов.")
