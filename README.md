# Calendario de Entrenamiento en Streamlit

App de entrenamiento de 6 meses con:
- calendario mensual compacto
- detalle del día separado para no quitar espacio al calendario
- guardado local persistente con SQLite
- registro por ejercicio: hecho, series, reps, peso usado y nota
- notas del día
- exportación e importación de respaldo JSON
- descarga del calendario completo en CSV

## Cómo correr localmente

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Archivos de persistencia

La app crea automáticamente:
- `workout_progress.db` → base de datos local con tu avance
- `workout_progress_backup.json` → respaldo exportable cuando uses el botón correspondiente

## Deploy en Streamlit Community Cloud

1. Sube estos archivos a GitHub.
2. En Streamlit Cloud apunta a `app.py`.
3. Cada despliegue mantiene datos mientras el contenedor siga vivo, pero para no depender de eso usa el respaldo JSON de forma periódica.

## Ajustes rápidos

En `app.py`, modifica:
- `START_DATE`
- `END_DATE`
- `WEEK_TEMPLATE`
- `PHASES`

Así puedes adaptar la rutina sin rehacer la lógica de seguimiento.
