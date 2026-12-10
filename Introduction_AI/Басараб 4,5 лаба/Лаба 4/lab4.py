import argparse
import itertools
import io
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

# Наглядное отображение R4 -> R3: два равных сдвинутых куба.
# Последняя строка задаёт направление четвёртой оси.
E4 = np.array([-0.60, 0.45, np.sqrt(0.4375)])
BASIS = np.vstack((np.eye(3), E4))  # размер 4x3, P(x)=x @ BASIS

BLUE = '#2777be'       # F=0
ORANGE = '#e88b36'     # F=1
BOUNDARY = '#d84c50'   # границы истинных классов
SECTION = '#40a9a0'    # сечение Фишера
EDGE = '#777f8b'
DARK = '#263446'


def boolean_function_7(x):
    """Вариант 7: F = NOT(x1 OR x2) OR x3 OR x4."""
    x1, x2, x3, x4 = map(int, x)
    return int((not (x1 or x2)) or x3 or x4)


def build_hypercube():
    X = np.array(list(itertools.product((0, 1), repeat=4)), dtype=float)
    labels = np.array([boolean_function_7(x) for x in X], dtype=int)
    edges = [
        (i, j)
        for i in range(len(X))
        for j in range(i + 1, len(X))
        if np.count_nonzero(X[i] != X[j]) == 1
    ]
    assert X.shape == (16, 4) and len(edges) == 32
    return X, labels, edges


def calculate_fisher(X, labels):
    C0, C1 = X[labels == 0], X[labels == 1]
    if len(C0) == 0 or len(C1) == 0:
        raise ValueError('Для Фишера необходимы оба класса.')

    m0, m1 = C0.mean(axis=0), C1.mean(axis=0)
    D0, D1 = C0 - m0, C1 - m1
    S0, S1 = D0.T @ D0, D1.T @ D1
    SW = S0 + S1
    delta = m1 - m0

    # Обратная матрица, как в методичке. В вырожденном случае — псевдообратная.
    if np.linalg.matrix_rank(SW) == 4:
        inverse = np.linalg.inv(SW)
        inverse_method = 'обычная обратная матрица'
    else:
        inverse = np.linalg.pinv(SW)
        inverse_method = 'псевдообратная матрица (SW вырождена)'
    raw_w = inverse @ delta
    length = float(np.linalg.norm(raw_w))
    if length <= 1e-12:
        raise ValueError('Весовой вектор Фишера не определён.')
    w = raw_w / length

    # Фиксируем знак: средние проекции класса 1 должны быть выше, чем класса 0.
    if w @ delta < 0:
        w = -w

    z = X @ w
    z0, z1 = z[labels == 0], z[labels == 1]
    mean0, mean1 = z0.mean(), z1.mean()
    between = (mean1 - mean0) ** 2
    within0 = np.sum((z0 - mean0) ** 2)
    within1 = np.sum((z1 - mean1) ** 2)
    within = within0 + within1
    criterion = between / within if within > 1e-12 else float('inf')

    # Пункт 9 методички: полусумма крайних проекций двух классов.
    max0, min1 = float(z0.max()), float(z1.min())
    theta = (max0 + min1) / 2
    predictions = (z >= theta).astype(int)
    errors = int(np.count_nonzero(predictions != labels))

    return dict(m0=m0, m1=m1, S0=S0, S1=S1, SW=SW,
                inverse=inverse, inverse_method=inverse_method,
                raw_w=raw_w, w=w, z=z, z0=z0, z1=z1,
                mean0=mean0, mean1=mean1,
                between=between, within0=within0, within1=within1,
                within=within, criterion=criterion, theta=theta,
                max0=max0, min1=min1, errors=errors,
                predictions=predictions)


def section_on_edges(X, edges, w, theta, tol=1e-10):
    """Вычисляет вершины сечения в R4 и лишь затем отображает их в R3."""
    g = X @ w - theta
    result = []
    for i, j in edges:
        a, b = float(g[i]), float(g[j])
        if abs(a) <= tol:
            result.append(X[i])
        if abs(b) <= tol:
            result.append(X[j])
        if a * b < -tol * tol:
            t = -a / (b - a)
            if -tol <= t <= 1 + tol:
                result.append(X[i] + t * (X[j] - X[i]))
    if not result:
        return np.empty((0, 4), dtype=float)
    return np.unique(np.round(np.array(result), 12), axis=0)


def convex_hull_2d_indices(points, tol=1e-10):
    """Индексы граничных точек плоской выпуклой оболочки, без SciPy.

    Алгоритм монотонной цепи Эндрю, O(n log n).
    """
    coords = np.asarray(points, dtype=float)
    order = sorted(range(len(coords)), key=lambda i: (coords[i, 0], coords[i, 1]))

    def cross(o, a, b):
        u, v = coords[a] - coords[o], coords[b] - coords[o]
        return u[0] * v[1] - u[1] * v[0]

    low = []
    for i in order:
        while len(low) >= 2 and cross(low[-2], low[-1], i) <= tol:
            low.pop()
        low.append(i)
    high = []
    for i in reversed(order):
        while len(high) >= 2 and cross(high[-2], high[-1], i) <= tol:
            high.pop()
        high.append(i)
    return low[:-1] + high[:-1]


def convex_polyhedron_faces(points, tol=1e-8):
    """Грани выпуклого 3D-многогранника по его вершинам (только NumPy).

    Все тройки точек рассматриваются как возможные опорные плоскости.
    Если все остальные точки лежат по одну сторону, найденная грань
    дополнительно строится в собственной плоскости по 2D-выпуклой оболочке.
    Объединяем копланарные треугольники в одну грань.
    Для небольших сечений гиперкуба перебор вполне достаточен.
    """
    pts = np.asarray(points, dtype=float)
    eps = tol * max(1.0, float(np.ptp(pts, axis=0).max()))
    faces = []
    seen_faces = set()
    for i, j, k in itertools.combinations(range(len(pts)), 3):
        normal = np.cross(pts[j] - pts[i], pts[k] - pts[i])
        magnitude = float(np.linalg.norm(normal))
        if magnitude <= eps:
            continue
        normal /= magnitude
        distances = (pts - pts[i]) @ normal
        if distances.min() < -eps and distances.max() > eps:
            continue  # Плоскость пересекает внутренность, это не грань.
        face_ids = tuple(np.flatnonzero(np.abs(distances) <= eps).tolist())
        if len(face_ids) < 3 or face_ids in seen_faces:
            continue
        seen_faces.add(face_ids)
        subset = pts[list(face_ids)]
        centered = subset - subset.mean(axis=0)
        _, _, vh = np.linalg.svd(centered, full_matrices=False)
        planar = centered @ vh[:2].T
        outline = convex_hull_2d_indices(planar, tol=eps * eps)
        if len(outline) >= 3:
            faces.append([face_ids[t] for t in outline])
    return faces


def plot_section(ax, points4):
    """Визуализирует 4D-сечение через 3D-проекцию без SciPy."""
    if len(points4) == 0:
        return
    points3 = points4 @ BASIS
    centered = points3 - points3.mean(axis=0)
    rank = np.linalg.matrix_rank(centered, tol=1e-9)

    if rank == 3 and len(points3) >= 4:
        face_indices = convex_polyhedron_faces(points3)
        if not face_indices:
            raise RuntimeError('Не найдены грани трёхмерного сечения.')
        # Каждая грань может быть многоугольником, в отличие от триангуляции Qhull.
        surfaces = [points3[face] for face in face_indices]
        poly = Poly3DCollection(surfaces, facecolor=SECTION, alpha=0.16,
                                edgecolor=SECTION, linewidth=0.6)
        ax.add_collection3d(poly)
    elif rank == 2 and len(points3) >= 3:
        _, _, vh = np.linalg.svd(centered, full_matrices=False)
        projected = centered @ vh[:2].T
        indices = convex_hull_2d_indices(projected)
        if len(indices) >= 3:
            poly = Poly3DCollection([points3[indices]], facecolor=SECTION,
                                    alpha=0.25, edgecolor=SECTION)
            ax.add_collection3d(poly)
    elif rank == 1 and len(points3) >= 2:
        _, _, vh = np.linalg.svd(centered, full_matrices=False)
        coordinates = centered @ vh[0]
        ends = points3[[np.argmin(coordinates), np.argmax(coordinates)]]
        ax.plot(*ends.T, color=SECTION, linewidth=3)

    ax.scatter(points3[:, 0], points3[:, 1], points3[:, 2],
               c=SECTION, marker='X', s=58, depthshade=False,
               edgecolor='white', linewidth=0.4, zorder=20)

def plot_hypercube(X, labels, edges, data, outfile):
    P = X @ BASIS
    fig = plt.figure(figsize=(14.5, 10.1), facecolor='white')
    ax = fig.add_axes([0.025, 0.11, 0.74, 0.80], projection='3d')
    ax.set_axis_off()
    ax.set_proj_type('ortho')

    boundary = [(i, j) for i, j in edges if labels[i] != labels[j]]
    boundary_set = set(boundary)

    for i, j in edges:
        pair = P[[i, j]]
        boundary_edge = (i, j) in boundary_set
        fourth_dim_edge = X[i, 3] != X[j, 3]
        ax.plot(pair[:, 0], pair[:, 1], pair[:, 2],
                color=BOUNDARY if boundary_edge else EDGE,
                linestyle='--' if fourth_dim_edge else '-',
                linewidth=2.4 if boundary_edge else 1.15,
                alpha=0.98 if boundary_edge else 0.65)

    points4 = section_on_edges(X, edges, data['w'], data['theta'])
    if len(points4):
        assert np.allclose(points4 @ data['w'], data['theta'], atol=1e-8)
        assert np.all((points4 >= -1e-8) & (points4 <= 1 + 1e-8))
    plot_section(ax, points4)

    # Четыре координатные оси из одной точки P(0000).
    for k, basis_vector in enumerate(BASIS):
        tip = basis_vector * 1.40
        ax.quiver(0, 0, 0, *tip, color='#172a42',
                  linewidth=2.0, arrow_length_ratio=0.08)
        ax.text(*(basis_vector * 1.59), f'$x_{k + 1}$',
                fontsize=14, fontweight='bold', color='#172a42')

    for xyz, bits, label in zip(P, X, labels):
        color = BLUE if label == 0 else ORANGE
        ax.scatter(*xyz, color=color, s=90, edgecolors='white',
                   linewidth=0.7, depthshade=False)
        text = ''.join(str(int(v)) for v in bits)
        ax.text(*(xyz + np.array([0.035, 0.045, 0.033])), text,
                fontsize=8.6, color='#233449')

    # Ракурс, позволяющий видеть сдвиг второго куба по четвертому направлению.
    ax.view_init(elev=19, azim=36)
    visible = np.vstack((P, BASIS * 1.76, np.zeros((1, 3))))
    mid = 0.5 * (visible.max(axis=0) + visible.min(axis=0))
    radius = 0.54 * float(np.ptp(visible, axis=0).max())
    ax.set(xlim=(mid[0]-radius,mid[0]+radius),
           ylim=(mid[1]-radius,mid[1]+radius),
           zlim=(mid[2]-radius,mid[2]+radius))
    ax.set_box_aspect((1, 1, 1), zoom=1.11)

    fig.suptitle('Лабораторная №4 · Вариант 7 · 4D-гиперкуб',
                 fontsize=18, fontweight='bold', y=0.966, color=DARK)
    fig.text(0.05, 0.923,
             r'$F_7=\overline{(x_1+x_2)}+x_3+x_4$'
             '    |    четырёхмерные вычисления, трёхмерное изображение',
             fontsize=12, color=DARK)

    legend = [
        Line2D([], [], marker='o', color='none', markerfacecolor=BLUE,
               markeredgecolor='white', markersize=11, label='Класс 0 (3 вершины)'),
        Line2D([], [], marker='o', color='none', markerfacecolor=ORANGE,
               markeredgecolor='white', markersize=11, label='Класс 1 (13 вершин)'),
        Line2D([], [], color=BOUNDARY, linewidth=2.4, label='Граничное ребро'),
        Line2D([], [], color=EDGE, linestyle='--', linewidth=1.6,
               label='Ребро вдоль $x_4$'),
        Line2D([], [], marker='X', color=SECTION, linestyle='none',
               markersize=9, label='Точка сечения Фишера'),
    ]
    fig.legend(handles=legend, loc='center left', bbox_to_anchor=(0.765,0.70),
               frameon=False, fontsize=11, labelspacing=1.55)

    fig.text(0.762, 0.49, 'НАПРАВЛЕНИЕ ФИШЕРА',
             fontsize=10, fontweight='bold', color='#68778b')
    fig.text(0.762, 0.447,
             'w = (' + ', '.join(f'{v:+.4f}' for v in data['w']) + ')',
             fontsize=10, color=DARK)
    fig.text(0.762, 0.402, f'Порог θ = {data["theta"]:+.6f}',
             fontsize=11, color=DARK)
    fig.text(0.762, 0.36, f'Фишер J = {data["criterion"]:.6f}',
             fontsize=11, color=DARK)
    fig.text(0.762, 0.31, f'Ошибок: {data["errors"]} из 16',
             fontsize=11, color=DARK)
    fig.text(0.762, 0.265, f'Граничных рёбер: {len(boundary)}',
             fontsize=11, color=DARK)
    fig.text(0.07, 0.058,
             'Полупрозрачная фигура — образ сечения 4D-гиперкуба гиперплоскостью Фишера. '
             'Модель можно вращать мышью.',
             fontsize=10, color='#5a697a')
    fig.savefig(outfile, dpi=185, bbox_inches='tight', facecolor='white')
    return fig, len(boundary), len(points4)


def plot_projections(X, labels, data, outfile):
    fig, ax = plt.subplots(figsize=(12.5, 4.4))
    fig.patch.set_facecolor('white')
    # Для одинаковых проекций ставим точки вертикальным столбиком.
    # Без этого подписи и кружки с одинаковым z накладываются друг на друга.
    for c, color in [(0, BLUE), (1, ORANGE)]:
        indices = np.flatnonzero(labels == c)
        zround = np.round(data['z'][indices], 8)
        for zvalue in np.unique(zround):
            same = indices[np.isclose(data['z'][indices], zvalue, atol=1e-8)]
            count = len(same)
            ys = c + 0.09 * (np.arange(count) - (count - 1) / 2)
            ax.scatter(np.full(count, zvalue), ys, s=87, color=color,
                       edgecolors='white', linewidth=0.8, zorder=4)
            # Подписываем двоичные вершины группами, а не поверх друг друга.
            label_text = ', '.join(''.join(map(str, X[i].astype(int))) for i in same)
            ax.annotate(label_text, (zvalue, max(ys)),
                        xytext=(0, 14), textcoords='offset points',
                        ha='center', va='bottom', fontsize=7.6, color=DARK)
    ax.axvline(data['theta'], color='#9b4ab3', lw=2, ls='--',
               label=rf'Порог $\theta={data["theta"]:.5f}$')
    ax.axvline(data['mean0'], color=BLUE, lw=1.4, alpha=0.6, ls=':',
               label=f'Среднее класса 0 = {data["mean0"]:.4f}')
    ax.axvline(data['mean1'], color=ORANGE, lw=1.4, alpha=0.6, ls=':',
               label=f'Среднее класса 1 = {data["mean1"]:.4f}')
    ax.set_yticks([0,1], ['F = 0', 'F = 1'])
    ax.set_ylim(-0.40, 1.50)
    ax.set_xlabel(r'Координата проекции $z=w^Tx$', fontsize=12)
    ax.set_title('Вариант 7 · Проекции 16 вершин на направление Фишера', fontsize=14,
                 fontweight='bold', pad=16)
    ax.grid(axis='x', alpha=0.2)
    ax.legend(loc='lower right', fontsize=9, frameon=False)
    fig.tight_layout()
    fig.savefig(outfile, dpi=190, bbox_inches='tight', facecolor='white')
    return fig


def print_results(X, labels, edges, d, edge_count, section_count):
    np.set_printoptions(precision=6, suppress=True, linewidth=120)
    print('ВАРИАНТ 7: F = NOT(x1 OR x2) OR x3 OR x4')
    print('Количество точек:', len(X), '| Рёбер:', len(edges))
    print('Класс 0:', sum(labels==0), '| Класс 1:', sum(labels==1))
    print('Граничные рёбра:',edge_count,'| Вершины сечения:',section_count)
    print('\nТАБЛИЦА ИСТИННОСТИ')
    print(' x1 x2 x3 x4 | F | z=w^T x | предсказание')
    for x, y, z, p in zip(X.astype(int),labels,d['z'],d['predictions']):
        print('  '+'  '.join(map(str,x)) + f' | {y} | {z:+.6f} | {p}')
    for name in ('m0','m1','S0','S1','SW','inverse','raw_w','w'):
        print(f'\n{name}:\n{d[name]}')
    print('\nОбращение SW:',d['inverse_method'])
    print('Средние проекций:',d['mean0'],d['mean1'])
    print('Межклассовый разброс:',d['between'])
    print('Внутриклассовые разбросы:',d['within0'],d['within1'])
    print('Суммарный внутриклассовый разброс:',d['within'])
    print('Критерий Фишера:',d['criterion'])
    print('Крайние проекции: max(C0)=',d['max0'],' min(C1)=',d['min1'])
    print('Порог:',d['theta'])
    print('Ошибки классификации:',d['errors'])
    print('Уравнение гиперплоскости: w^T x = theta')
    print('Для варианта 7 эквивалентно: -2*x1 - 2*x2 + 6*x3 + 6*x4 + 1 = 0')


def main():
    parser = argparse.ArgumentParser(description='4D-гиперкуб и классификатор Фишера, вариант 7')
    parser.add_argument('--no-show', action='store_true', help='Не открывать интерактивные окна')
    parser.add_argument('--out', default='.', help='Папка для двух изображений PNG')
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    X, labels, edges = build_hypercube()
    d = calculate_fisher(X, labels)
    fig, edge_count, section_count = plot_hypercube(
        X, labels, edges, d, out / 'fisher_variant7_hypercube.png')
    projfig = plot_projections(X, labels, d, out / 'fisher_variant7_projection.png')
    report_buffer = io.StringIO()
    with redirect_stdout(report_buffer):
        print_results(X, labels, edges, d, edge_count, section_count)
    report = report_buffer.getvalue()
    print(report, end='')
    (out / 'fisher_variant7_results.txt').write_text(report, encoding='utf-8')
    print('\nСохранены:', out / 'fisher_variant7_hypercube.png',
          ',', out / 'fisher_variant7_projection.png',
          'и', out / 'fisher_variant7_results.txt')
    if not args.no_show:
        plt.show()
    else:
        plt.close(fig)
        plt.close(projfig)


if __name__ == '__main__':
    main()
