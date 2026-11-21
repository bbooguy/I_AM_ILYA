import matplotlib
import numpy as np
 
matplotlib.use("Agg")
import matplotlib.pyplot as plt
 
N = 1000                      # объём выборки каждого класса
THETA = np.radians(45.0)      # угол поворота
rng = np.random.default_rng(7)
 
# Параметры классов: центр (mu_x, mu_y), СКО (sigma_x, sigma_y)
# трапецеидальное распределение
OWN = {"mu": (8.0, 6.0), "sigma": (2.5, 5.0), "k": 0.5}
# треугольное распределение
ALIEN = {"mu": (-7.0, -8.0), "sigma": (2.7, 5.4)}
 
 
def trapezoid(mu, sigma, k, n):
    """Симметричное трапецеидальное: сумма двух равномерных."""
    a = sigma * np.sqrt(6.0 / (1.0 + k * k))
    p, q = a * (1 + k) / 2, a * (1 - k) / 2
    u1, u2 = rng.random(n), rng.random(n)
    return mu + p * (2 * u1 - 1) + q * (2 * u2 - 1)
 
 
def triangle(mu, sigma, n):
    """Симметричное треугольное: обратная функция распределения."""
    a, b, c = mu - np.sqrt(6) * sigma, mu + np.sqrt(6) * sigma, mu
    u = rng.random(n)
    return np.where(u < 0.5,
                    a + np.sqrt(u * (b - a) * (c - a)),
                    b - np.sqrt((1 - u) * (b - a) * (b - c)))
 
 
def rotate(pts, mu, theta):
    """Поворот относительно центра класса против часовой стрелки."""
    c, s = np.cos(theta), np.sin(theta)
    a = np.array([[c, -s], [s, c]])
    return (pts - mu) @ a.T + mu
 
 
def characteristics(pts):
    """Центр масс, дисперсии, матрицы K и R."""
    center = pts.mean(axis=0)
    k = np.cov(pts, rowvar=False, ddof=1)
    r = np.corrcoef(pts, rowvar=False)
    return center, np.diag(k), k, r
 
 
own = np.column_stack([
    trapezoid(OWN["mu"][i], OWN["sigma"][i], OWN["k"], N)
    for i in (0, 1)])
alien = np.column_stack([
    triangle(ALIEN["mu"][i], ALIEN["sigma"][i], N)
    for i in (0, 1)])
own_rot = rotate(own, np.array(OWN["mu"]), THETA)
alien_rot = rotate(alien, np.array(ALIEN["mu"]), THETA)
 
 
LIM = np.ceil(max(np.abs(p).max()
                  for p in (own, alien, own_rot, alien_rot))) + 1
 
 
def draw(own_pts, alien_pts, name):
    fig, ax = plt.subplots(figsize=(7, 6.4))
    ax.scatter(*own_pts.T, s=10, alpha=0.5, color="#0B7A75",
               marker="o", label="Свой")
    ax.scatter(*alien_pts.T, s=12, alpha=0.5, color="#C2185B",
               marker="^", label="Чужой")
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.set_aspect("equal")
    ax.set_xlim(-LIM, LIM)
    ax.set_ylim(-LIM, LIM)
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(name, dpi=200)
    plt.close(fig)
 
 
draw(own, alien, "fig1.png")
draw(own_rot, alien_rot, "fig2.png")
 
res = {}
cases = {"uncorr": (own, alien), "corr": (own_rot, alien_rot)}
for case, (o, a) in cases.items():
    for name, pts in (("own", o), ("alien", a)):
        c, d, k, r = characteristics(pts)
        res[f"{case}_{name}"] = {
            "center": c.tolist(), "var": d.tolist(),
            "K": k.tolist(), "R": r.tolist()}
        print(case, name, "center", c.round(4), "var", d.round(4),
              "kxy", round(k[0, 1], 4), "rxy", round(r[0, 1], 4))
