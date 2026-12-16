import cv2
import pytesseract

pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

img = cv2.imread("your_test_image.jpg")  # Use an image with a number on it
gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
gray = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY)[1]

cv2.imshow("Test OCR Input", gray)
cv2.waitKey(0)
cv2.destroyAllWindows()

text = pytesseract.image_to_string(gray, config='--psm 7 -c tessedit_char_whitelist=0123456789.')
print("OCR Result:", text)
