import csv
import math
from pathlib import Path
from tempfile import NamedTemporaryFile
import tkinter as tk
from tkinter import messagebox

ROWS, COLS = 7, 5
CLASSES = 10
MODEL_PATH = Path(__file__).with_name("digit_weights.csv")
TRAINING_PATH = Path(__file__).with_name("training_digits.csv")
WEIGHT_HEADER = ["digit", "W0"] + [f"W{i}" for i in range(1, 36)]
TRAINING_HEADER = ["digit"] + [f"x{i}" for i in range(1, 36)]
SIZE, GAP = 36, 3
BG, OFF, ON, TEXT = "#15171c", "#2c3039", "#ff7900", "#f4f4f5"



def crop_empty_columns(grid):
    occupied = [col for col, cells in enumerate(zip(*grid)) if any(cells)]
    if not occupied:
        return []
    return [row[occupied[0]:occupied[-1] + 1] for row in grid]


def image_vector(grid):
    
    rows = crop_empty_columns(grid)
    if not rows:
        return (0,) * (ROWS * COLS)
    return tuple(value for row in rows for value in row + [0] * (COLS - len(row)))


class Perceptron:
    def __init__(self):
        self.weights = [[0] * (ROWS * COLS) for _ in range(CLASSES)]
        self.biases = [0] * CLASSES

    def scores(self, vector):
        return [
            sum(weight * value for weight, value in zip(weights, vector)) + bias
            for weights, bias in zip(self.weights, self.biases)
        ]

    def save(self, path):
        rows = [
            [digit, self.biases[digit], *self.weights[digit]]
            for digit in range(CLASSES)
        ]
        save_csv(path, WEIGHT_HEADER, rows)

    @classmethod
    def load(cls, path):
        rows = read_csv(path, WEIGHT_HEADER)
        model = cls()
        seen = set()
        for row in rows:
            digit = int(row[0])
            if digit not in range(CLASSES) or digit in seen:
                raise ValueError("В CSV весов должны быть разные цифры от 0 до 9.")
            values = [float(value) for value in row[1:]]
            if not all(math.isfinite(value) for value in values):
                raise ValueError("Веса должны быть конечными числами.")
            model.biases[digit] = values[0]
            model.weights[digit] = values[1:]
            seen.add(digit)
        if len(seen) != CLASSES:
            raise ValueError("В CSV весов нужны строки для всех десяти цифр.")
        return model

    def train(self, examples):
        for epoch in range(1, 1001):
            updates = 0
            for vector, label in examples:
                scores = self.scores(vector)
                rival = max(
                    (digit for digit in range(len(scores)) if digit != label),
                    key=scores.__getitem__,
                )
                if scores[label] - scores[rival] >= 2:
                    continue
                for i, value in enumerate(vector):
                    self.weights[label][i] += value
                    self.weights[rival][i] -= value
                self.biases[label] += 1
                self.biases[rival] -= 1
                updates += 1
            if not updates:
                return epoch
        raise RuntimeError("Персептрон не сошёлся за 1000 эпох")


def save_csv(path, header, rows):
    path = Path(path)
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                            dir=path.parent, prefix=".digits-", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(rows)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def read_csv(path, header):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        if next(reader, None) != header:
            raise ValueError(f"Неверный заголовок CSV: {Path(path).name}")
        rows = list(reader)
    if any(len(row) != len(header) for row in rows):
        raise ValueError("Неверное число столбцов в CSV.")
    return rows


def load_examples(path):
    examples = []
    labels = set()
    for row in read_csv(path, TRAINING_HEADER):
        digit = int(row[0])
        pixels = [int(value) for value in row[1:]]
        if digit not in range(CLASSES) or any(value not in (0, 1) for value in pixels):
            raise ValueError("Нужны цифры 0–9 и состояния клеток 0 или 1.")
        if not any(pixels):
            raise ValueError("Обучающий рисунок не должен быть пустым.")
        grid = [pixels[start:start + COLS] for start in range(0, len(pixels), COLS)]
        examples.append((image_vector(grid), digit))
        labels.add(digit)
    if len(labels) != CLASSES:
        raise ValueError("Нужны обучающие рисунки для всех десяти цифр.")
    return tuple(dict.fromkeys(examples))


def learn_correction(grid, label, training_path=TRAINING_PATH, model_path=MODEL_PATH):
    if len(label) != 1 or label not in "0123456789":
        raise ValueError("Введи одну цифру от 0 до 9.")
    vector = image_vector(grid)
    if not any(vector):
        raise ValueError("Сначала нарисуй цифру.")
    digit = int(label)
    examples = list(load_examples(training_path))
    existing = {answer for pixels, answer in examples if pixels == vector}
    if existing and existing != {digit}:
        raise ValueError("Этот рисунок уже записан с другой цифрой. Проверь метку.")
    if not existing:
        examples.append((vector, digit))

    
    candidate = Perceptron()
    epochs = candidate.train(examples)
    original_rows = read_csv(training_path, TRAINING_HEADER)
    rows = [[answer, *pixels] for pixels, answer in examples]
    save_csv(training_path, TRAINING_HEADER, rows)
    try:
        candidate.save(model_path)
    except BaseException:
        
        save_csv(training_path, TRAINING_HEADER, original_rows)
        raise
    return candidate, epochs, len(examples)


MODEL = None


def get_model():
    global MODEL
    if MODEL is None:
        MODEL = Perceptron.load(MODEL_PATH)
    return MODEL


def recognize(grid):
    vector = image_vector(grid)
    if not any(vector):
        return "Нарисуй цифру"

    scores = get_model().scores(vector)
    winner, runner_up = sorted(range(len(scores)), key=scores.__getitem__, reverse=True)[:2]
    if scores[winner] - scores[runner_up] < 2:
        return "Не удалось определить"
    return str(winner)


def main():
    grid = [[0 for _ in range(COLS)] for _ in range(ROWS)]
    window = tk.Tk()
    window.title("Распознавание цифр")
    window.configure(bg=BG, padx=20, pady=16)

    tk.Label(
        window, text="Нарисуй цифру как на табло",
        bg=BG, fg=TEXT,
    ).pack(pady=(0, 10))

    board = tk.Canvas(
        window, width=COLS * SIZE - GAP, height=ROWS * SIZE - GAP,
        bg=BG, highlightthickness=0,
    )
    board.pack()
    cells = []
    for row in range(ROWS):
        cell_row = []
        for col in range(COLS):
            x, y = col * SIZE, row * SIZE
            cell_row.append(board.create_rectangle(
                x, y, x + SIZE - GAP, y + SIZE - GAP, fill=OFF, outline="",
            ))
        cells.append(cell_row)

    result = tk.StringVar(value="—")

    previous_point = None
    dragging = False

    def cell_at(x, y):
        col, dx = divmod(x, SIZE)
        row, dy = divmod(y, SIZE)
        if 0 <= row < ROWS and 0 <= col < COLS and max(dx, dy) < SIZE - GAP:
            return row, col
        return None

    def paint_cell(x, y, value):
        cell = cell_at(x, y)
        if cell is None:
            return
        row, col = cell
        if grid[row][col] != value:
            grid[row][col] = value
            board.itemconfigure(cells[row][col], fill=ON if value else OFF)
            result.set("—")

    def start_stroke(event):
        nonlocal previous_point, dragging
        point = event.x, event.y
        previous_point = point if cell_at(*point) is not None else None
        dragging = False

    def continue_stroke(event):
        nonlocal previous_point, dragging
        if previous_point is None:
            return
        point = event.x, event.y
        if not dragging and cell_at(*point) == cell_at(*previous_point):
            return

        x, y = previous_point
        dx, dy = event.x - x, event.y - y
        steps = max(abs(dx), abs(dy), 1)
        
        for step in range(steps + 1):
            paint_cell(x + round(dx * step / steps), y + round(dy * step / steps), 1)
        previous_point = point
        dragging = True

    def finish_stroke(event):
        nonlocal previous_point
        if previous_point is None:
            return
        continue_stroke(event)
        if not dragging:
            row, col = cell_at(*previous_point)
            paint_cell(*previous_point, 1 - grid[row][col])
        previous_point = None

    def clear():
        for row in range(ROWS):
            for col in range(COLS):
                grid[row][col] = 0
                board.itemconfigure(cells[row][col], fill=OFF)
        result.set("—")

    status = tk.StringVar()

    def load_saved_model():
        global MODEL
        try:
            MODEL = Perceptron.load(MODEL_PATH)
        except (OSError, ValueError, UnicodeError, csv.Error) as error:
            MODEL = None
            status.set("Модель не загружена. Укажи верную цифру и нажми «Сохранить и обучить».")
        else:
            status.set("Веса загружены из CSV.")

    def save_correction():
        global MODEL
        try:
            candidate, epochs, count = learn_correction(grid, correct_digit.get().strip())
        except (OSError, ValueError, UnicodeError, csv.Error, RuntimeError) as error:
            messagebox.showerror("Исправление", str(error), parent=window)
            return
        MODEL = candidate
        result.set(recognize(grid))
        correct_digit.set("")
        status.set(f"Пример и веса сохранены. Примеров: {count}, эпох: {epochs}.")

    def determine_digit():
        if MODEL is None:
            messagebox.showinfo("Распознавание", "Укажи верную цифру и нажми «Сохранить и обучить».", parent=window)
            return
        result.set(recognize(grid))

    load_saved_model()

    board.bind("<Button-1>", start_stroke)
    board.bind("<B1-Motion>", continue_stroke)
    board.bind("<ButtonRelease-1>", finish_stroke)
    controls = tk.Frame(window, bg=BG)
    controls.pack(pady=12)
    tk.Button(controls, text="Очистить", command=clear).pack(side="left", padx=4)
    tk.Button(
        controls, text="Определить цифру", command=determine_digit,
    ).pack(side="left", padx=4)

    tk.Label(window, text="Результат", bg=BG, fg=TEXT).pack()
    tk.Label(window, textvariable=result, bg=BG, fg=ON, font=("TkDefaultFont", 18)).pack()
    correction_controls = tk.Frame(window, bg=BG)
    correction_controls.pack(pady=10)
    tk.Label(correction_controls, text="Верная цифра", bg=BG, fg=TEXT).pack(side="left", padx=4)
    correct_digit = tk.StringVar()
    tk.Entry(correction_controls, textvariable=correct_digit, width=3,
             font=("TkDefaultFont", 16), justify="center").pack(side="left", padx=4)
    tk.Button(window, text="Сохранить и обучить", command=save_correction).pack(pady=(0, 8))
    tk.Label(window, textvariable=status, bg=BG, fg=TEXT, wraplength=260).pack()
    window.mainloop()


if __name__ == "__main__":
    main()
