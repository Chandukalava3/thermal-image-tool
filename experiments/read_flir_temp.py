import numpy as np
from flirpy.io import raw  # works in latest flirpy

# Path to your FLIR image
image_path = r"C:\Users\chand\OneDrive\Desktop\Flir\FLIR0091.jpg"

# Read the thermal data
thermal = raw.load(image_path)  # this returns a numpy array
temp_matrix = thermal.data  # temperature in Celsius

# Compute temperatures
average_temp = np.mean(temp_matrix)
max_temp = np.max(temp_matrix)
min_temp = np.min(temp_matrix)

# Print results
print(f"Average Temperature: {average_temp:.2f} °C")
print(f"Max Temperature: {max_temp:.2f} °C")
print(f"Min Temperature: {min_temp:.2f} °C")
