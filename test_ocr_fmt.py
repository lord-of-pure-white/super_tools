"""OCR 单元测试 — 看返回格式"""
import os, sys
os.environ["FLAGS_use_mkldnn"] = "0"
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

from paddleocr import PaddleOCR
ocr = PaddleOCR(lang="ch", use_angle_cls=True, enable_mkldnn=False)
print("Init OK")

from PIL import Image, ImageDraw, ImageFont
img = Image.new("RGB", (500, 120), "white")
draw = ImageDraw.Draw(img)
font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 36)
draw.text((20, 30), "Hello OCR 测试", fill="black", font=font)
test_path = os.path.join(os.path.dirname(__file__), "ocr_test_img.png")
img.save(test_path)

print("OCR...")
results = ocr.ocr(test_path)
print(f"type: {type(results)}")
print(f"len: {len(results) if results else 0}")
if results:
    print(f"results[0] type: {type(results[0])}")
    print(f"results[0] len: {len(results[0]) if results[0] else 0}")
    if results[0]:
        r0 = results[0]
        print(f"results[0][0] type: {type(r0[0]) if isinstance(r0, list) and r0 else type(r0)}")
        print(f"results[0][0]: {r0[0] if isinstance(r0, list) and r0 else r0}")
        if isinstance(r0, list) and len(r0) > 1:
            print(f"results[0][1]: {r0[1]}")
            if len(r0) > 2:
                print(f"results[0][2]: {r0[2]}")
    # Try predict API instead
    try:
        r2 = ocr.predict(test_path)
        print(f"\npredict() type: {type(r2)}")
        print(f"predict() keys: {r2.keys() if isinstance(r2, dict) else 'N/A'}")
        if isinstance(r2, list):
            print(f"predict()[0] keys: {r2[0].keys() if r2 and isinstance(r2[0], dict) else 'N/A'}")
    except Exception as e:
        print(f"predict() error: {e}")
