import cv2
import numpy as np
import re
from PIL import Image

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

def ocr_number(pil_img, label="", role=None):
    """
    OCR a number from a cropped region.
    More aggressive fixing for Tmin:
      - Upscales
      - Tries threshold variants
      - Whitelists digits + dot
      - For Tmin, also tries dividing big numbers by 10/100
      - Picks best candidate in a realistic range
    """
    gray = np.array(pil_img.convert("L"))
    h, w = gray.shape
    big = cv2.resize(gray, (w * 2, h * 2), interpolation=cv2.INTER_LINEAR)

    variants = [big]
    _, thr = cv2.threshold(big, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    variants.append(thr)
    variants.append(255 - thr)

    raw_candidates = []

    for i, img_var in enumerate(variants):
        cfg = "--psm 7 -c tessedit_char_whitelist=0123456789."
        text = pytesseract.image_to_string(img_var, config=cfg)
        text_clean = text.strip()
        print(f"[DEBUG] OCR raw text ({label}, var {i}): '{text_clean}'")

        nums = re.findall(r"\d+\.?\d*", text_clean)
        for s in nums:
            try:
                v = float(s)
                raw_candidates.append(v)
            except ValueError:
                pass

    if not raw_candidates:
        print(f"[WARN] No number found in {label}")
        return None

    print(f"[DEBUG] OCR raw candidates for {label}: {raw_candidates}")

    # ---------- Special handling for Tmin ----------
    if role == "min":
        expanded = []

        for v in raw_candidates:
            # always keep original
            expanded.append(v)

            # If it looks too big for °C (like 1225, 223, etc.), generate
            # decimal-fixed versions: 122.5, 12.25, etc.
            if 80 <= v < 2000:
                expanded.append(v / 10.0)
                expanded.append(v / 100.0)

        print(f"[DEBUG] Tmin expanded candidates: {expanded}")

        # Clamp to realistic Tmin range
        reasonable = [x for x in expanded if 0.0 <= x <= 80.0]
        if not reasonable:
            reasonable = expanded

        best = min(reasonable)
        print(f"[INFO] OCR {label} (Tmin) chosen: {best}")
        return best

    # ---------- Handling for Tmax ----------
    if role == "max":
        reasonable = [v for v in raw_candidates if -40.0 <= v <= 500.0]
        if not reasonable:
            reasonable = raw_candidates

        best = max(reasonable)
        print(f"[INFO] OCR {label} (Tmax) chosen: {best}")
        return best

    # ---------- Fallback for generic numbers ----------
    best = raw_candidates[0]
    print(f"[INFO] OCR {label} (fallback) chosen: {best}")
    return best


def gui_detect_tmin_tmax(image_bgr):
    """
    If OCR is available, try to detect Tmin/Tmax.
    Returns (Tmin, Tmax) or (None, None).
    GUI will just fill entries; no console input.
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

        Tmax = ocr_number(pil_img.crop(max_box), "Tmax (top-right)", role="max")
        Tmin = ocr_number(pil_img.crop(min_box), "Tmin (bottom-right)", role="min")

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


# ---------- BRIGHTNESS-BASED CALIBRATION ----------

def calibrate_bar_brightness(image_bgr):
    """
    Ask the user to click:
      1) Bottom of color bar (Tmin)
      2) Top of color bar (Tmax)
    Returns (brightness_bottom, brightness_top).
    """
    clone = image_bgr.copy()
    calib_window = "Calibration - Click bottom then top of color bar"

    state = {"step": 0, "br_bottom": None, "br_top": None}

    def on_mouse(event, x, y, flags, param):
        if event != cv2.EVENT_LBUTTONDOWN:
            return
        h, w = image_bgr.shape[:2]
        x1 = max(0, x - 1)
        x2 = min(w, x + 2)
        y1 = max(0, y - 1)
        y2 = min(h, y + 2)
        patch = image_bgr[y1:y2, x1:x2]
        bgr_avg = patch.mean(axis=(0, 1))
        br = float(bgr_avg.mean())

        if state["step"] == 0:
            state["br_bottom"] = br
            state["step"] = 1
            print(f"[INFO] Calibrated BOTTOM of bar at brightness {br:.1f}")
        elif state["step"] == 1:
            state["br_top"] = br
            state["step"] = 2
            print(f"[INFO] Calibrated TOP of bar at brightness {br:.1f}")

    print("\n[CALIBRATION] A window will open.")
    print("  1) Click on the BOTTOM of the color bar (Tmin).")
    print("  2) Click on the TOP of the color bar (Tmax).")
    print("Press ESC to abort.\n")

    cv2.namedWindow(calib_window)
    cv2.setMouseCallback(calib_window, on_mouse)

    while True:
        cv2.imshow(calib_window, clone)
        key = cv2.waitKey(1) & 0xFF
        if state["step"] >= 2:
            break
        if key == 27:  # ESC to abort
            cv2.destroyWindow(calib_window)
            raise RuntimeError("Calibration aborted by user")

    cv2.destroyWindow(calib_window)

    br_bottom = state["br_bottom"]
    br_top = state["br_top"]

    print(f"[INFO] Final calibration: bottom_brightness={br_bottom:.1f}, top_brightness={br_top:.1f}")
    return br_bottom, br_top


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


# ---------- OPENCV MEASUREMENT WINDOW (3 MODES) ----------

def open_measurement_window(image, Tmin, Tmax, br_bottom, br_top):
    pixel_to_temp = make_pixel_to_temp_func(Tmin, Tmax, br_bottom, br_top)

    base_image = image.copy()
    display = base_image.copy()
    main_window = "FLIR Temperature Tool"

    mode = "click"    # "click", "drag", "area"
    dragging = False  # for drag mode

    area_selecting = False
    area_start = None
    area_end = None

    print("[INFO] Measurement controls:")
    print("  - Left click:")
    print("       CLICK mode -> measure one point")
    print("       DRAG mode  -> hold + move for live temp")
    print("       AREA mode  -> click-drag-release to select region")
    print("  - 'm': switch mode (CLICK <-> DRAG <-> AREA)")
    print("  - ESC: exit measurement window")

    def measure_point_and_draw(x, y):
        nonlocal display
        h, w = base_image.shape[:2]
        x1 = max(0, x - 1)
        x2 = min(w, x + 2)
        y1 = max(0, y - 1)
        y2 = min(h, y + 2)
        patch = base_image[y1:y2, x1:x2]
        pixel_avg = patch.mean(axis=(0, 1))  # BGR float

        temp = pixel_to_temp(pixel_avg)
        print(f"{mode.upper()} at ({x},{y}) -> {temp:.1f} °C")

        display = base_image.copy()
        cv2.circle(display, (x, y), 5, (0, 0, 255), -1)
        cv2.putText(display, f"{temp:.1f}C", (x + 10, y - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

    def measure_area_and_draw(p0, p1):
        nonlocal display
        (x0, y0) = p0
        (x1, y1) = p1
        h, w = base_image.shape[:2]

        x_min = max(0, min(x0, x1))
        x_max = min(w, max(x0, x1))
        y_min = max(0, min(y0, y1))
        y_max = min(h, max(y0, y1))

        if x_max <= x_min or y_max <= y_min:
            print("[WARN] Area too small, ignoring.")
            return

        patch = base_image[y_min:y_max, x_min:x_max]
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

        print(f"AREA ({x_min},{y_min}) to ({x_max},{y_max}) -> "
              f"avg={avg_temp:.1f} °C, min={min_temp:.1f} °C, max={max_temp:.1f} °C")

        display = base_image.copy()
        cv2.rectangle(display, (x_min, y_min), (x_max, y_max), (0, 255, 255), 2)

        text = f"AVG:{avg_temp:.1f}C MIN:{min_temp:.1f}C MAX:{max_temp:.1f}C"
        text_pos = (x_min, max(0, y_min - 10))
        cv2.putText(display, text, text_pos,
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

    def mouse_callback(event, x, y, flags, param):
        nonlocal display, dragging, mode, area_selecting, area_start, area_end

        if mode == "click":
            if event == cv2.EVENT_LBUTTONDOWN:
                measure_point_and_draw(x, y)

        elif mode == "drag":
            if event == cv2.EVENT_LBUTTONDOWN:
                dragging = True
                measure_point_and_draw(x, y)
            elif event == cv2.EVENT_MOUSEMOVE and dragging:
                measure_point_and_draw(x, y)
            elif event == cv2.EVENT_LBUTTONUP:
                dragging = False

        elif mode == "area":
            if event == cv2.EVENT_LBUTTONDOWN:
                area_selecting = True
                area_start = (x, y)
                area_end = (x, y)
            elif event == cv2.EVENT_MOUSEMOVE and area_selecting:
                area_end = (x, y)
            elif event == cv2.EVENT_LBUTTONUP and area_selecting:
                area_end = (x, y)
                area_selecting = False
                if area_start is not None and area_end is not None:
                    measure_area_and_draw(area_start, area_end)

    cv2.namedWindow(main_window)
    cv2.setMouseCallback(main_window, mouse_callback)

    while True:
        frame = display.copy()

        # If in AREA mode and currently dragging, draw live rectangle preview
        if mode == "area" and area_selecting and area_start and area_end:
            cv2.rectangle(frame, area_start, area_end, (0, 255, 255), 1)

        # MODE text bottom-center in RED
        h, w = frame.shape[:2]
        mode_text = f"MODE: {mode.upper()}"
        (text_w, text_h), _ = cv2.getTextSize(
            mode_text, cv2.FONT_HERSHEY_SIMPLEX, 0.9, 2
        )
        x_center = int((w - text_w) / 2)
        y_bottom = h - 10
        cv2.putText(
            frame,
            mode_text,
            (x_center, y_bottom),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (0, 0, 255),  # RED
            2,
        )

        cv2.imshow(main_window, frame)

        key = cv2.waitKey(1) & 0xFF
        if key == 27:  # ESC
            break
        elif key in (ord('m'), ord('M')):
            if mode == "click":
                mode = "drag"
            elif mode == "drag":
                mode = "area"
            else:
                mode = "click"
            dragging = False
            area_selecting = False
            print(f"[INFO] Switched mode to: {mode.upper()}")

    cv2.destroyWindow(main_window)


# ---------- TKINTER FRONT UI ----------

def run_gui():
    root = Tk()
    root.title("FLIR Thermal Tool")

    # helper: center the window on screen
    def center_window(win):
        win.update_idletasks()
        width = win.winfo_width()
        height = win.winfo_height()
        screen_w = win.winfo_screenwidth()
        screen_h = win.winfo_screenheight()
        x = (screen_w // 2) - (width // 2)
        y = (screen_h // 2) - (height // 2)
        win.geometry(f"{width}x{height}+{x}+{y}")

    # State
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

    # ---- Callbacks ----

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

        # Clear old calibration + Tmin/Tmax
        calib_label_var.set("Not calibrated")
        state["br_bottom"] = None
        state["br_top"] = None

        print("[INFO] Image loaded:", path)

    def auto_ocr():
        if state["image"] is None:
            messagebox.showwarning("No image", "Please select an image first.")
            return
        if not HAS_OCR:
            messagebox.showwarning("OCR unavailable", "pytesseract / Tesseract is not available on this system.\nEnter Tmin/Tmax manually.")
            return

        Tmin, Tmax = gui_detect_tmin_tmax(state["image"])
        if Tmin is None or Tmax is None:
            messagebox.showwarning("OCR failed", "Could not detect Tmin/Tmax.\nPlease enter them manually.")
            return

        state["Tmin"] = Tmin
        state["Tmax"] = Tmax
        tmin_var.set(f"{Tmin:.2f}")
        tmax_var.set(f"{Tmax:.2f}")
        messagebox.showinfo("OCR result", f"Detected Tmin={Tmin:.2f} °C, Tmax={Tmax:.2f} °C.\nAdjust in the boxes if needed.")

    def calibrate():
        if state["image"] is None:
            messagebox.showwarning("No image", "Please select an image first.")
            return

        try:
            br_bottom, br_top = calibrate_bar_brightness(state["image"])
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

        # Read Tmin/Tmax from entries
        try:
            Tmin = float(tmin_var.get())
            Tmax = float(tmax_var.get())
        except ValueError:
            messagebox.showwarning("Tmin/Tmax missing", "Please enter valid Tmin and Tmax values.")
            return

        if Tmax < Tmin:
            Tmin, Tmax = Tmax, Tmin
            messagebox.showinfo("Info", f"Tmax < Tmin, so they were swapped.\nTmin={Tmin:.2f}, Tmax={Tmax:.2f}")

        state["Tmin"] = Tmin
        state["Tmax"] = Tmax

        if state["br_bottom"] is None or state["br_top"] is None:
            messagebox.showwarning("Not calibrated", "Please calibrate the color bar first.")
            return

        open_measurement_window(state["image"], Tmin, Tmax, state["br_bottom"], state["br_top"])

    # ---- Layout ----

    # Top: Image selection
    frame_top = tk.Frame(root)
    frame_top.pack(padx=10, pady=10, fill="x")

    btn_select = Button(frame_top, text="Select Image", command=select_image)
    btn_select.pack(side="left")

    lbl_img = Label(frame_top, textvariable=img_label_var, anchor="w")
    lbl_img.pack(side="left", padx=10)

    # Middle: Tmin / Tmax + OCR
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

    # Calibration
    frame_calib = tk.Frame(root)
    frame_calib.pack(padx=10, pady=10, fill="x")

    btn_calib = Button(frame_calib, text="Calibrate Color Bar", command=calibrate)
    btn_calib.pack(side="left")

    lbl_calib = Label(frame_calib, textvariable=calib_label_var, anchor="w")
    lbl_calib.pack(side="left", padx=10)

    # Start measurement
    frame_bottom = tk.Frame(root)
    frame_bottom.pack(padx=10, pady=15)

    btn_start = Button(frame_bottom, text="Start Measurement Window", command=start_measurement)
    btn_start.pack()

    # Small hint
    hint = Label(root, text="In the measurement window: Left-click to measure, 'm' to switch modes, ESC to close.",
                 fg="gray")
    hint.pack(pady=(0, 10))

    # center GUI on screen
    center_window(root)

    root.mainloop()


if __name__ == "__main__":
    run_gui()
