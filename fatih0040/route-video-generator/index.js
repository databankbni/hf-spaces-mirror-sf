import express from 'express';
import puppeteer from 'puppeteer';
import { exec } from 'child_process';
import fs from 'fs';
import path from 'path';
import { promisify } from 'util';
import { v2 as cloudinary } from 'cloudinary';
import { createClient } from '@supabase/supabase-js';

const execPromise = promisify(exec);
const app = express();
const PORT = process.env.PORT || 7860;

app.use(express.json());

// --- ONESIGNAL CONFIGURATION ---
const ONESIGNAL_APP_ID = "7b690884-8d6a-431b-bc73-85a3d8098f50";
const ONESIGNAL_REST_KEY = "os_v2_app_pnuqrbennjbrxpdtqwr5qcmpkawwxfu3bjjeveuu4kiipi45ye5x34cnqbzdxrtazxowzg464amwkp4fufuqkozj5cgho4orhc3fori";

// ☁️ CLOUDINARY CONFIGURATION
cloudinary.config({ 
  cloud_name: 'dh208n0l4', 
  api_key: '828294975581461', 
  api_secret: 'W2wwh639HT9gN9Iy2nRE2E-2gpA' 
});

// ⚡ SUPABASE CONFIGURATION
const SUPABASE_URL = 'https://ipqcnmcdgxyjzuvpxygx.supabase.co';
const SUPABASE_ANON_KEY = 'sb_secret_iLfrR_hO5wkAGdsxCcTYgw_Ep5TS7D2'; // 🚀 Süper yetkili admin anahtarın eklendi!
const supabase = createClient(SUPABASE_URL, SUPABASE_ANON_KEY);

const tmpDir = path.join('/tmp', 'render');
if (!fs.existsSync(tmpDir)) fs.mkdirSync(tmpDir, { recursive: true });

// 🚀 ASENKRON ARKA PLAN İŞÇİSİ (WORKER)
async function cinematicVideoWorker(data, runId, framesDir) {
    const { destinations, travelTips, cityName, oneSignalPlayerId, userId } = data;
    let browser;

    try {
        console.log(`🎬 [${runId}] ${cityName} için video üretimi arka planda başladı...`);

        browser = await puppeteer.launch({
            headless: true,
            args: [
                '--no-sandbox',
                '--disable-setuid-sandbox',
                '--disable-gpu',
                '--force-device-scale-factor=1.5'
            ]
        });

        const page = await browser.newPage();
        await page.setViewport({ width: 1080, height: 1920 });

        const htmlPath = path.resolve('./map.html');
        await page.goto(`file://${htmlPath}`);

        await page.evaluate((dest, tips, city) => {
            window.initMapWithData(dest, tips, city);
        }, destinations, travelTips, cityName);

        await page.waitForFunction(() => window.status === "ready_to_animate", { timeout: 10000 });

        console.log(`📸 [${runId}] Harita hazır, frame yakalama başlıyor...`);

        const fps = 12;
        const durationInSeconds = 15;
        const totalFrames = fps * durationInSeconds; 

        for (let i = 0; i < totalFrames; i++) {
            const progress = i / (totalFrames - 1);

            await page.evaluate((prog) => {
                if (typeof window.animateToProgress === 'function') {
                    window.animateToProgress(prog);
                }
            }, progress);

            await new Promise(resolve => setTimeout(resolve, 15)); 

            const frameName = String(i).padStart(5, '0');
            
            await page.screenshot({
                path: path.join(framesDir, `${frameName}.jpg`),
                type: 'jpeg',
                quality: 80 
            });
        }

        await browser.close();
        browser = null;

        const outputPath = path.join(tmpDir, `video_${runId}.mp4`);
        const ffmpegCommand = `ffmpeg -y -framerate ${fps} -i "${framesDir}/%05d.jpg" -vf "scale=trunc(iw/2)*2:trunc(ih/2)*2" -c:v libx264 -preset ultrafast -crf 26 -pix_fmt yuv420p "${outputPath}"`;

        console.log(`⚙️ [${runId}] FFmpeg başlatılıyor...`);
        await execPromise(ffmpegCommand);

        if (fs.existsSync(outputPath)) {
            console.log(`🎉 [${runId}] Video başarıyla üretildi. Cloudinary yüklemesi başlıyor...`);

            // ☁️ 1. ADIM: Videoyu Cloudinary'e Yüklüyoruz
            const uploadResult = await cloudinary.uploader.upload(outputPath, {
                resource_type: "video",
                public_id: `tatilmate/videos/${userId}/${runId}`,
                overwrite: true
            });

            const videoUrl = uploadResult.secure_url;
            console.log(`🔗 Cloudinary Başarıyla Yüklendi: ${videoUrl}`);

            // ⚡ 2. ADIM: Kullanıcı Kimliği ile SQL'de oluşturduğumuz yeni tabloya kayıt atıyoruz
            console.log(`💾 Supabase 'user_videos' tablosuna kayıt yazılıyor... UserId: ${userId}`);
            const { error: dbError } = await supabase
                .from('user_videos')
                .insert([
                    { 
                      user_id: userId, 
                      city_name: cityName, 
                      video_url: videoUrl,
                      descriptions: travelTips
                    }
                ]);

            if (dbError) {
                console.error("❌ Supabase DB Kayıt Hatası Details:", JSON.stringify(dbError, null, 2));
            } else {
                console.log("✅ Supabase DB Kaydı Başarılı. Video kullanıcının hesabı ile bağlandı.");
            }

            // 📡 3. ADIM: ONESIGNAL BİLDİRİM TETİKLEME
            console.log(`🔔 [${runId}] OneSignal bildirimi gönderiliyor... PlayerId: ${oneSignalPlayerId}`);
            
            const oneSignalPayload = {
                app_id: ONESIGNAL_APP_ID,
                include_subscription_ids: [oneSignalPlayerId],
                headings: {
                    tr: "Sinematik Videonuz Hazır! 🎬",
                    en: "Cinematic Video is Ready! 🎬"
                },
                contents: {
                    tr: `${cityName} seyahatinizin rotası başarıyla üretildi. İzlemek için dokunun!`,
                    en: `Your cinematic route video for ${cityName} is ready. Tap to watch!`
                },
                data: {
                    videoUrl: videoUrl,
                    cityName: cityName
                }
            };

            const response = await fetch("https://onesignal.com/api/v1/notifications", {
                method: "POST",
                headers: {
                    "Authorization": `Basic ${ONESIGNAL_REST_KEY.trim()}`,
                    "Content-Type": "application/json; charset=utf-8"
                },
                body: JSON.stringify(oneSignalPayload)
            });

            const responseData = await response.json();
            console.log(`📡 OneSignal Sonucu:`, responseData);

            // Temizlik (Yerel disk dolmasın diye işlenen dosyaları siliyoruz)
            try {
                fs.rmSync(framesDir, { recursive: true, force: true });
                fs.unlinkSync(outputPath);
                console.log("🧹 Yerel disk temizliği başarıyla tamamlandı.");
            } catch (err) {
                console.error("Temizlik hatası:", err);
            }

        } else {
            throw new Error("Video dosyası diskte bulunamadı.");
        }

    } catch (error) {
        console.error(`❌ [${runId}] HATA:`, error);
        if (browser) await browser.close();
    }
}

// 🗺️ FLUTTER UYGULAMASININ ÇAĞIRACAĞI ENDPOINT
app.post('/generate-route-video-async', (req, res) => {
    const { destinations, oneSignalPlayerId, userId } = req.body;

    if (!destinations || destinations.length === 0) {
        return res.status(400).json({ error: "Eksik veri: destinations gerekli." });
    }
    if (!oneSignalPlayerId) {
        return res.status(400).json({ error: "Eksik veri: OneSignal Player ID (oneSignalPlayerId) gerekli." });
    }
    if (!userId) {
        return res.status(400).json({ error: "Eksik veri: Kullanıcı kimliği (userId) gerekli." });
    }

    const runId = Date.now();
    const framesDir = path.join(tmpDir, `frames_${runId}`);
    fs.mkdirSync(framesDir, { recursive: true });

    // 🚀 Arka planda çalışması için tetikliyoruz (await yok)
    cinematicVideoWorker(req.body, runId, framesDir);

    // Flutter'a anında yanıt dönerek kuyruğa alındığını bildiriyoruz
    return res.status(202).json({ 
        status: "queued", 
        message: "Video üretimi arka planda sıraya alındı." 
    });
});

app.get('/', (req, res) => {
    res.send("TatilMate Harita Video Üretim Sunucusu Aktif!");
});

app.listen(PORT, () => {
    console.log(`Sunucu ${PORT} portunda çalışıyor.`);
});