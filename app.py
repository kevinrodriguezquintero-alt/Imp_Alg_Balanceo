from flask import Flask, render_template, request, jsonify
import pandas as pd
import io

app = Flask(__name__)
app.jinja_env.globals['enumerate'] = enumerate


def num_to_label(n):
    result = ''
    while n > 0:
        n, remainder = divmod(n - 1, 26)
        result = chr(65 + remainder) + result
    return result


def get_all_successors(task, successors):
    visited = set()
    stack = list(successors.get(task, []))
    while stack:
        t = stack.pop()
        if t not in visited:
            visited.add(t)
            stack.extend(successors.get(t, []))
    return visited


def rpw_algorithm(times, predecessors, tc):
    tasks = list(times.keys())

    successors = {t: [] for t in tasks}
    for task, preds in predecessors.items():
        for pred in preds:
            if pred in successors:
                successors[pred].append(task)

    rpw = {}
    for task in tasks:
        succ = get_all_successors(task, successors)
        rpw[task] = times[task] + sum(times[s] for s in succ)

    ranked = sorted(tasks, key=lambda t: rpw[t], reverse=True)

    stations = []
    assigned = set()
    unassigned = list(ranked)
    infeasible = []

    while unassigned:
        station_tasks = []
        station_time = 0.0

        added = True
        while added:
            added = False
            for task in list(unassigned):
                preds = predecessors.get(task, [])
                if (all(p in assigned for p in preds) and
                        station_time + times[task] <= tc + 1e-9):
                    station_tasks.append(task)
                    station_time += times[task]
                    assigned.add(task)
                    unassigned.remove(task)
                    added = True
                    break

        if not station_tasks:
            infeasible = list(unassigned)
            break

        stations.append({
            'number': len(stations) + 1,
            'tasks': station_tasks,
            'time': round(station_time, 4),
            'idle': round(tc - station_time, 4),
        })

    return stations, rpw, ranked, infeasible


def parse_predecessors(value):
    preds = []
    if pd.isna(value) or str(value).strip() in ('', '-', 'None', 'nan'):
        return preds
    for part in str(value).split(','):
        part = part.strip()
        if part.isdigit():
            preds.append(int(part))
    return preds


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload():
    file = request.files.get('excel_file')
    if not file:
        return jsonify({'error': 'No se recibió archivo'}), 400
    try:
        df = pd.read_excel(file, header=0)
        df.columns = [str(c).strip().lower() for c in df.columns]

        col_map = {}
        for col in df.columns:
            if 'tarea' in col or 'task' in col or col == 'id':
                col_map['task'] = col
            elif 'tiempo' in col or 'time' in col or 'duracion' in col or 'duración' in col:
                col_map['time'] = col
            elif 'predecesor' in col or 'predecessor' in col or 'pred' in col:
                col_map['pred'] = col

        if 'task' not in col_map or 'time' not in col_map:
            return jsonify({'error': 'El archivo debe tener columnas: Tarea, Tiempo, Predecesores'}), 400

        rows = []
        for _, row in df.iterrows():
            task_id = str(row[col_map['task']]).strip()
            if not task_id or task_id in ('nan', ''):
                continue
            time_val = row[col_map['time']]
            pred_raw = row[col_map['pred']] if 'pred' in col_map else ''
            rows.append({
                'task': task_id,
                'time': float(time_val) if not pd.isna(time_val) else 0,
                'pred': str(pred_raw) if not pd.isna(pred_raw) else '',
            })

        return jsonify({'rows': rows})
    except Exception as e:
        return jsonify({'error': str(e)}), 400


@app.route('/calculate', methods=['POST'])
def calculate():
    try:
        tc = float(request.form.get('tc', 0))
        n = int(request.form.get('n_tasks', 10))

        times = {}
        predecessors = {}
        task_names = {}

        for i in range(1, n + 1):
            label = request.form.get(f'label_{i}', '').strip() or num_to_label(i)
            task_names[i] = label
            t_val = request.form.get(f'time_{i}', '0').strip()
            try:
                times[i] = float(t_val) if t_val else 0.0
            except ValueError:
                times[i] = 0.0

            pred_str = request.form.get(f'pred_{i}', '').strip()
            preds = []
            for p in pred_str.split(','):
                p = p.strip()
                if p.isdigit():
                    preds.append(int(p))
            predecessors[i] = preds

        if tc <= 0:
            return render_template('index.html', error='El TC debe ser mayor que 0.')

        total_sum = sum(times.values())
        if total_sum == 0:
            return render_template('index.html', error='Ingrese los tiempos de las tareas.')

        stations, rpw, ranked, infeasible = rpw_algorithm(times, predecessors, tc)

        total_idle = sum(s['idle'] for s in stations)
        n_stations = len(stations)
        efficiency = (total_sum / (n_stations * tc) * 100) if n_stations > 0 else 0

        return render_template('result.html',
                               tc=tc,
                               times=times,
                               task_names=task_names,
                               predecessors=predecessors,
                               stations=stations,
                               rpw=rpw,
                               ranked=ranked,
                               infeasible=infeasible,
                               total_time=total_sum,
                               total_idle=round(total_idle, 4),
                               n_stations=n_stations,
                               efficiency=round(efficiency, 2))
    except Exception as e:
        return render_template('index.html', error=f'Error: {e}')


if __name__ == '__main__':
    app.run(debug=True)
