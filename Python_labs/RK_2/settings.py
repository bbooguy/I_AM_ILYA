import streamlit as st

from data import DIMENSIONS, YEARS, load_data


def defaults():
    return {
        "range": (YEARS[0], YEARS[-1]),
        "years": [], "cvss": 0.0, "available": False, "exploited": False,
        **{field: [] for field in DIMENSIONS},
    }


def active_filters():
    return st.session_state.get("filters", defaults())


def selected_years(filters):
    start, end = filters["range"]
    return tuple(year for year in (filters["years"] or YEARS) if start <= year <= end)


def reset_filters():
    st.session_state.filters = defaults()
    for field in defaults():
        st.session_state.pop(f"draft_{field}", None)


def settings_page():
    st.title("Настройки анализа")
    active = active_filters()
    st.button("Сбросить к значениям по умолчанию", on_click=reset_filters)
    catalog = load_data(YEARS)
    with st.form("analysis_settings"):
        year_range = st.slider("Диапазон лет", YEARS[0], YEARS[-1], active["range"], key="draft_range")
        years = st.multiselect("Конкретные годы внутри диапазона", YEARS, active["years"], key="draft_years")
        updated = {"range": year_range, "years": years}
        for field, label in DIMENSIONS.items():
            options = sorted(set(catalog[field].dropna()) - {""} | set(active[field]))
            updated[field] = st.multiselect(label, options, active[field], key=f"draft_{field}")
        updated["cvss"] = st.slider("Минимальный CVSS", 0.0, 10.0, active["cvss"], 0.1, key="draft_cvss")
        updated["available"] = st.checkbox("Только записи с доступным эксплойтом", active["available"], key="draft_available")
        updated["exploited"] = st.checkbox("Только статус Exploited", active["exploited"], key="draft_exploited")
        submitted = st.form_submit_button("Сохранить настройки", type="primary")
    if submitted:
        if not selected_years(updated):
            st.error("Выберите хотя бы один год внутри диапазона.")
        else:
            st.session_state.filters = updated
            st.success("Настройки сохранены.")
