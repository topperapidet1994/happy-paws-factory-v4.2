HAPPY PAWS FACTORY V4.2
======================

สิ่งที่เพิ่มจาก V4.1
- เพิ่ม Worksheet type: Math Detectives
- สร้างโจทย์คำใบ้ 3 ข้อแบบสัมพันธ์กันทุกหน้า
- ตรวจความสัมพันธ์ของตัวเลขก่อนสร้างหน้าใบงาน
- คำถาม 3 ข้อ: จำนวนสิ่งของชนิดที่สอง, จำนวนชนิดที่สาม, และจำนวนรวม
- เลือกธีม Animals / Fruits / Vehicles / Objects / Mixed
- เลือกระดับ Within 10 หรือ Within 20
- เลือกเพิ่ม Answer Key ต่อท้ายได้ และรองรับเฉลยหลายหน้า
- ปรับหน้าเว็บด้วย Hero header, สีพื้นหลัง, การ์ด และแท็บให้เป็นสตูดิโอใช้งานง่ายขึ้น
- เก็บฟังก์ชันเดิมของ V4.1 ไว้: English Alphabet, Math Counting, Image Library, PDF export

วิธีเปิดบน Windows
1. ติดตั้ง Python 3.10 หรือใหม่กว่า
2. แตกไฟล์ ZIP ไปไว้ในโฟลเดอร์ที่ต้องการ
3. เปิด Command Prompt ในโฟลเดอร์ Happy_Paws_Factory_V4_2
4. รันคำสั่ง:  py -m venv .venv
5. รันคำสั่ง:  .venv\\Scripts\\activate
6. รันคำสั่ง:  pip install -r requirements.txt
7. รันคำสั่ง:  streamlit run app.py
8. เว็บแอปจะเปิดในเบราว์เซอร์โดยอัตโนมัติ

หมายเหตุ
- ใช้งาน Math Detectives ได้โดยไม่ต้องใส่ API Key เพราะมีภาพสำรองในโปรแกรม
- หากต้องการค้นภาพจาก Unsplash/Pexels/Pixabay ให้ใส่ API Key ในแถบด้านข้าง
- ภาพที่อัปโหลดผ่านหน้า Image Library เก็บใน Streamlit session; หากต้องการถาวรให้นำไฟล์ไปไว้ใน assets/<หมวด>/ ตามระบบเดิม
- ตรวจสอบเงื่อนไขใบอนุญาตของภาพจากผู้ให้บริการก่อนนำไปจำหน่ายเชิงพาณิชย์
