import cv2
import numpy as np
import re
from PIL import Image, ImageTk

# ---------- TRY TO IMPORT TKINTER ----------
try:
    import tkinter as tk
    from tkinter import Tk, Button, Label, Entry, StringVar, filedialog, messagebox
    HAS_TK = True
except ImportError:
    HAS_TK = False
    print("[ERROR] Tkinter is required for this GUI app.")
    raise

# ---------- TRY TO IMPORT PYTESSERACT / TESSERACT ----------
HAS_OCR = False
try:
    import pytesseract
    # EDIT THIS PATH IF NEEDED
    pytesseract.pytesseract.tesseract_cmd = r"C:\Tesseract-OCR\tesseract.exe"
    try:
        v = pytesseract.get_tesseract_version()
        print("[INFO] Tesseract found:", v)
        HAS_OCR = True
    except Exception as e:
        print("[WARN] Tesseract not working:", e)
        HAS_OCR = False
except ImportError:
    print("[WARN] pytesseract not installed, OCR disabled.")
    HAS_OCR = False


# ---------- OCR HELPERS (IMPROVED Tmin HANDLING) ----------

def ocr_number(pil_img, label=""):
    """
    OCR a temperature from a cropped region of the FLIR scale.
      - Upscales and tries threshold variants
      - Whitelists digits, dot and minus sign
      - The camera prints one decimal place, so a reading without a
        dot has lost it and is divided by 10
      - Readings that kept the dot are preferred; the most common wins
    Returns None if nothing usable was read.
    """
    gray = np.array(pil_img.convert("L"))
    h, w = gray.shape
    big = cv2.resize(gray, (w * 2, h * 2), interpolation=cv2.INTER_LINEAR)

    variants = [big]
    _, thr = cv2.threshold(big, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    variants.append(thr)
    variants.append(255 - thr)

    with_dot = []
    dot_restored = []

    for i, img_var in enumerate(variants):
        cfg = "--psm 7 -c tessedit_char_whitelist=0123456789.-"
        text = pytesseract.image_to_string(img_var, config=cfg).strip()
        print(f"[DEBUG] OCR raw text ({label}, var {i}): '{text}'")

        match = re.search(r"-?\d+(\.\d+)?", text)
        if not match:
            continue

        has_dot = match.group(1) is not None
        value = float(match.group())
        if not has_dot:
            value /= 10.0

        if -40.0 <= value <= 2000.0:
            (with_dot if has_dot else dot_restored).append(value)

    candidates = with_dot or dot_restored
    if not candidates:
        print(f"[WARN] No number found in {label}")
        return None

    best = max(candidates, key=candidates.count)
    print(f"[INFO] OCR {label} chosen: {best} from {candidates}")
    return best


def gui_detect_tmin_tmax(image_bgr):
    """
    Try to detect Tmin/Tmax by OCR.
    Returns (Tmin, Tmax) or (None, None).
    """
    if not HAS_OCR:
        print("[INFO] OCR disabled or unavailable – manual Tmin/Tmax only.")
        return None, None

    try:
        h, w = image_bgr.shape[:2]
        pil_img = Image.fromarray(cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB))

        max_box = (int(w * 0.75), int(h * 0.00), int(w * 0.99), int(h * 0.20))
        min_box = (int(w * 0.75), int(h * 0.78), int(w * 0.99), int(h * 0.98))

        print(f"[DEBUG] max_box={max_box}, min_box={min_box}")

        Tmax = ocr_number(pil_img.crop(max_box), "Tmax (top-right)")
        Tmin = ocr_number(pil_img.crop(min_box), "Tmin (bottom-right)")

        if Tmin is None or Tmax is None:
            print("[WARN] OCR returned None for Tmin/Tmax")
            return None, None

        if Tmax < Tmin:
            print(f"[WARN] Tmax={Tmax} < Tmin={Tmin}, swapping")
            Tmin, Tmax = Tmax, Tmin

        print(f"[INFO] OCR Tmin={Tmin:.2f}, Tmax={Tmax:.2f}")
        return Tmin, Tmax

    except Exception as e:
        print("[WARN] OCR exception:", e)
        return None, None


# ---------- BRIGHTNESS MAPPING ----------

def make_pixel_to_temp_func(Tmin, Tmax, br_bottom, br_top):
    """
    Build function that maps pixel brightness -> temperature,
    using calibrated bottom (Tmin) and top (Tmax) brightness.
    """
    if br_top == br_bottom:
        br_top = br_bottom + 1e-3  # avoid division by zero

    def pixel_to_temp(pixel_bgr):
        b, g, r = float(pixel_bgr[0]), float(pixel_bgr[1]), float(pixel_bgr[2])
        br = (b + g + r) / 3.0

        if br_top > br_bottom:
            frac = (br - br_bottom) / (br_top - br_bottom)
        else:
            frac = (br - br_top) / (br_bottom - br_top)

        frac = max(0.0, min(1.0, frac))

        temp = Tmin + frac * (Tmax - Tmin)
        temp = max(min(temp, Tmax), Tmin)
        return temp

    return pixel_to_temp


# ---------- TKINTER-BASED CALIBRATION ----------

def calibrate_bar_brightness_tk(image_bgr, parent):
    """
    Tkinter version of color-bar calibration:
      1) Popup with FLIR image
      2) Click bottom of bar (Tmin)
      3) Click top of bar (Tmax)
    Returns (brightness_bottom, brightness_top).
    """
    rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(rgb)

    max_w, max_h = 900, 700
    w, h = pil_img.size
    scale = min(max_w / w, max_h / h, 1.0)
    disp_w, disp_h = int(w * scale), int(h * scale)
    if scale != 1.0:
        pil_disp = pil_img.resize((disp_w, disp_h), Image.LANCZOS)
    else:
        pil_disp = pil_img

    top = tk.Toplevel(parent)
    top.title("Calibration – click BOTTOM then TOP of color bar")

    canvas = tk.Canvas(top, width=disp_w, height=disp_h)
    canvas.pack()

    tk_img = ImageTk.PhotoImage(pil_disp)
    canvas.create_image(0, 0, anchor="nw", image=tk_img)
    canvas.image = tk_img

    status_var = tk.StringVar(value="Step 1: Click on the BOTTOM of the color bar (Tmin).")
    status_label = tk.Label(top, textvariable=status_var)
    status_label.pack(pady=4)

    clicks = []
    result = {"done": False, "br_bottom": None, "br_top": None}

    def on_click(event):
        x_disp, y_disp = event.x, event.y
        x = int(x_disp / scale)
        y = int(y_disp / scale)

        h0, w0 = image_bgr.shape[:2]
        x1 = max(0, x - 1)
        x2 = min(w0, x + 2)
        y1 = max(0, y - 1)
        y2 = min(h0, y + 2)
        patch = image_bgr[y1:y2, x1:x2]
        bgr_avg = patch.mean(axis=(0, 1))
        br = float(bgr_avg.mean())

        clicks.append(br)

        color = "red" if len(clicks) == 1 else "cyan"
        r = 4
        canvas.create_oval(x_disp - r, y_disp - r, x_disp + r, y_disp + r,
                           outline=color, width=2)

        if len(clicks) == 1:
            status_var.set(f"Step 2: Click on the TOP of the color bar (current bottom={br:.1f}).")
        elif len(clicks) == 2:
            result["br_bottom"] = clicks[0]
            result["br_top"] = clicks[1]
            result["done"] = True
            status_var.set(f"Done: bottom={clicks[0]:.1f}, top={clicks[1]:.1f}. Closing...")
            top.after(600, top.destroy)

    canvas.bind("<Button-1>", on_click)

    parent.wait_window(top)

    if not result["done"]:
        raise RuntimeError("Calibration aborted")

    print(f"[INFO] Tk calibration: bottom_brightness={result['br_bottom']:.1f}, top_brightness={result['br_top']:.1f}")
    return result["br_bottom"], result["br_top"]


# ---------- TKINTER-BASED MEASUREMENT WINDOW (3 MODES) ----------

def open_measurement_window_tk(image_bgr, Tmin, Tmax, br_bottom, br_top, parent):
    """
    Tkinter popup for measurement:
      - CLICK / DRAG / AREA modes
      - 'm' to switch mode
      - ESC to close
    """
    rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(rgb)

    max_w, max_h = 1000, 750
    w, h = pil_img.size
    scale = min(max_w / w, max_h / h, 1.0)
    disp_w, disp_h = int(w * scale), int(h * scale)
    if scale != 1.0:
        pil_disp = pil_img.resize((disp_w, disp_h), Image.LANCZOS)
    else:
        pil_disp = pil_img

    pixel_to_temp = make_pixel_to_temp_func(Tmin, Tmax, br_bottom, br_top)

    top = tk.Toplevel(parent)
    top.title("FLIR Temperature Tool – Measurement")

    canvas = tk.Canvas(top, width=disp_w, height=disp_h, bg="black")
    canvas.pack()

    tk_img = ImageTk.PhotoImage(pil_disp)
    img_item = canvas.create_image(0, 0, anchor="nw", image=tk_img)
    canvas.image = tk_img

    mode_var = tk.StringVar(value="MODE: CLICK")
    mode_label = tk.Label(top, textvariable=mode_var, fg="red", font=("Arial", 12, "bold"))
    mode_label.pack(pady=4)

    mode = {"value": "click"}  # click / drag / area
    dragging = {"active": False}
    area_selecting = {"active": False}
    area_start_disp = {"xy": None}
    area_rect_id = {"id": None}
    overlays = []

    def clear_overlays():
        nonlocal overlays, area_rect_id
        for oid in overlays:
            canvas.delete(oid)
        overlays = []
        if area_rect_id["id"] is not None:
            canvas.delete(area_rect_id["id"])
            area_rect_id["id"] = None

    def display_temp_point(x_disp, y_disp, temp):
        nonlocal overlays
        clear_overlays()
        r = 5
        circ = canvas.create_oval(x_disp - r, y_disp - r, x_disp + r, y_disp + r,
                                  outline="red", width=2)
        text = canvas.create_text(x_disp + 40, y_disp - 10, text=f"{temp:.1f}C",
                                  fill="red", font=("Arial", 10, "bold"))
        overlays.extend([circ, text])

    def display_temp_area(x0_disp, y0_disp, x1_disp, y1_disp, avg_t, min_t, max_t):
        nonlocal overlays, area_rect_id
        clear_overlays()
        rect = canvas.create_rectangle(x0_disp, y0_disp, x1_disp, y1_disp,
                                       outline="yellow", width=2)
        text = canvas.create_text(x0_disp + 10, y0_disp - 10,
                                  text=f"AVG:{avg_t:.1f}C MIN:{min_t:.1f}C MAX:{max_t:.1f}C",
                                  anchor="w", fill="yellow", font=("Arial", 10, "bold"))
        overlays.extend([rect, text])

    def measure_point_from_disp(x_disp, y_disp):
        x = int(x_disp / scale)
        y = int(y_disp / scale)
        h0, w0 = image_bgr.shape[:2]
        x1 = max(0, x - 1)
        x2 = min(w0, x + 2)
        y1 = max(0, y - 1)
        y2 = min(h0, y + 2)
        patch = image_bgr[y1:y2, x1:x2]
        pixel_avg = patch.mean(axis=(0, 1))
        temp = pixel_to_temp(pixel_avg)
        print(f"{mode['value'].upper()} at ({x},{y}) -> {temp:.1f} °C")
        display_temp_point(x_disp, y_disp, temp)

    def measure_area_from_disp(p0_disp, p1_disp):
        (x0d, y0d) = p0_disp
        (x1d, y1d) = p1_disp
        x0 = int(x0d / scale)
        y0 = int(y0d / scale)
        x1 = int(x1d / scale)
        y1 = int(y1d / scale)

        h0, w0 = image_bgr.shape[:2]
        x_min = max(0, min(x0, x1))
        x_max = min(w0, max(x0, x1))
        y_min = max(0, min(y0, y1))
        y_max = min(h0, max(y0, y1))

        if x_max <= x_min or y_max <= y_min:
            print("[WARN] Area too small, ignoring.")
            return

        patch = image_bgr[y_min:y_max, x_min:x_max]
        if patch.size == 0:
            print("[WARN] Empty area, ignoring.")
            return

        b = patch[:, :, 0].astype(np.float32)
        g = patch[:, :, 1].astype(np.float32)
        r = patch[:, :, 2].astype(np.float32)
        br = (b + g + r) / 3.0

        if br_top > br_bottom:
            frac = (br - br_bottom) / (br_top - br_bottom)
        else:
            frac = (br - br_top) / (br_bottom - br_top)

        frac = np.clip(frac, 0.0, 1.0)
        temps = Tmin + frac * (Tmax - Tmin)
        temps = np.clip(temps, Tmin, Tmax)

        avg_temp = float(temps.mean())
        min_temp = float(temps.min())
        max_temp = float(temps.max())

        print(f"AREA -> avg={avg_temp:.1f} °C, min={min_temp:.1f} °C, max={max_temp:.1f} °C")
        display_temp_area(x0d, y0d, x1d, y1d, avg_temp, min_temp, max_temp)

    def on_mouse_down(event):
        if mode["value"] == "click":
            measure_point_from_disp(event.x, event.y)

        elif mode["value"] == "drag":
            dragging["active"] = True
            measure_point_from_disp(event.x, event.y)

        elif mode["value"] == "area":
            area_selecting["active"] = True
            area_start_disp["xy"] = (event.x, event.y)
            area_rect_id["id"] = canvas.create_rectangle(event.x, event.y, event.x, event.y,
                                                         outline="yellow", width=1)

    def on_mouse_move(event):
        if mode["value"] == "drag" and dragging["active"]:
            measure_point_from_disp(event.x, event.y)

        elif mode["value"] == "area" and area_selecting["active"]:
            if area_rect_id["id"] is not None:
                canvas.coords(area_rect_id["id"],
                              area_start_disp["xy"][0], area_start_disp["xy"][1],
                              event.x, event.y)

    def on_mouse_up(event):
        if mode["value"] == "drag":
            dragging["active"] = False

        elif mode["value"] == "area" and area_selecting["active"]:
            area_selecting["active"] = False
            if area_start_disp["xy"] is not None:
                measure_area_from_disp(area_start_disp["xy"], (event.x, event.y))

    def update_mode_label():
        mode_label_text = f"MODE: {mode['value'].upper()}"
        mode_var.set(mode_label_text)

    def on_key(event):
        ch = event.char
        if ch in ("m", "M"):
            if mode["value"] == "click":
                mode["value"] = "drag"
            elif mode["value"] == "drag":
                mode["value"] = "area"
            else:
                mode["value"] = "click"
            dragging["active"] = False
            area_selecting["active"] = False
            clear_overlays()
            print(f"[INFO] Switched mode to: {mode['value'].upper()}")
            update_mode_label()

    def on_escape(event):
        top.destroy()

    canvas.bind("<Button-1>", on_mouse_down)
    canvas.bind("<B1-Motion>", on_mouse_move)
    canvas.bind("<ButtonRelease-1>", on_mouse_up)

    top.bind("<Key>", on_key)
    top.bind("<Escape>", on_escape)

    update_mode_label()
    parent.wait_window(top)


# ---------- TKINTER FRONT UI ----------

def run_gui():
    root = Tk()
    root.title("FLIR Thermal Tool")

    def center_window(win):
        win.update_idletasks()
        width = win.winfo_width()
        height = win.winfo_height()
        screen_w = win.winfo_screenwidth()
        screen_h = win.winfo_screenheight()
        x = (screen_w // 2) - (width // 2)
        y = (screen_h // 2) - (height // 2)
        win.geometry(f"{width}x{height}+{x}+{y}")

    state = {
        "image": None,
        "image_path": None,
        "Tmin": None,
        "Tmax": None,
        "br_bottom": None,
        "br_top": None,
    }

    tmin_var = StringVar()
    tmax_var = StringVar()
    img_label_var = StringVar(value="No image selected")
    calib_label_var = StringVar(value="Not calibrated")

    def select_image():
        path = filedialog.askopenfilename(
            title="Select FLIR Ironbow Image",
            filetypes=[("Images", "*.jpg *.jpeg *.png *.bmp")]
        )
        if not path:
            return

        img = cv2.imread(path)
        if img is None:
            messagebox.showerror("Error", "Failed to load image.")
            return

        state["image"] = img
        state["image_path"] = path
        img_label_var.set(f"Image: {path}")
        calib_label_var.set("Not calibrated")
        state["br_bottom"] = None
        state["br_top"] = None

        print("[INFO] Image loaded:", path)

    def auto_ocr():
        if state["image"] is None:
            messagebox.showwarning("No image", "Please select an image first.")
            return
        if not HAS_OCR:
            messagebox.showwarning("OCR unavailable",
                                   "pytesseract / Tesseract is not available.\nEnter Tmin/Tmax manually.")
            return

        Tmin, Tmax = gui_detect_tmin_tmax(state["image"])
        if Tmin is None or Tmax is None:
            messagebox.showwarning("OCR failed",
                                   "Could not detect Tmin/Tmax.\nPlease enter them manually.")
            return

        state["Tmin"] = Tmin
        state["Tmax"] = Tmax
        tmin_var.set(f"{Tmin:.2f}")
        tmax_var.set(f"{Tmax:.2f}")
        messagebox.showinfo("OCR result",
                            f"Detected Tmin={Tmin:.2f} °C, Tmax={Tmax:.2f} °C.\n"
                            f"Adjust in the boxes if needed.")

    def calibrate():
        if state["image"] is None:
            messagebox.showwarning("No image", "Please select an image first.")
            return

        try:
            br_bottom, br_top = calibrate_bar_brightness_tk(state["image"], root)
        except RuntimeError as e:
            messagebox.showwarning("Calibration aborted", str(e))
            return

        state["br_bottom"] = br_bottom
        state["br_top"] = br_top
        calib_label_var.set(f"Calibrated: bottom={br_bottom:.1f}, top={br_top:.1f}")

    def start_measurement():
        if state["image"] is None:
            messagebox.showwarning("No image", "Please select an image first.")
            return

        try:
            Tmin = float(tmin_var.get())
            Tmax = float(tmax_var.get())
        except ValueError:
            messagebox.showwarning("Tmin/Tmax missing",
                                   "Please enter valid Tmin and Tmax values.")
            return

        if Tmax < Tmin:
            Tmin, Tmax = Tmax, Tmin
            messagebox.showinfo("Info",
                                f"Tmax < Tmin, so they were swapped.\n"
                                f"Tmin={Tmin:.2f}, Tmax={Tmax:.2f}")

        state["Tmin"] = Tmin
        state["Tmax"] = Tmax

        if state["br_bottom"] is None or state["br_top"] is None:
            messagebox.showwarning("Not calibrated",
                                   "Please calibrate the color bar first.")
            return

        open_measurement_window_tk(
            state["image"],
            Tmin,
            Tmax,
            state["br_bottom"],
            state["br_top"],
            root
        )

    # ---- Layout ----
    frame_top = tk.Frame(root)
    frame_top.pack(padx=10, pady=10, fill="x")

    btn_select = Button(frame_top, text="Select Image", command=select_image)
    btn_select.pack(side="left")

    lbl_img = Label(frame_top, textvariable=img_label_var, anchor="w")
    lbl_img.pack(side="left", padx=10)

    frame_mid = tk.Frame(root)
    frame_mid.pack(padx=10, pady=10, fill="x")

    Label(frame_mid, text="Tmin (°C):").grid(row=0, column=0, sticky="e")
    entry_tmin = Entry(frame_mid, textvariable=tmin_var, width=10)
    entry_tmin.grid(row=0, column=1, padx=5)

    Label(frame_mid, text="Tmax (°C):").grid(row=1, column=0, sticky="e")
    entry_tmax = Entry(frame_mid, textvariable=tmax_var, width=10)
    entry_tmax.grid(row=1, column=1, padx=5)

    btn_ocr = Button(frame_mid, text="Auto-detect Tmin/Tmax (OCR)", command=auto_ocr)
    btn_ocr.grid(row=0, column=2, rowspan=2, padx=10, pady=2)

    if not HAS_OCR:
        btn_ocr.config(state="disabled")

    frame_calib = tk.Frame(root)
    frame_calib.pack(padx=10, pady=10, fill="x")

    btn_calib = Button(frame_calib, text="Calibrate Color Bar", command=calibrate)
    btn_calib.pack(side="left")

    lbl_calib = Label(frame_calib, textvariable=calib_label_var, anchor="w")
    lbl_calib.pack(side="left", padx=10)

    frame_bottom = tk.Frame(root)
    frame_bottom.pack(padx=10, pady=15)

    btn_start = Button(frame_bottom, text="Start Measurement Window", command=start_measurement)
    btn_start.pack()

    hint = Label(root,
                 text="Measurement window: Left-click to measure, 'm' to switch modes, ESC to close.",
                 fg="gray")
    hint.pack(pady=(0, 10))

    center_window(root)
    root.mainloop()


if __name__ == "__main__":
    run_gui()
