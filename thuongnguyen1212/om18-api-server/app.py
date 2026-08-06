from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
import json
import os
import ee
import datetime

app = FastAPI()

# =====================================================================
# KHỞI TẠO GOOGLE EARTH ENGINE (Bảo mật bằng Két sắt HuggingFace)
# =====================================================================
def init_gee():
    try:
        ee_creds = os.environ.get("GEE_SERVICE_ACCOUNT")
        if ee_creds:
            creds_dict = json.loads(ee_creds)
            sa_email = creds_dict.get("client_email")
            with open("gee_key.json", "w") as f:
                f.write(ee_creds)
            ee.Initialize(ee.ServiceAccountCredentials(sa_email, "gee_key.json"))
            print("🌐 [SUCCESS] Tram GEE Da Ket Noi Thanh Cong!")
            return True
        else:
            print("❌ [ERROR] Khong tim thay GEE_SERVICE_ACCOUNT trong Secrets.")
    except Exception as e:
        print(f"❌ [ERROR] Loi khoi tao GEE: {e}")
    return False

gee_ready = init_gee()

# =====================================================================
# HÀM LỌC MÂY CHUYÊN SÂU CHO SENTINEL-2 (TỐI ƯU HÓA)
# =====================================================================
def mask_s2_clouds(image):
    qa = image.select('QA60')
    # Bit 10 và 11 lần lượt là mây dày và mây ti (cirrus)
    cloudBitMask = 1 << 10
    cirrusBitMask = 1 << 11
    # Cả 2 bit đều phải bằng 0 thì mới là trời trong
    mask = qa.bitwiseAnd(cloudBitMask).eq(0).And(qa.bitwiseAnd(cirrusBitMask).eq(0))
    return image.updateMask(mask)

# =====================================================================
# API CHÍNH: XỬ LÝ ẢNH VỆ TINH GỬI VỀ FLUTTER
# =====================================================================
@app.post("/api/predict_flutter")
async def predict_flutter(request: Request):
    global gee_ready
    if not gee_ready: 
        gee_ready = init_gee()
        if not gee_ready:
            return {"data": [json.dumps({"status": "error", "message": "Máy chủ GEE chưa sẵn sàng. Hãy kiểm tra lại API Key."})]}

    try:
        payload = await request.json()
        data_list = payload.get("data", [])
        if not data_list:
             raise Exception("App Flutter gửi dữ liệu rỗng. Cần tọa độ (polygon).")
             
        # Parse tọa độ từ mảng JSON do Flutter gửi lên
        coords = json.loads(data_list[0])
        polygon = ee.Geometry.Polygon(coords)
        
        # 1. THIẾT LẬP THỜI GIAN (Lấy dữ liệu trong 90 ngày gần nhất)
        end_date = datetime.datetime.now()
        start_date = end_date - datetime.timedelta(days=90)
        
        # 2. LẤY DỮ LIỆU SENTINEL-2 & LỌC MÂY (TỐI ƯU HÓA)
        # Thay vì chỉ lấy ảnh ít mây nhất, chúng ta lấy tất cả ảnh dưới 20% mây,
        # xóa mây, và lấy ảnh mới nhất (first) sau khi sort.
        s2_collection = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED') \
            .filterBounds(polygon) \
            .filterDate(start_date.strftime('%Y-%m-%d'), end_date.strftime('%Y-%m-%d')) \
            .filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', 20)) \
            .map(mask_s2_clouds) \
            .sort('system:time_start', False) # Lấy cái mới nhất
            
        # Kiểm tra xem có bức ảnh nào sống sót sau khi lọc mây không
        if s2_collection.size().getInfo() == 0:
            raise Exception("Khu vực này mây phủ quá dày đặc trong suốt 3 tháng qua. Vệ tinh quang học bị mù tạm thời.")
            
        image = s2_collection.first()

        # Lấy ngày chụp thực tế
        date_ms = image.get('system:time_start').getInfo()
        capture_date = datetime.datetime.fromtimestamp(date_ms / 1000.0).strftime('%d/%m/%Y')
        
        # Cắt bức ảnh đúng theo viền thửa ruộng của nông dân
        clipped_image = image.clip(polygon)

        # 3. TÍNH TOÁN CÁC CHỈ SỐ NÔNG NGHIỆP CỐT LÕI
        ndvi = clipped_image.normalizedDifference(['B8', 'B4']).rename('NDVI')
        ndmi = clipped_image.normalizedDifference(['B8', 'B11']).rename('NDMI')
        gndvi = clipped_image.normalizedDifference(['B8', 'B3']).rename('GNDVI')
        ndre = clipped_image.normalizedDifference(['B8', 'B5']).rename('NDRE')
        
        # Công thức EVI phức tạp hơn nên dùng biểu thức toán học
        evi = clipped_image.expression(
            '2.5 * ((NIR - RED) / (NIR + 6 * RED - 7 * BLUE + 10000))', 
            {'NIR': clipped_image.select('B8'), 'RED': clipped_image.select('B4'), 'BLUE': clipped_image.select('B2')}
        ).rename('EVI')
        
        # Công thức LCI
        lci = clipped_image.expression(
            '(NIR - RE) / (NIR + RED)', 
            {'NIR': clipped_image.select('B8'), 'RE': clipped_image.select('B5'), 'RED': clipped_image.select('B4')}
        ).rename('LCI')

        # 4. HÀM TRÍCH XUẤT SỐ LIỆU TRUNG BÌNH (Bọc lỗi an toàn)
        def get_mean(index_img, name):
            try:
                stats = index_img.reduceRegion(reducer=ee.Reducer.mean(), geometry=polygon, scale=10, maxPixels=1e9)
                val = stats.get(name).getInfo()
                return val if val is not None else 0.0
            except:
                return 0.0

        # 5. TỐI ƯU HÓA: DẢI MÀU ĐỘNG (DYNAMIC RANGE) THÔNG MINH
        # Hàm này sẽ tự động phân tích thửa ruộng để pha màu chuẩn nhất
        def get_dynamic_url(index_img, name, fallback_min, fallback_max, palette):
            try:
                # Ép kiểu dữ liệu về Float để tránh lỗi Min/Max
                float_img = index_img.toFloat()
                
                # Tính toán giá trị thấp nhất và cao nhất CỦA RIÊNG THỬA RUỘNG NÀY (Bỏ qua 2% ngoại lai)
                percentiles = float_img.reduceRegion(
                    reducer=ee.Reducer.percentile([2, 98]),
                    geometry=polygon,
                    scale=10,
                    maxPixels=1e9
                )
                
                # Lấy giá trị động, nếu lỗi thì dùng giá trị cứng dự phòng (fallback)
                p_min = percentiles.get(f"{name}_p2").getInfo()
                p_max = percentiles.get(f"{name}_p98").getInfo()
                
                dynamic_min = p_min if p_min is not None else fallback_min
                dynamic_max = p_max if p_max is not None else fallback_max
                
                # Đảm bảo max luôn lớn hơn min để tránh lỗi render ảnh
                if dynamic_max <= dynamic_min:
                    dynamic_max = dynamic_min + 0.1

                return float_img.getThumbURL({
                    'min': dynamic_min, 
                    'max': dynamic_max,
                    'palette': palette, 
                    'region': polygon.bounds(), 
                    'dimensions': 512, 
                    'format': 'png'
                })
            except Exception as e:
                print(f"Lỗi tạo ảnh {name}: {e}")
                return ""

        # Lấy tọa độ khung viền để Flutter vẽ lên bản đồ
        bounds = polygon.bounds().coordinates().get(0).getInfo()
        
        # Bảng màu chuẩn Nông nghiệp (Đỏ -> Vàng -> Xanh lá)
        agri_palette = ['#e74c3c', '#f1c40f', '#2ecc71']
        
        # Bảng màu Độ ẩm (Đỏ -> Trắng -> Xanh dương)
        water_palette = ['#d73027', '#f46d43', '#fdae61', '#fee090', '#ffffff', '#e0f3f8', '#abd9e9', '#74add1', '#4575b4']

        # 6. ĐÓNG GÓI JSON GỬI VỀ FLUTTER
        return {"data": [json.dumps({
            "status": "success",
            "captureDate": capture_date,
            "bounds": {"south": bounds[0][1], "west": bounds[0][0], "north": bounds[2][1], "east": bounds[2][0]},
            "indices": {
                "NDVI": {"value": round(get_mean(ndvi, 'NDVI'), 2), "url": get_dynamic_url(ndvi, 'NDVI', 0.0, 1.0, agri_palette)},
                "NDMI": {"value": round(get_mean(ndmi, 'NDMI'), 2), "url": get_dynamic_url(ndmi, 'NDMI', -0.2, 0.6, water_palette)},
                "EVI":  {"value": round(get_mean(evi, 'EVI'), 2),   "url": get_dynamic_url(evi, 'EVI', 0.0, 1.0, agri_palette)}, 
                "NDRE": {"value": round(get_mean(ndre, 'NDRE'), 2), "url": get_dynamic_url(ndre, 'NDRE', 0.0, 0.8, agri_palette)},
                "LCI":  {"value": round(get_mean(lci, 'LCI'), 2),   "url": get_dynamic_url(lci, 'LCI', 0.0, 0.8, agri_palette)},
                "GNDVI":{"value": round(get_mean(gndvi, 'GNDVI'), 2), "url": get_dynamic_url(gndvi, 'GNDVI', 0.0, 1.0, agri_palette)}
            }
        })]}
        
    except Exception as e:
        return {"data": [json.dumps({"status": "error", "message": f"Lỗi Máy Chủ Phân Tích Vệ Tinh: {str(e)}"})]}