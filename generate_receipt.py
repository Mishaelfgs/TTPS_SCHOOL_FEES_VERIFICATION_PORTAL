import os
from PIL import Image, ImageDraw

# Create a white canvas representing a mobile banking receipt screenshot
width, height = 700, 500
image = Image.new("RGB", (width, height), color="white")
draw = ImageDraw.Draw(image)

# Realistic Nigerian bank transfer text content
receipt_text = """
==================================================
           MOBILE BANKING TRANSFER RECEIPT        
==================================================
Status: Successful / Approved
Transaction Type: NIBSS Instant Payment (NIP)
Amount Transferred: NGN 30,000.00
Fee: NGN 10.00

Sender Name: Barry Allen
Account Number: 0123456789 (GTBank)

Beneficiary Name: Tender Treasures Private School
Beneficiary Bank: Zenith Bank
Beneficiary Account: 2093847561

Bank Reference / Session ID: GTB-REF-109282910
Date & Time: 2026-10-06 13:15:00
==================================================
        Thank you for banking with us.        
==================================================
"""

# Draw the text onto the image
draw.text((30, 30), receipt_text, fill="black")

# Save the image
os.makedirs("test_assets", exist_ok=True)
file_path = "test_assets/real_test_receipt.png"
image.save(file_path)

print(f">>> Success! Test receipt generated at: '{file_path}'")