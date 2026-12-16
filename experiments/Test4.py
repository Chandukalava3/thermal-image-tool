import cv2
import numpy as np
import pytesseract
from matplotlib import cm
from PIL import Image
import re

# -------------------------------------------------------------
# 1) Tell pytesseract where tesseract.exe is installed (EDIT THIS)
#    Default install path on many Windows systems:
# -------------------------------------------------------------
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

# -------------------------------------------------------------
# 2) Build a color lookup table (approx FLIR Ironbow using "inferno")
# -------------------------------------------------------------
colormap = cm.get_cmap('inferno', 256)
LUT = (colormap(np.linspace(0, 1, 256))[:, :3] * 255).astype(np.uint8)  # 256 x 3 (RGB)


def ocr_number(pil_img):
    """Run OCR on a small PIL image and return the first number found, or None."""
    # Convert to grayscale & simple threshold to help OCR
    gray = pil_img.convert("L")
    gray = gray.point(lambda x: 0 if x < 160 else 255)
    text = pytesseract.image_to_string(gray, config="--psm 7 digits")
    # Find something that looks like a number (26, 26.2, -5.3, etc.)
    nums = re.findall(r"[-+]?\d*\.?\d+", text)
    if not nums:
        return None
    try:
        return float(nums[0])
    except ValueError:
        return None


def detect_temp_scale(image_bgr):
    """
    Detect Tmin (bottom right) and Tmax (top right) from FLIR HUD using OCR.
    Returns (Tmin, Tmax). If OCR fails, returns default values.
    """
    h, w = image_bgr.shape[:2]
    pil_img = Image.fromarray(cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB))

    # Regions as fractions of image size (works well for 640x480 FLIR images)
    # Top-right region for Tmax (top of color bar)
    max_box = (
        int(w * 0.75),   # left
        int(h * 0.00),   # top
        int(w * 0.99),   # right
        int(h * 0.20)    # bottom
    )

    # Bottom-right region for Tmin (bottom of color bar)
    min_box = (
        int(w * 0.75),
        int(h * 0.78),
        int(w * 0.99),
        int(h * 0.98)
    )

    max_crop = pil_img.crop(max_box)
    min_crop = pil_img.crop(min_box)

    Tmax = ocr_number(max_crop)
    Tmin = ocr_number(min_crop)

    # Fallback values if OCR fails
    if Tmax is None:
        Tmax = 150.0
    if Tmin is None:
        Tmin = 20.0

    print(f"[INFO] Detected scale: Tmin ≈ {Tmin:.1f} °C, Tmax ≈ {Tmax:.1f} °C")
    return Tmin, Tmax


def estimate_temperature(pixel_bgr, tmin, tmax):
    """
    Convert a BGR pixel from FLIR ironbow-style image into an estimated temperature.
    """
    # Convert BGR -> RGB
    pixel_rgb = pixel_bgr[::-1].astype(np.int16)

    # Find closest color in LUT
    diff = LUT.astype(np.int16) - pixel_rgb
    dist2 = np.sum(diff * diff, axis=1)
    idx = int(np.argmin(dist2))  # 0..255

    # Map index -> [tmin, tmax]
    temp = tmin + (idx / 255.0) * (tmax - tmin)
    return temp


def main():
    # ---------------------------------------------------------
    # 3) Ask user for image path (works for any FLIR JPG)
    #    You can paste: C:\Users\chand\OneDrive\Desktop\Test\FLIR0091.jpg
    # ---------------------------------------------------------
    print("Enter full path to your FLIR JPG image")
    image_path = input('Path (or drag file here and press Enter): ').strip().strip('"')

    if not image_path:
        print("No path given. Exiting.")
        input("Press Enter to close...")
        return

    print(f"[INFO] Loading image: {image_path}")

    image = cv2.imread(image_path)
    if image is None:
        print(f"[ERROR] Could not load image: {image_path}")
        input("Press Enter to close...")
        return

    # ---------------------------------------------------------
    # 4) Detect temperature scale from the HUD for this image
    # ---------------------------------------------------------
    tmin, tmax = detect_temp_scale(image)

    # Copy for drawing
    display = image.copy()

    # ---------------------------------------------------------
    # 5) Mouse callback: click to get temperature
    # ---------------------------------------------------------
    def mouse_callback(event, x, y, flags, param):
        nonlocal display
        if event == cv2.EVENT_LBUTTONDOWN:
            pixel = image[y, x]
            temp = estimate_temperature(pixel, tmin, tmax)

            print(f"Clicked at ({x},{y}) -> ~{temp:.1f} °C")

            # Redraw from original each time
            display = image.copy()
            cv2.circle(display, (x, y), 4, (255, 255, 255), -1)
            cv2.putText(
                display,
                f"{temp:.1f}C",
                (x + 10, y - 10),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (255, 255, 255),
                2
            )

    cv2.namedWindow("FLIR Thermal")
    cv2.setMouseCallback("FLIR Thermal", mouse_callback)

    while True:
        cv2.imshow("FLIR Thermal", display)
        key = cv2.waitKey(1) & 0xFF
        if key == 27:  # ESC to quit
            break

    cv2.destroyAllWindows()
    input("Press Enter to close...")


if __name__ == "__main__":
    main()
