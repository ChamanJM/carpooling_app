import streamlit as st
import pandas as pd
import json, os, io
from datetime import date, datetime, timedelta

st.set_page_config(page_title='Carpooling App', layout='wide')
st.title('🚗 Carpooling App — Versión limpia para Streamlit')
st.caption('Programado por @Jhamirley · 2025 (beta)')

DATA_FILE = 'data_streamlit.json'
PAY_PER_TRIP = 5  # € por trayecto, por pasajero que no conduce

def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {'users': {}, 'assignments': {}, 'driver_count': {}}
    return {'users': {}, 'assignments': {}, 'driver_count': {}}

def save_data(d):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(d, f, indent=2, ensure_ascii=False)

data = load_data()
users = data.get('users', {})

# --- SIDEBAR: Selección mes/año ---
st.sidebar.header('Configuración del mes')
year = st.sidebar.number_input('Año', min_value=2024, max_value=2100, value=date.today().year)
month = st.sidebar.number_input('Mes (1-12)', min_value=1, max_value=12, value=date.today().month)

def month_workdays(y, m):
    start = date(y, m, 1)
    if m == 12:
        end = date(y+1, 1, 1)
    else:
        end = date(y, m+1, 1)
    d = start
    days = []
    while d < end:
        if d.weekday() < 5:
            days.append(d.strftime('%Y-%m-%d'))
        d += timedelta(days=1)
    return days

workdays = month_workdays(year, month)

st.header('👤 Registro de usuario (limpio)')
with st.form('form_reg'):
    name = st.text_input('Nombre completo')
    email = st.text_input('Email (opcional)')
    no_drive = st.checkbox('NO DISPONE DE VEHÍCULO / NO CONDUCE (marcar si NUNCA conducirá)')
    submit = st.form_submit_button('Guardar usuario')
if submit:
    if not name:
        st.error('El nombre es obligatorio.')
    else:
        users.setdefault(name, {'email': '', 'can_drive': True, 'schedules': {}})
        users[name]['email'] = email
        # Si está marcado no_drive -> can_drive = False
        users[name]['can_drive'] = (not no_drive)
        data['users'] = users
        save_data(data)
        st.success(f'Usuario {name} guardado. {"(no conduce)" if not users[name]["can_drive"] else ""}')

st.subheader('Usuarios registrados')
if users:
    df = pd.DataFrame.from_dict({u: {'email': info.get('email',''), 'no_conduce': (not info.get('can_drive', True)), 'dias': len(info.get('schedules', {}))} for u, info in users.items()}, orient='index')
    st.dataframe(df, use_container_width=True)
    # opción para eliminar usuario
    sel = st.selectbox('Eliminar usuario (selecciona y pulsa Eliminar)', options=[''] + sorted(list(users.keys())))
    if sel:
        if st.button('Eliminar usuario seleccionado'):
            users.pop(sel, None)
            data['users'] = users
            save_data(data)
            st.success(f'Usuario {sel} eliminado.')
else:
    st.info('No hay usuarios registrados aún.')

st.markdown('---')
st.header('🕒 Registro de horarios (por día)')
if not users:
    st.info('Añade al menos un usuario para configurar horarios.')
else:
    day = st.selectbox('Seleccione día (laboral)', options=workdays)
    user = st.selectbox('Seleccione usuario', options=sorted(list(users.keys())))
    times = [f"{h:02d}:{m:02d}" for h in range(7,21) for m in (0,15,30,45)]
    col1, col2, col3 = st.columns([3,3,2])
    with col1:
        start = st.selectbox('Hora inicio', options=times, index=8)
    with col2:
        end = st.selectbox('Hora fin', options=times, index=32)
    with col3:
        no_viaja = st.checkbox('NO VIAJA (día puntual)')
        no_conduce_day = st.checkbox('NO DISPONE DE VEHÍCULO / NO CONDUCE (día puntual)')
    if no_conduce_day:
        st.info('**Este usuario será pasajero y compensará al conductor con 5€ por trayecto. 10€ día completo.**')
    if st.button('Guardar horario'):
        users.setdefault(user, {'email':'','can_drive':True,'schedules':{}})
        users[user].setdefault('schedules', {})[day] = {
            'start': None if no_viaja else start,
            'end': None if no_viaja else end,
            'no_viaja': bool(no_viaja),
            'no_conduce_day': bool(no_conduce_day)
        }
        data['users'] = users
        save_data(data)
        st.success(f'Horario guardado para {user} en {day}.')

st.markdown('---')
st.header('📅 Previsualizar cuadrante y cálculo compensaciones')
if st.button('Previsualizar cuadrante'):
    assignments = {}
    driver_counts = {u: 0 for u in users.keys()}
    earnings = {}
    for d in workdays:
        active = []
        for u, info in users.items():
            sched = info.get('schedules', {}).get(d)
            if sched and not sched.get('no_viaja'):
                active.append({'name': u, 'start': sched.get('start'), 'end': sched.get('end'), 'no_conduce_day': sched.get('no_conduce_day', False), 'can_drive': info.get('can_drive', True)})
        # IDA: ordenar por start
        sorted_start = sorted([a for a in active if a.get('start')], key=lambda x: (int(x['start'][:2])*60 + int(x['start'][3:]), x['name']))
        groups_ida = [sorted_start[i:i+5] for i in range(0, len(sorted_start), 5)][:2]
        assignments[d] = {'ida': [], 'vuelta': []}
        for g in groups_ida:
            driver = None
            candidates = [p['name'] for p in g if p.get('can_drive', True)]
            if candidates:
                driver = min(candidates, key=lambda x: driver_counts.get(x,0))
                driver_counts[driver] = driver_counts.get(driver,0) + 1
            passengers = [p['name'] for p in g if p['name'] != driver]
            assignments[d]['ida'].append({'driver': driver, 'passengers': passengers, 'departure': g[0]['start'] if g else None})
            payers = 0
            for p in g:
                namep = p['name']
                global_non = not users[namep].get('can_drive', True)
                day_non = p.get('no_conduce_day', False)
                if global_non or day_non:
                    if driver:
                        payers += 1
            if driver:
                earnings[driver] = earnings.get(driver,0) + PAY_PER_TRIP * payers
        # Vuelta: agrupar por end con ventana 60min
        sorted_end = sorted([a for a in active if a.get('end')], key=lambda x: (int(x['end'][:2])*60 + int(x['end'][3:]), x['name']))
        rem = sorted_end.copy()
        vuelta_groups = []
        while rem and len(vuelta_groups) < 2:
            seed = rem[0]
            seed_end = int(seed['end'][:2])*60 + int(seed['end'][3:])
            window = seed_end + 60
            g = []
            j = 0
            while j < len(rem) and len(g) < 5:
                end_j = int(rem[j]['end'][:2])*60 + int(rem[j]['end'][3:])
                if end_j <= window:
                    g.append(rem.pop(j))
                else:
                    j += 1
            vuelta_groups.append(g)
        for g in vuelta_groups:
            driver = None
            candidates = [p['name'] for p in g if p.get('can_drive', True)]
            if candidates:
                driver = min(candidates, key=lambda x: driver_counts.get(x,0))
                driver_counts[driver] = driver_counts.get(driver,0) + 1
            passengers = [p['name'] for p in g if p['name'] != driver]
            assignments[d]['vuelta'].append({'driver': driver, 'passengers': passengers, 'departure': g[0]['end'] if g else None})
            payers = 0
            for p in g:
                namep = p['name']
                global_non = not users[namep].get('can_drive', True)
                day_non = p.get('no_conduce_day', False)
                if global_non or day_non:
                    if driver:
                        payers += 1
            if driver:
                earnings[driver] = earnings.get(driver,0) + PAY_PER_TRIP * payers
    data['assignments'] = assignments
    data['driver_count'] = driver_counts
    save_data(data)
    st.success('Previsualización generada. Revisa abajo el resumen.')
    for d, info in assignments.items():
        st.write('---')
        st.write(d)
        st.write('Ida:')
        for i, v in enumerate(info['ida'], start=1):
            st.write(f"Coche {i} - Conductor: {v['driver']} | Pasajeros: {', '.join(v['passengers']) if v['passengers'] else 'Vacío'} | Hora: {v['departure']}")
        st.write('Vuelta:')
        for i, v in enumerate(info['vuelta'], start=1):
            st.write(f"Coche {i} - Conductor: {v['driver']} | Pasajeros: {', '.join(v['passengers']) if v['passengers'] else 'Vacío'} | Hora: {v['departure']}")
    st.markdown('---')
    st.subheader('Total recibido por conductor (euros)')
    if earnings:
        df = pd.DataFrame(list(earnings.items()), columns=['Conductor','€ recibidos']).sort_values('€ recibidos', ascending=False)
        st.dataframe(df, use_container_width=True)
    else:
        st.write('No hay compensaciones registradas todavía.')

st.markdown('---')
# Descargar excel
if st.button('Descargar Excel de cuadrante'):
    assigns = data.get('assignments', {})
    rows = []
    for d, info in assigns.items():
        for i, v in enumerate(info.get('ida', []), start=1):
            rows.append({'Fecha': d, 'Trayecto': 'Ida', 'Coche': f'Coche {i}', 'Conductor': v.get('driver'), 'Hora': v.get('departure'), 'Pasajeros': ', '.join(v.get('passengers', []))})
        for i, v in enumerate(info.get('vuelta', []), start=1):
            rows.append({'Fecha': d, 'Trayecto': 'Vuelta', 'Coche': f'Coche {i}', 'Conductor': v.get('driver'), 'Hora': v.get('departure'), 'Pasajeros': ', '.join(v.get('passengers', []))})
    df = pd.DataFrame(rows)
    towrite = io.BytesIO()
    with pd.ExcelWriter(towrite, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name='Cuadrante')
    st.download_button('Descargar Excel', towrite.getvalue(), file_name=f'cuadrante_{year}_{month:02d}.xlsx')

st.write('Programado por @Jhamirley · 2025')
