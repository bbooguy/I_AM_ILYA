from pathlib import Path

import pandas as pd
import streamlit as st

YEARS = tuple(range(2014, 2027))
DATA_DIR = Path(__file__).with_name("cve_datasets")
FIELDS = (
    "cve_id date attack_type vendor product cvss_score severity attack_vector "
    "access_complexity privileges_required user_interaction confidentiality_impact "
    "integrity_impact availability_impact attacker_country target_sector "
    "affected_hosts status exploit_available"
).split()
DIMENSIONS = {
    "attack_type": "Тип атаки",
    "severity": "Критичность",
    "attack_vector": "Вектор атаки",
    "target_sector": "Отрасль-цель",
    "attacker_country": "Страна атакующего",
}


@st.cache_data(show_spinner=False)
def read_year(path, year, file_signature):
    frame = pd.read_csv(path, keep_default_na=False)
    missing = set(FIELDS) - set(frame.columns)
    if missing:
        raise ValueError(f"нет столбцов: {', '.join(sorted(missing))}")
    frame = frame[FIELDS].copy()
    dates = pd.to_datetime(frame.date, format="%Y-%m-%d", errors="coerce")
    scores = pd.to_numeric(frame.cvss_score, errors="coerce")
    hosts = pd.to_numeric(frame.affected_hosts, errors="coerce")
    valid = (
        dates.dt.year.eq(year) & scores.between(0, 10)
        & hosts.ge(0) & hosts.mod(1).eq(0)
        & frame.cve_id.astype(str).str.fullmatch(rf"CVE-{year}-\d{{4,}}")
    )
    frame = frame.assign(date=dates, cvss_score=scores, affected_hosts=hosts)
    clean = frame.loc[valid].drop_duplicates("cve_id")
    return clean, len(frame) - len(clean)


def load_data(years):
    frames = []
    for year in years:
        path = DATA_DIR / f"cyberattacks_cve_{year}.csv"
        try:
            stat = path.stat()
            frame, skipped = read_year(str(path), year, (stat.st_mtime_ns, stat.st_size))
        except FileNotFoundError:
            st.warning(f"{year}: файл {path.name} отсутствует.")
            continue
        except (OSError, ValueError) as exc:
            st.warning(f"{year}: не удалось прочитать CSV ({exc}).")
            continue
        if skipped:
            st.warning(f"{year}: пропущено строк с ошибками или повторным CVE: {skipped}.")
        frames.append(frame)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=FIELDS)


def filter_data(frame, filters):
    mask = frame.cvss_score.ge(filters["cvss"])
    for field in DIMENSIONS:
        if filters[field]:
            mask &= frame[field].isin(filters[field])
    if filters["available"]:
        mask &= frame.exploit_available.eq("Yes")
    if filters["exploited"]:
        mask &= frame.status.eq("Exploited")
    return frame.loc[mask]
