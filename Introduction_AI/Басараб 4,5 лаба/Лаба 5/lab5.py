from fractions import Fraction as Q
from itertools import product, combinations
from pathlib import Path
import argparse
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from mpl_toolkits.mplot3d.art3d import Poly3DCollection


def boolean_function(x):
    x1, x2, x3, x4 = map(int, x)
    return int((not (x1 or x2)) or x3 or x4)


def make_points():
    X = np.array(list(product((0, 1), repeat=4)), dtype=int)
    labels = np.array([boolean_function(x) for x in X], dtype=int)
    edges = [(i, j) for i in range(16) for j in range(i+1, 16)
             if np.count_nonzero(X[i] != X[j]) == 1]
    return X, labels, edges


def simplex(A, b, senses, c):
    m, n = len(b), len(c)
    if len(A) != m or len(senses) != m:
        raise ValueError('Несогласованные размеры задачи')
    rows = []
    for i in range(m):
        a, rhs, sign = [Q(v) for v in A[i]], Q(b[i]), senses[i]
        if rhs < 0:
            a, rhs = [-v for v in a], -rhs
            sign = '>=' if sign == '<=' else '<=' if sign == '>=' else '='
        rows.append((a, rhs, sign))
    # По одной добавочной переменной в строке и искусственной в >= / =.
    artificial_rows = [i for i, (_, _, s) in enumerate(rows) if s != '<=']
    first_art = n + m
    width = n + m + len(artificial_rows)
    T = [[Q(0)] * (width + 1) for _ in range(m + 1)]
    basis, artificial = [], []
    for i, (a, rhs, sign) in enumerate(rows):
        for j in range(n):
            T[i+1][j] = a[j]
        T[i+1][n+i] = Q(1 if sign == '<=' else -1)
        if sign == '<=':
            basis.append(n+i)
        else:
            j = first_art + artificial_rows.index(i)
            T[i+1][j] = Q(1)
            artificial.append(j)
            basis.append(j)
        T[i+1][-1] = rhs

    def objective(coeff):
        T[0] = [-v for v in coeff] + [Q(0)]
        for i, basic in enumerate(basis):
            mult = coeff[basic]
            T[0] = [a + mult * d for a, d in zip(T[0], T[i+1])]

    history = []
    def optimize(stage, allowed):
        for _ in range(1000):
            candidates = [j for j in allowed if T[0][j] < 0]
            if not candidates:
                return
            enter = min(candidates)
            ratios = [(T[i][-1]/T[i][enter], basis[i-1], i)
                      for i in range(1, len(T)) if T[i][enter] > 0]
            if not ratios:
                raise ValueError('Целевая функция не ограничена сверху')
            ratio, _, row = min(ratios)
            leave = basis[row-1]
            pivot = T[row][enter]
            T[row] = [v / pivot for v in T[row]]
            for k in range(len(T)):
                if k != row:
                    mult = T[k][enter]
                    T[k] = [a - mult*d for a,d in zip(T[k], T[row])]
            basis[row-1] = enter
            history.append((stage, enter, leave, ratio, T[0][-1]))
        raise RuntimeError('Превышено число симплекс-итераций')

    cost = [Q(0)] * width
    for j in artificial:
        cost[j] = Q(-1)
    objective(cost)
    optimize('I', list(range(width)))
    if T[0][-1] != 0:
        raise ValueError('Не существует допустимого решения (фаза I)')
    for i, base in enumerate(basis):
        if base in artificial:
            candidates = [j for j in range(first_art) if T[i+1][j] != 0
                          and j not in basis]
            if candidates:
                j = candidates[0]
                pivot = T[i+1][j]
                T[i+1] = [v/pivot for v in T[i+1]]
                for k in range(len(T)):
                    if k != i+1:
                        mult = T[k][j]
                        T[k] = [a - mult*d for a,d in zip(T[k], T[i+1])]
                basis[i] = j
            else:
                raise ValueError('Найдена избыточная строка; требуется исключение')
    for row in T:
        for j in sorted(artificial, reverse=True):
            row.pop(j)
    cost = [Q(v) for v in c] + [Q(0)] * m
    objective(cost)
    optimize('II', list(range(n+m)))
    sol = [Q(0)] * (n+m)
    for i, basic in enumerate(basis):
        sol[basic] = T[i+1][-1]
    return sol[:n], T[0][-1], history


def solve_variant7(X, labels):
    U = X.copy()
    U[:, :2] = 1 - U[:, :2]
    # После преобразования: F(u) = u1*u2 OR u3 OR u4.
    # Неравенства: a*u <= 1-r для класса 0, a*u >= 1+r для класса 1.
    # На всём гиперкубе они эквивалентны пяти ограничениям:
    A = [[1,0,0,0,1], [0,1,0,0,1],
         [1,1,0,0,-1], [0,0,1,0,-1], [0,0,0,1,-1]]
    b = [1,1,1,1,1]
    senses = ['<=','<=','>=','>=','>=']
    solution, max_margin, history = simplex(A, b, senses, [0,0,0,0,1])
    a = np.array([float(v) for v in solution[:4]])
    margin = float(solution[4])
    w = np.array([-a[0], -a[1], a[2], a[3]])
    intercept = a[0] + a[1] - 1
    signed = X @ w + intercept
    predicted = (signed >= 0).astype(int)
    if not np.array_equal(predicted, labels):
        raise ArithmeticError('Ошибка разделения вершин')
    if not np.all((U[labels == 0] @ a <= 1-margin+1e-10)):
        raise ArithmeticError('Нарушена граница класса 0')
    if not np.all((U[labels == 1] @ a >= 1+margin-1e-10)):
        raise ArithmeticError('Нарушена граница класса 1')
    return dict(U=U, a=a, w=w, b=intercept, margin=margin,
                errors=int(np.sum(predicted != labels)), z=signed,
                history=history, fractions=solution, max_margin=max_margin,
                center0=X[labels == 0].mean(axis=0),
                center1=X[labels == 1].mean(axis=0))


def edge_sections(X, edges, w, b, tol=1e-10):
    signed = X @ w + b
    pts = []
    for i,j in edges:
        g0,g1 = signed[i], signed[j]
        if abs(g0) <= tol: pts.append(X[i].astype(float))
        if abs(g1) <= tol: pts.append(X[j].astype(float))
        if g0*g1 < -tol*tol:
            t = -g0 / (g1-g0)
            pts.append(X[i] + t*(X[j]-X[i]))
    return np.unique(np.round(pts, 12), axis=0) if pts else np.empty((0,4))


def hull2(coords):
    order=sorted(range(len(coords)), key=lambda i:(coords[i][0],coords[i][1]))
    def cross(i,j,k):
        a=coords[j]-coords[i];b=coords[k]-coords[i]
        return a[0]*b[1]-a[1]*b[0]
    low=[]
    for i in order:
        while len(low)>1 and cross(low[-2],low[-1],i) <= 1e-10:low.pop()
        low.append(i)
    high=[]
    for i in reversed(order):
        while len(high)>1 and cross(high[-2],high[-1],i) <= 1e-10:high.pop()
        high.append(i)
    return low[:-1]+high[:-1]


def hull3_faces(pts):
    seen=set();faces=[]
    for i,j,k in combinations(range(len(pts)),3):
        normal=np.cross(pts[j]-pts[i],pts[k]-pts[i]);length=np.linalg.norm(normal)
        if length<1e-9:continue
        dist=(pts-pts[i])@(normal/length)
        if dist.min() < -1e-8 and dist.max()>1e-8:continue
        ids=tuple(np.flatnonzero(abs(dist)<1e-8))
        if len(ids)<3 or ids in seen:continue
        seen.add(ids); subset=pts[list(ids)]
        q=subset-subset.mean(0)
        _,_,vh=np.linalg.svd(q, full_matrices=False)
        face=hull2(q@vh[:2].T)
        if len(face)>2:faces.append([ids[z] for z in face])
    return faces


def plot_cube(X, labels, edges, d, output):
    # Четвёртое направление создаёт сдвинутый второй куб.
    e4 = np.array([-0.7,0.2,0.68]); e4 /= np.linalg.norm(e4)
    B = np.vstack((np.eye(3), e4))
    P = X @ B
    fig=plt.figure(figsize=(11.5,8.0),facecolor='white')
    ax=fig.add_axes([.04,.04,.89,.88],projection='3d')
    ax.set_axis_off();ax.set_proj_type('ortho')
    for i,j in edges:
        xyz=P[[i,j]]
        border=labels[i]!=labels[j]
        along4=X[i,3]!=X[j,3]
        ax.plot(*xyz.T,color='#b45309' if border else '#7c8fa1',
                lw=2.1 if border else 0.9,ls=':' if along4 else '-',
                alpha=.92 if border else .55)
    points4=edge_sections(X,edges,d['w'],d['b'])
    if len(points4):
        pts=points4@B
        rank=np.linalg.matrix_rank(pts-pts.mean(0),tol=1e-8)
        if rank==3:
            faces=hull3_faces(pts)
            ax.add_collection3d(Poly3DCollection([pts[f] for f in faces],
              facecolors='#68b7c8',edgecolors='#3596ab',alpha=.16,lw=.5))
        elif rank==2:
            _,_,vh=np.linalg.svd(pts-pts.mean(0),full_matrices=False)
            h=hull2((pts-pts.mean(0))@vh[:2].T)
            ax.add_collection3d(Poly3DCollection([pts[h]],
              facecolor='#68b7c8',edgecolor='#3596ab',alpha=.24))
        ax.scatter(*pts.T,color='#128ca6',marker='x',s=30,depthshade=False)
    for k,e in enumerate(B):
        end=e*1.48
        ax.quiver(0,0,0,*end,color='#202c40',lw=1.6,arrow_length_ratio=.075)
        ax.text(*(e*1.62),f'$x_{k+1}$',fontsize=12,color='#172b46')
    for i,xyz in enumerate(P):
        col='#4472c4' if labels[i]==0 else '#d95f3c'
        ax.scatter(*xyz,color=col,s=58,edgecolors='white',linewidths=.5,depthshade=False)
        ax.text(*(xyz+[.035,.035,.02]),''.join(str(v) for v in X[i]),fontsize=7.6,color='#192c3e')
    ax.view_init(elev=27,azim=51)
    points=np.vstack((P,B*1.7,np.zeros((1,3))))
    mid=(points.max(0)+points.min(0))/2;rad=.58*np.ptp(points,axis=0).max()
    ax.set(xlim=(mid[0]-rad,mid[0]+rad),ylim=(mid[1]-rad,mid[1]+rad),zlim=(mid[2]-rad,mid[2]+rad))
    ax.set_box_aspect((1,1,1),zoom=1.08)
    handles=[Line2D([0],[0],marker='o',ls='',color='#4472c4',label='Класс 0 (3 точки)'),
      Line2D([0],[0],marker='o',ls='',color='#d95f3c',label='Класс 1 (13 точек)'),
      Line2D([0],[0],color='#b45309',lw=2,label='Граничное ребро'),
      Line2D([0],[0],color='#3596ab',lw=5,alpha=.5,label='Сечение гиперплоскостью')]
    fig.legend(handles=handles,ncol=2,loc='lower center',bbox_to_anchor=(.50,.035),
               frameon=False,fontsize=10)
    fig.savefig(output,dpi=230,bbox_inches='tight',facecolor='white')
    plt.close(fig)
    return len(points4)


def plot_projections(X,labels,d,output):
    fig,ax=plt.subplots(figsize=(11,4.0),dpi=170)
    for k,col in [(0,'#4472c4'),(1,'#d95f3c')]:
        sub=np.flatnonzero(labels==k)
        for v in sorted(set(np.round(d['z'][sub],8))):
            same=[i for i in sub if abs(d['z'][i]-v)<1e-8]
            offsets=np.linspace(-.11,.11,len(same)) if len(same)>1 else [0]
            for i,dy in zip(same,offsets):
                ax.scatter(v,k+dy,s=64,c=col,zorder=3,edgecolors='white',lw=.6)
            text=', '.join(''.join(map(str,X[i])) for i in same)
            ax.annotate(text,(v,k+max(offsets)),xytext=(0,12),textcoords='offset points',
                        ha='center',fontsize=7.5)
    neg=float(max(d['z'][labels==0]));pos=float(min(d['z'][labels==1]))
    ax.axvspan(neg,pos,color='#56a78a',alpha=.12,label='Разделяющий зазор')
    for x,label,col in [(neg,'Нижняя граница','#4472c4'),
                        (0.,'Гиперплоскость','#237c5c'),
                        (pos,'Верхняя граница','#d95f3c')]:
        ax.axvline(x,color=col,ls='--' if x else '-',lw=1.7,label=label)
    ax.set_yticks([0,1],['Класс 0','Класс 1'])
    ax.set_xlabel(r'$g(x)=w^Tx+b$ (алгебраическая проекция)')
    ax.set_ylim(-.5,1.55)
    ax.grid(axis='x',alpha=.17)
    ax.legend(loc='lower right',ncol=2,fontsize=8,frameon=False)
    fig.tight_layout()
    fig.savefig(output,dpi=220,bbox_inches='tight',facecolor='white')
    plt.close(fig)


def main():
    parser=argparse.ArgumentParser(description='Вариант 7: классификатор симплекс-методом')
    parser.add_argument('--out',default='.',help='Папка для изображений')
    args=parser.parse_args()
    out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    X,labels,edges=make_points()
    d=solve_variant7(X,labels)
    print('Таблица истинности и значения g(x):')
    for x,y,z in zip(X,labels,d['z']):
        print(''.join(map(str,x)),y,f'{z:+.6f}')
    print('Центроиды:',d['center0'],d['center1'])
    print('Итерации симплекс-метода:')
    for stage,ent,leave,ratio,value in d['history']:
        print(stage,'ввод',ent,'вывод',leave,'шаг',ratio,'цель',value)
    print('Оптимум:',list(map(str,d['fractions'])),'lambda=',d['max_margin'])
    print('Гиперплоскость:',d['w'],'b=',d['b'])
    print('Ошибки классификации:',d['errors'])
    num=plot_cube(X,labels,edges,d,out/'lp7_hypercube.png')
    plot_projections(X,labels,d,out/'lp7_projections.png')
    print('Число точек сечения:',num)
    print('Файлы:',out/'lp7_hypercube.png',out/'lp7_projections.png')


if __name__=='__main__':
    main()
