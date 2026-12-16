import os
import cv2
import numpy as np
import pandas as pd
from flirpy.io.thermal_image import ThermalImage

# -------------------------------
# 1️⃣ Folder path
# -------------------------------
folder_path = r"C:\Users\chand\OneDrive\Desktop\Flir"
output_csv = os.path.join(folder_path, "flir_roi_temperatures.csv")

# -------------------------------
# 2️⃣ List all radiometric JPEGs
# -------------------------------
image_files = [f for f in os.listdir(folder_path) if f.lower().endswith(".jpg")]
image_files.sort()
print(f"Found {len(image_files)} images.")

# -------------------------------
# 3️⃣ Select ROI on the first image
# -------------------------------
first_image_path = os.path.join(folder_path, image_files[0])
thermal_img = ThermalImage(first_image_path)
temp_matrix = thermal_img.get_thermal_np()

# Normalize for display
display_img = cv2.normalize(temp_matrix, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
display_img_color = cv2.applyColorMap(display_img, cv2.COLORMAP_INFERNO)

roi_points = []

def mouse_callback(event, x, y, flags, param):
    global roi_points
    if event == cv2.EVENT_LBUTTONDOWN:
        roi_points[:] = [(x, y)]
    elif event == cv2.EVENT_LBUTTONUP:
        roi_points.append((x, y))
        cv2.rectangle(display_img_color, roi_points[0], roi_points[1], (0, 255, 0), 2)
        cv2.imshow("Select ROI", display_img_color)
        print(f"ROI selected: {roi_points}")

cv2.imshow("Select ROI", display_img_color)
cv2.setMouseCallback("Select ROI", mouse_callback)
cv2.waitKey(0)
cv2.destroyAllWindows()

if len(roi_points) != 2:
    raise ValueError("ROI not selected. Please run again and select a rectangle.")

x1, y1 = roi_points[0]
x2, y2 = roi_points[1]
x1, x2 = min(x1, x2), max(x1, x2)
y1, y2 = min(y1, y2), max(y1, y2)

# -------------------------------
# 4️⃣ Process all images in the folder
# -------------------------------
results = []

for img_file in image_files:
    img_path = os.path.join(folder_path, img_file)
    thermal_img = ThermalImage(img_path)
    temp_matrix = thermal_img.get_thermal_np()
    
    roi = temp_matrix[y1:y2, x1:x2]
    
    results.append({
        "Filename": img_file,
        "Average_Temp_C": np.mean(roi),
        "Max_Temp_C": np.max(roi),
        "Min_Temp_C": np.min(roi)
    })

# -------------------------------
# 5️⃣ Save results to CSV
# -------------------------------
df = pd.DataFrame(results)
df.to_csv(output_csv, index=False)
print(f"ROI temperatures saved to {output_csv}")
