import pytesseract

# 👉 EDIT this path if your tesseract.exe is somewhere else
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

try:
    print("Tesseract version:", pytesseract.get_tesseract_version())
    print("OK: Tesseract is working.")
except Exception as e:
    print("ERROR: Tesseract is not working.")
    print(e)

input("Press Enter to exit...")
