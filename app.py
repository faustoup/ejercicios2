import calendar
import json
import os
import sqlite3
from collections import defaultdict
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

# -----------------------------
# App config
# -----------------------------
st.set_page_config(
    page_title="Calendario de Entrenamiento",
    page_icon="🏋️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

START_DATE = date(2026, 3, 16)
END_DATE = START_DATE + timedelta(days=183)  # ~6 meses
DB_PATH = "workout_progress.db"
BACKUP_JSON = "workout_progress_backup.json"

WEEK_TEMPLATE = {
    0: {
        "name": "Día 1 · Pierna y core",
        "focus": "Fuerza base",
        "exercises": [
            "Goblet squat",
            "Peso muerto rumano con mancuernas",
            "Split squat búlgaro",
            "Hip thrust en banco",
            "Farmer carry",
            "Plancha / hollow hold",
        ],
    },
    1: {
        "name": "Día 2 · Empuje superior",
        "focus": "Pecho, hombro, tríceps",
        "exercises": [
            "Press inclinado con mancuernas",
            "Press plano con mancuernas",
            "Press arriba de la cabeza",
            "Elevaciones laterales",
            "Fondos entre bancos o tríceps",
            "Dead bug / core",
        ],
    },
    2: {
        "name": "Día 3 · Jalón superior",
        "focus": "Espalda y bíceps",
        "exercises": [
            "Remo con mancuerna a una mano",
            "Remo pecho apoyado en banco",
            "Pullover con mancuerna",
            "Curl martillo",
            "Curl inclinado",
            "Carry unilateral",
        ],
    },
    3: {
        "name": "Día 4 · Full body",
        "focus": "Fuerza + acondicionamiento",
        "exercises": [
            "Peso muerto kettlebell",
            "Push press",
            "Step-up con mancuernas",
            "Renegade row",
            "Swing con kettlebell",
            "Ab wheel / crunch controlado",
        ],
    },
    4: {
        "name": "Día 5 · Opcional / movilidad",
        "focus": "Recuperación o volumen ligero",
        "exercises": [
            "Caminata ligera o bici",
            "Movilidad de cadera y hombro",
            "Turkish get-up parcial",
            "Face pulls con banda (si cuentas con banda)",
            "Trabajo correctivo de core",
        ],
    },
    5: {
        "name": "Sábado · Recuperación",
        "focus": "Movilidad / descanso activo",
        "exercises": ["Caminata", "Estiramientos", "Respiración / movilidad"],
    },
    6: {
        "name": "Domingo · Descanso",
        "focus": "Descanso total",
        "exercises": ["Descanso"],
    },
}

PHASES = [
    (1, 4, "Base técnica", "RPE 6-7 · deja 3-4 repeticiones en reserva"),
    (5, 8, "Acumulación", "RPE 7 · sube reps o carga de forma conservadora"),
    (9, 12, "Intensificación", "RPE 7.5-8 · prioriza técnica sólida"),
    (13, 16, "Deload y ajuste", "Reduce volumen 20-30% si sientes fatiga"),
    (17, 20, "Fuerza", "Series principales más pesadas"),
    (21, 24, "Consolidación", "Sostén cargas y evita fallar repeticiones"),
    (25, 27, "Cierre", "Evalúa progreso y reinicia ciclo"),
]


# -----------------------------
# Persistence
# -----------------------------
def get_conn():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS day_logs (
            log_date TEXT PRIMARY KEY,
            completed INTEGER DEFAULT 0,
            daily_note TEXT DEFAULT '',
            updated_at TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS exercise_logs (
            log_date TEXT,
            exercise_name TEXT,
            completed INTEGER DEFAULT 0,
            sets TEXT DEFAULT '',
            reps TEXT DEFAULT '',
            weight TEXT DEFAULT '',
            note TEXT DEFAULT '',
            updated_at TEXT,
            PRIMARY KEY (log_date, exercise_name)
        )
        """
    )
    conn.commit()
    return conn


def save_day_log(conn, log_date: str, completed: int, daily_note: str):
    conn.execute(
        """
        INSERT INTO day_logs (log_date, completed, daily_note, updated_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(log_date) DO UPDATE SET
            completed=excluded.completed,
            daily_note=excluded.daily_note,
            updated_at=excluded.updated_at
        """,
        (log_date, completed, daily_note, datetime.now().isoformat()),
    )
    conn.commit()



def save_exercise_log(conn, log_date: str, exercise_name: str, completed: int, sets: str, reps: str, weight: str, note: str):
    conn.execute(
        """
        INSERT INTO exercise_logs (log_date, exercise_name, completed, sets, reps, weight, note, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(log_date, exercise_name) DO UPDATE SET
            completed=excluded.completed,
            sets=excluded.sets,
            reps=excluded.reps,
            weight=excluded.weight,
            note=excluded.note,
            updated_at=excluded.updated_at
        """,
        (log_date, exercise_name, completed, sets, reps, weight, note, datetime.now().isoformat()),
    )
    conn.commit()



def load_day_log(conn, log_date: str):
    cur = conn.execute("SELECT completed, daily_note FROM day_logs WHERE log_date = ?", (log_date,))
    row = cur.fetchone()
    return {"completed": row[0], "daily_note": row[1]} if row else {"completed": 0, "daily_note": ""}



def load_exercise_logs(conn, log_date: str):
    cur = conn.execute(
        "SELECT exercise_name, completed, sets, reps, weight, note FROM exercise_logs WHERE log_date = ?",
        (log_date,),
    )
    data = {}
    for row in cur.fetchall():
        data[row[0]] = {
            "completed": row[1],
            "sets": row[2],
            "reps": row[3],
            "weight": row[4],
            "note": row[5],
        }
    return data



def export_backup(conn):
    day_rows = conn.execute("SELECT log_date, completed, daily_note, updated_at FROM day_logs").fetchall()
    ex_rows = conn.execute(
        "SELECT log_date, exercise_name, completed, sets, reps, weight, note, updated_at FROM exercise_logs"
    ).fetchall()
    payload = {
        "day_logs": [
            {"log_date": r[0], "completed": r[1], "daily_note": r[2], "updated_at": r[3]}
            for r in day_rows
        ],
        "exercise_logs": [
            {
                "log_date": r[0],
                "exercise_name": r[1],
                "completed": r[2],
                "sets": r[3],
                "reps": r[4],
                "weight": r[5],
                "note": r[6],
                "updated_at": r[7],
            }
            for r in ex_rows
        ],
    }
    with open(BACKUP_JSON, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)



def import_backup(conn, uploaded_file):
    payload = json.load(uploaded_file)
    for row in payload.get("day_logs", []):
        save_day_log(conn, row["log_date"], int(row.get("completed", 0)), row.get("daily_note", ""))
    for row in payload.get("exercise_logs", []):
        save_exercise_log(
            conn,
            row["log_date"],
            row["exercise_name"],
            int(row.get("completed", 0)),
            str(row.get("sets", "")),
            str(row.get("reps", "")),
            str(row.get("weight", "")),
            row.get("note", ""),
        )


# -----------------------------
# Schedule generation
# -----------------------------
def week_number(d: date) -> int:
    return ((d - START_DATE).days // 7) + 1



def get_phase(week_no: int):
    for start, end, name, guide in PHASES:
        if start <= week_no <= end:
            return name, guide
    return PHASES[-1][2], PHASES[-1][3]



def plan_for_date(d: date):
    idx = d.weekday()
    wk = week_number(d)
    phase, guide = get_phase(wk)
    template = WEEK_TEMPLATE[idx]
    return {
        "date": d.isoformat(),
        "week": wk,
        "phase": phase,
        "guide": guide,
        "name": template["name"],
        "focus": template["focus"],
        "exercises": template["exercises"],
    }



def build_schedule():
    rows = []
    d = START_DATE
    while d <= END_DATE:
        rows.append(plan_for_date(d))
        d += timedelta(days=1)
    return pd.DataFrame(rows)


SCHEDULE_DF = build_schedule()


# -----------------------------
# Helpers
# -----------------------------
def fetch_month_slice(df: pd.DataFrame, year: int, month: int):
    subset = df.copy()
    subset["date"] = pd.to_datetime(subset["date"])
    subset = subset[(subset["date"].dt.year == year) & (subset["date"].dt.month == month)]
    return subset



def month_completion(conn, dates_in_month):
    if not dates_in_month:
        return {}
    placeholders = ",".join(["?"] * len(dates_in_month))
    cur = conn.execute(
        f"SELECT log_date, completed FROM day_logs WHERE log_date IN ({placeholders})",
        dates_in_month,
    )
    return {r[0]: r[1] for r in cur.fetchall()}



def render_calendar(conn, year: int, month: int):
    month_df = fetch_month_slice(SCHEDULE_DF, year, month)
    cal = calendar.Calendar(firstweekday=0)
    month_days = list(cal.monthdatescalendar(year, month))
    date_status = month_completion(conn, [d.date().isoformat() for d in month_df[["date"]].itertuples(index=False)])

    day_names = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
    header_cols = st.columns(7)
    for col, name in zip(header_cols, day_names):
        col.markdown(f"**{name}**")

    for week in month_days:
        cols = st.columns(7)
        for col, d in zip(cols, week):
            in_month = d.month == month
            iso = d.isoformat()
            planned = iso in set(month_df["date"].dt.date.astype(str).tolist())
            done = date_status.get(iso, 0)

            if not in_month:
                col.markdown("<div style='height:84px; opacity:0.15; border:1px solid #ddd; border-radius:8px;'></div>", unsafe_allow_html=True)
                continue

            badge = "✅" if done else ("🏋️" if planned else "—")
            label = f"{d.day} {badge}"
            if col.button(label, key=f"day_{iso}", use_container_width=True):
                st.session_state["selected_date"] = iso

            if planned:
                day_row = month_df[month_df["date"].dt.date.astype(str) == iso].iloc[0]
                col.caption(day_row["name"].replace("Día ", ""))
            else:
                col.caption("Sin plan")



def kpis(conn):
    total_days = len(SCHEDULE_DF)
    cur = conn.execute("SELECT COUNT(*) FROM day_logs WHERE completed = 1")
    completed_days = cur.fetchone()[0]
    adherence = (completed_days / total_days) * 100 if total_days else 0

    cur = conn.execute("SELECT COUNT(*) FROM exercise_logs WHERE completed = 1")
    completed_exercises = cur.fetchone()[0]

    return total_days, completed_days, adherence, completed_exercises


# -----------------------------
# UI
# -----------------------------
conn = get_conn()

if "selected_date" not in st.session_state:
    st.session_state["selected_date"] = START_DATE.isoformat()

st.title("Calendario de entrenamiento 6 meses")
st.caption("Vista compacta con guardado de progreso, peso utilizado y notas del día.")

with st.sidebar:
    st.subheader("Controles")
    month_options = sorted({(pd.to_datetime(d).year, pd.to_datetime(d).month) for d in SCHEDULE_DF["date"]})
    month_labels = [f"{calendar.month_name[m]} {y}" for y, m in month_options]

    current_idx = 0
    selected_iso = st.session_state["selected_date"]
    sel_dt = datetime.fromisoformat(selected_iso)
    for i, (y, m) in enumerate(month_options):
        if y == sel_dt.year and m == sel_dt.month:
            current_idx = i
            break
    picked_label = st.selectbox("Mes", month_labels, index=current_idx)
    picked_year, picked_month = month_options[month_labels.index(picked_label)]

    if st.button("Ir a hoy / inicio", use_container_width=True):
        st.session_state["selected_date"] = START_DATE.isoformat()
        st.rerun()

    st.markdown("---")
    total_days, completed_days, adherence, completed_exercises = kpis(conn)
    st.metric("Días completados", completed_days)
    st.metric("Adherencia", f"{adherence:.1f}%")
    st.metric("Ejercicios marcados", completed_exercises)

    st.markdown("---")
    st.subheader("Respaldo")
    if st.button("Exportar avance", use_container_width=True):
        export_backup(conn)
    if os.path.exists(BACKUP_JSON):
        with open(BACKUP_JSON, "rb") as f:
            st.download_button("Descargar JSON", f, file_name=BACKUP_JSON, mime="application/json", use_container_width=True)

    uploaded = st.file_uploader("Importar respaldo JSON", type=["json"])
    if uploaded is not None and st.button("Cargar respaldo", use_container_width=True):
        import_backup(conn, uploaded)
        st.success("Respaldo cargado.")
        st.rerun()

calendar_col, detail_col = st.columns([2.15, 1], gap="large")

with calendar_col:
    st.subheader(f"{calendar.month_name[picked_month]} {picked_year}")
    render_calendar(conn, picked_year, picked_month)

selected_date = st.session_state["selected_date"]
selected_plan = plan_for_date(datetime.fromisoformat(selected_date).date())
day_log = load_day_log(conn, selected_date)
exercise_log_map = load_exercise_logs(conn, selected_date)

with detail_col:
    st.subheader("Detalle del día")
    st.markdown(f"**Fecha:** {selected_date}")
    st.markdown(f"**Semana:** {selected_plan['week']} · **Fase:** {selected_plan['phase']}")
    st.markdown(f"**Sesión:** {selected_plan['name']}")
    st.caption(selected_plan["focus"])
    st.info(selected_plan["guide"])

    completed_day = st.checkbox("Marcar día como realizado", value=bool(day_log["completed"]), key=f"day_done_{selected_date}")
    daily_note = st.text_area(
        "Notas del día",
        value=day_log["daily_note"],
        height=110,
        placeholder="Energía, sueño, molestias, observaciones, etc.",
        key=f"day_note_{selected_date}",
    )

    if st.button("Guardar día", use_container_width=True):
        save_day_log(conn, selected_date, int(completed_day), daily_note)
        st.success("Avance del día guardado.")
        st.rerun()

st.markdown("---")
st.subheader(f"Ejercicios · {selected_plan['name']}")

for i, ex in enumerate(selected_plan["exercises"]):
    saved = exercise_log_map.get(ex, {"completed": 0, "sets": "", "reps": "", "weight": "", "note": ""})
    with st.expander(ex, expanded=i < 2):
        c1, c2, c3, c4 = st.columns([0.8, 1, 1, 1])
        done = c1.checkbox("Hecho", value=bool(saved["completed"]), key=f"done_{selected_date}_{i}")
        sets = c2.text_input("Series", value=saved["sets"], key=f"sets_{selected_date}_{i}")
        reps = c3.text_input("Reps", value=saved["reps"], key=f"reps_{selected_date}_{i}")
        weight = c4.text_input("Peso usado", value=saved["weight"], key=f"weight_{selected_date}_{i}", placeholder="Ej. 16 kg")
        note = st.text_area("Nota del ejercicio", value=saved["note"], height=80, key=f"exnote_{selected_date}_{i}")
        if st.button("Guardar ejercicio", key=f"save_ex_{selected_date}_{i}"):
            save_exercise_log(conn, selected_date, ex, int(done), sets, reps, weight, note)
            st.success(f"Guardado: {ex}")
            st.rerun()

with st.expander("Ver calendario completo en tabla"):
    export_df = SCHEDULE_DF.copy()
    export_df.columns = ["fecha", "semana", "fase", "guía", "sesión", "enfoque", "ejercicios"]
    st.dataframe(export_df, use_container_width=True, height=420)
    csv_data = export_df.to_csv(index=False).encode("utf-8-sig")
    st.download_button("Descargar calendario CSV", csv_data, file_name="calendario_entrenamiento.csv", mime="text/csv")
